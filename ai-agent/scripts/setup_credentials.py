#!/usr/bin/env python3
"""Bootstrap OAuth2 credentials for the OpenEMR AI Agent.

Zero external dependencies — uses only Python stdlib (urllib, json, ssl).

Flow:
  1. Register an OAuth2 client with OpenEMR
  2. Enable the client in the database (auto via docker exec, or print SQL)
  3. Obtain tokens via password grant
  4. Write credentials to .env.local
"""

import argparse
import json
import ssl
import subprocess
import sys
import urllib.error
import urllib.request


SCOPES = (
    "openid offline_access api:fhir "
    "user/Patient.read "
    "user/AllergyIntolerance.read "
    "user/Condition.read "
    "user/DocumentReference.read "
    "user/Encounter.read "
    "user/Immunization.read "
    "user/MedicationRequest.read "
    "user/Observation.read "
    "user/Procedure.read"
)

# SSL context that accepts self-signed certificates (common in dev/local setups)
_ssl_ctx = ssl.create_default_context()
_ssl_ctx.check_hostname = False
_ssl_ctx.verify_mode = ssl.CERT_NONE


def _post_json(url, data):
    """POST JSON payload, return parsed response."""
    body = json.dumps(data).encode()
    req = urllib.request.Request(
        url, data=body, headers={"Content-Type": "application/json"}, method="POST"
    )
    try:
        with urllib.request.urlopen(req, context=_ssl_ctx) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as e:
        err_body = e.read().decode(errors="replace")
        print(f"HTTP {e.code} from {url}:", file=sys.stderr)
        print(err_body, file=sys.stderr)
        sys.exit(1)
    except urllib.error.URLError as e:
        print(f"Connection failed to {url}: {e.reason}", file=sys.stderr)
        print("Check that OpenEMR is running and the URL is correct.", file=sys.stderr)
        sys.exit(1)


def _post_form(url, data):
    """POST form-encoded payload, return parsed response."""
    body = urllib.parse.urlencode(data).encode()
    req = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, context=_ssl_ctx) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as e:
        return {"_error": True, "_status": e.code, "_body": e.read().decode(errors="replace")}
    except urllib.error.URLError as e:
        print(f"Connection failed to {url}: {e.reason}", file=sys.stderr)
        sys.exit(1)


# Need urllib.parse for form encoding
import urllib.parse  # noqa: E402


# ---------------------------------------------------------------------------
# Step 1 — Register OAuth2 client
# ---------------------------------------------------------------------------

def register_client(base_url):
    """POST to /oauth2/default/registration and return response."""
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
    data = _post_json(url, payload)
    print(f"  client_id:   {data['client_id']}")
    print(f"  client_name: {data.get('client_name', 'n/a')}")
    return data


# ---------------------------------------------------------------------------
# Step 2 — Enable client in database
# ---------------------------------------------------------------------------

def enable_client(client_id, docker_exec=None, compose_dir="."):
    """Enable the OAuth2 client. Auto-run via docker exec or print SQL."""
    sql = f"UPDATE oauth_clients SET is_enabled = 1 WHERE client_id = '{client_id}';"

    if docker_exec:
        cmd = [
            "docker", "compose", "exec", "-T", docker_exec,
            "mariadb", "-u", "openemr", "-popenemr", "openemr",
            "-e", sql,
        ]
        print(f"Enabling client via docker exec ({docker_exec}) ...")
        result = subprocess.run(cmd, cwd=compose_dir, capture_output=True, text=True)

        if result.returncode != 0:
            print("Failed to enable client:", file=sys.stderr)
            print(result.stderr, file=sys.stderr)
            print()
            print("You can enable it manually by running this SQL against your OpenEMR database:")
            print(f"  {sql}")
            print()
            _wait_for_manual_enable()
        else:
            print("  Client enabled.")
    else:
        print()
        print("The OAuth2 client must be enabled in the database before it can be used.")
        print("Run this SQL against your OpenEMR database:")
        print()
        print(f"  {sql}")
        print()
        _wait_for_manual_enable()


def _wait_for_manual_enable():
    """Prompt user to confirm they've enabled the client."""
    try:
        input("Press Enter after you've enabled the client (or Ctrl+C to abort): ")
    except KeyboardInterrupt:
        print("\nAborted.")
        sys.exit(1)


# ---------------------------------------------------------------------------
# Step 3 — Obtain tokens via password grant
# ---------------------------------------------------------------------------

def obtain_tokens(base_url, client_id, client_secret, admin_password):
    """Use password grant to get access + refresh tokens."""
    url = f"{base_url}/oauth2/default/token"
    data = {
        "grant_type": "password",
        "client_id": client_id,
        "client_secret": client_secret,
        "username": "admin",
        "password": admin_password,
        "user_role": "users",
        "scope": SCOPES,
    }

    print("Requesting tokens via password grant ...")
    result = _post_form(url, data)

    if result.get("_error"):
        body = result["_body"]
        status = result["_status"]

        # Detect password grant not enabled
        if "password grant is not enabled" in body.lower() or status == 400:
            print(f"\nError: Password grant failed (HTTP {status}).", file=sys.stderr)
            print(file=sys.stderr)
            print("Password grant may not be enabled in OpenEMR.", file=sys.stderr)
            print("To enable it:", file=sys.stderr)
            print("  1. Go to Admin > Config > Connectors", file=sys.stderr)
            print('  2. Set "OAuth2 Password Grant" to "on (all users)"', file=sys.stderr)
            print(file=sys.stderr)
            print(f"Server response: {body}", file=sys.stderr)
        else:
            print(f"\nToken request failed (HTTP {status}):", file=sys.stderr)
            print(body, file=sys.stderr)
        sys.exit(1)

    if "access_token" not in result:
        print("Token response missing access_token:", file=sys.stderr)
        print(json.dumps(result, indent=2), file=sys.stderr)
        sys.exit(1)

    print("  Tokens obtained successfully.")
    return result


# ---------------------------------------------------------------------------
# Step 4 — Write credentials file
# ---------------------------------------------------------------------------

def write_env(output_path, client_id, client_secret, admin_password,
              access_token, refresh_token):
    """Write credentials to the output file."""
    content = (
        f"OPENEMR_CLIENT_ID={client_id}\n"
        f"OPENEMR_CLIENT_SECRET={client_secret}\n"
        f"OPENEMR_PASSWORD={admin_password}\n"
        f"OPENEMR_ACCESS_TOKEN={access_token}\n"
        f"OPENEMR_REFRESH_TOKEN={refresh_token}\n"
    )
    with open(output_path, "w") as f:
        f.write(content)
    print(f"Credentials written to {output_path}")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(
        description="Bootstrap OAuth2 credentials for the OpenEMR AI Agent. "
                    "No external dependencies required."
    )
    parser.add_argument(
        "--base-url", required=True,
        help="OpenEMR base URL (e.g., https://localhost:9300)",
    )
    parser.add_argument(
        "--admin-password", default="pass",
        help="OpenEMR admin password (default: pass)",
    )
    parser.add_argument(
        "--output", default=".env.local",
        help="Path for output credentials file (default: .env.local)",
    )
    parser.add_argument(
        "--docker-exec",
        help="Docker Compose service name for MySQL to auto-enable the client "
             "(e.g., 'mysql'). If omitted, prints SQL for manual execution.",
    )
    parser.add_argument(
        "--compose-dir", default=".",
        help="Path to directory containing docker-compose.yml (default: current dir)",
    )
    args = parser.parse_args()

    base_url = args.base_url.rstrip("/")

    # 1. Register OAuth2 client
    reg = register_client(base_url)
    client_id = reg["client_id"]
    client_secret = reg["client_secret"]

    # 2. Enable in database
    enable_client(client_id, docker_exec=args.docker_exec, compose_dir=args.compose_dir)

    # 3. Get tokens via password grant
    tokens = obtain_tokens(base_url, client_id, client_secret, args.admin_password)

    # 4. Write credentials
    write_env(
        args.output,
        client_id,
        client_secret,
        args.admin_password,
        tokens["access_token"],
        tokens.get("refresh_token", ""),
    )

    print()
    print("Setup complete! Next steps:")
    print(f"  1. Copy credentials into the agent container:")
    print(f"     docker compose cp {args.output} ai-agent:/data/.env.local")
    print(f"  2. Restart the agent:")
    print(f"     docker compose restart ai-agent")


if __name__ == "__main__":
    main()
