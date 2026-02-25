#!/usr/bin/env python3
"""Bootstrap OAuth2 credentials for the OpenEMR AI agent.

Registers an OAuth2 client, enables it in the database, runs the Playwright
authorization-code flow to obtain tokens, and writes everything to .env.local.
"""

import argparse
import asyncio
import json
import subprocess
import sys
import urllib.parse
from pathlib import Path

import httpx
from playwright.async_api import async_playwright


SCOPES = (
    "openid offline_access "
    "api:oemr api:fhir api:port "
    "user/Patient.read user/Patient.write "
    "user/AllergyIntolerance.read user/AllergyIntolerance.write "
    "user/Encounter.read user/Condition.read user/Condition.write "
    "user/MedicationRequest.read user/MedicationRequest.write"
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Register an OAuth2 client and obtain tokens for OpenEMR."
    )
    parser.add_argument(
        "--base-url",
        default="https://localhost:9300",
        help="OpenEMR base URL (default: https://localhost:9300)",
    )
    parser.add_argument(
        "--oe-pass",
        default="pass",
        help="OpenEMR admin password (default: pass)",
    )
    parser.add_argument(
        "--output",
        default=".env.local",
        help="Path for the output credentials file (default: .env.local)",
    )
    parser.add_argument(
        "--compose-dir",
        default=".",
        help="Directory containing docker-compose.yml for DB access (default: .)",
    )
    return parser.parse_args()


# ---------------------------------------------------------------------------
# Step 1 -- Register OAuth2 client
# ---------------------------------------------------------------------------

def register_client(base_url: str) -> dict:
    """POST to /oauth2/default/registration and return the response JSON."""
    url = f"{base_url}/oauth2/default/registration"
    payload = {
        "application_type": "private",
        "redirect_uris": [f"{base_url}/swagger/oauth2-redirect.html"],
        "post_logout_redirect_uris": [base_url],
        "client_name": "openemr-ai-agent",
        "token_endpoint_auth_method": "client_secret_post",
        "contacts": ["admin@openemr.local"],
        "scope": SCOPES,
    }

    print(f"Registering OAuth2 client at {url} ...")
    with httpx.Client(verify=False, timeout=30) as client:
        resp = client.post(url, json=payload)

    if resp.status_code not in (200, 201):
        print(f"Registration failed (HTTP {resp.status_code}):", file=sys.stderr)
        print(resp.text, file=sys.stderr)
        sys.exit(1)

    data = resp.json()
    print(f"  client_id:  {data['client_id']}")
    print(f"  client_name: {data.get('client_name', 'n/a')}")
    return data


# ---------------------------------------------------------------------------
# Step 2 -- Enable the client in the database
# ---------------------------------------------------------------------------

def enable_client(client_id: str, compose_dir: str) -> None:
    """Run docker compose exec mysql ... to flip is_enabled = 1."""
    sql = f"UPDATE oauth_clients SET is_enabled = 1 WHERE client_id = '{client_id}';"
    cmd = [
        "docker", "compose", "exec", "-T", "mysql",
        "mariadb", "-u", "openemr", "-popenemr", "openemr",
        "-e", sql,
    ]

    print(f"Enabling client in database (compose dir: {compose_dir}) ...")
    result = subprocess.run(cmd, cwd=compose_dir, capture_output=True, text=True)

    if result.returncode != 0:
        print("Failed to enable client in database:", file=sys.stderr)
        print(result.stderr, file=sys.stderr)
        sys.exit(1)

    print("  Client enabled.")


# ---------------------------------------------------------------------------
# Step 3 -- Playwright authorization-code flow
# ---------------------------------------------------------------------------

async def authorize(
    base_url: str, client_id: str, redirect_uri: str, oe_pass: str
) -> str:
    """Drive the browser through login + consent and return the auth code."""
    authorize_url = (
        f"{base_url}/oauth2/default/authorize?"
        + urllib.parse.urlencode(
            {
                "response_type": "code",
                "client_id": client_id,
                "redirect_uri": redirect_uri,
                "scope": SCOPES,
                "state": "bootstrap",
            }
        )
    )

    print("Launching headless browser for authorization ...")
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(headless=True)
        context = await browser.new_context(ignore_https_errors=True)
        page = await context.new_page()

        # Navigate to the authorize endpoint
        print(f"  Navigating to authorize URL ...")
        await page.goto(authorize_url, wait_until="networkidle")

        # Fill and submit the login form
        print("  Filling login form (admin) ...")
        await page.fill('input[name="username"]', "admin")
        await page.fill('input[name="password"]', oe_pass)
        await page.click('button[type="submit"]')
        await page.wait_for_load_state("networkidle")

        # Click authorize on the consent screen
        print("  Clicking authorize on consent screen ...")
        await page.click('button[name="proceed"]')

        # Wait for redirect and extract the authorization code
        print("  Waiting for redirect ...")
        await page.wait_for_url(f"**{redirect_uri}*", timeout=15000)

        final_url = page.url
        await browser.close()

    parsed = urllib.parse.urlparse(final_url)
    qs = urllib.parse.parse_qs(parsed.query)

    if "code" not in qs:
        print(f"No authorization code in redirect URL: {final_url}", file=sys.stderr)
        sys.exit(1)

    code = qs["code"][0]
    print(f"  Authorization code obtained ({len(code)} chars).")
    return code


# ---------------------------------------------------------------------------
# Step 4 -- Exchange code for tokens
# ---------------------------------------------------------------------------

def exchange_code(
    base_url: str, client_id: str, client_secret: str,
    redirect_uri: str, code: str,
) -> dict:
    """POST to the token endpoint with the authorization code."""
    url = f"{base_url}/oauth2/default/token"
    payload = {
        "grant_type": "authorization_code",
        "client_id": client_id,
        "client_secret": client_secret,
        "redirect_uri": redirect_uri,
        "code": code,
    }

    print("Exchanging authorization code for tokens ...")
    with httpx.Client(verify=False, timeout=30) as client:
        resp = client.post(
            url,
            data=payload,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
        )

    if resp.status_code != 200:
        print(f"Token exchange failed (HTTP {resp.status_code}):", file=sys.stderr)
        print(resp.text, file=sys.stderr)
        sys.exit(1)

    data = resp.json()
    if "access_token" not in data:
        print("Token response missing access_token:", file=sys.stderr)
        print(json.dumps(data, indent=2), file=sys.stderr)
        sys.exit(1)

    print("  Tokens received.")
    return data


# ---------------------------------------------------------------------------
# Step 5 -- Write credentials file
# ---------------------------------------------------------------------------

def write_env(
    output_path: str, client_id: str, client_secret: str,
    access_token: str, refresh_token: str,
) -> None:
    """Write the four credential values to the output file."""
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        f"OPENEMR_CLIENT_ID={client_id}\n"
        f"OPENEMR_CLIENT_SECRET={client_secret}\n"
        f"OPENEMR_ACCESS_TOKEN={access_token}\n"
        f"OPENEMR_REFRESH_TOKEN={refresh_token}\n"
    )
    print(f"Credentials written to {path.resolve()}")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

async def main() -> None:
    args = parse_args()
    base_url = args.base_url.rstrip("/")
    redirect_uri = f"{base_url}/swagger/oauth2-redirect.html"

    # 1. Register
    reg = register_client(base_url)
    client_id = reg["client_id"]
    client_secret = reg["client_secret"]

    # 2. Enable in DB
    enable_client(client_id, compose_dir=args.compose_dir)

    # 3. Authorize via browser
    code = await authorize(base_url, client_id, redirect_uri, args.oe_pass)

    # 4. Exchange code for tokens
    tokens = exchange_code(base_url, client_id, client_secret, redirect_uri, code)

    # 5. Write .env.local
    write_env(
        args.output,
        client_id,
        client_secret,
        tokens["access_token"],
        tokens["refresh_token"],
    )

    print("Bootstrap complete.")


if __name__ == "__main__":
    asyncio.run(main())
