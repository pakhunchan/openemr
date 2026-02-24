#!/usr/bin/env python3
"""Refresh OpenEMR OAuth2 tokens and update .env.local."""

import json
import ssl
import sys
import time
import base64
import urllib.request
import urllib.parse
from pathlib import Path

ENV_FILE = Path(__file__).parent / ".env.local"


def load_env():
    """Load key=value pairs from .env.local."""
    env = {}
    for line in ENV_FILE.read_text().splitlines():
        line = line.strip()
        if line and "=" in line and not line.startswith("#"):
            key, value = line.split("=", 1)
            env[key] = value
    return env


def save_env(env):
    """Write key=value pairs back to .env.local."""
    lines = [f"{k}={v}" for k, v in env.items()]
    ENV_FILE.write_text("\n".join(lines) + "\n")


def decode_jwt_exp(token):
    """Extract expiration timestamp from a JWT."""
    payload = token.split(".")[1]
    payload += "=" * (4 - len(payload) % 4)
    data = json.loads(base64.urlsafe_b64decode(payload))
    return data.get("exp", 0)


def is_token_valid(token, buffer_seconds=300):
    """Check if access token is valid with a 5-minute buffer."""
    try:
        exp = decode_jwt_exp(token)
        return time.time() < (exp - buffer_seconds)
    except Exception:
        return False


def refresh_tokens(env):
    """Exchange refresh token for new access + refresh tokens."""
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE

    data = urllib.parse.urlencode({
        "grant_type": "refresh_token",
        "client_id": env["OPENEMR_CLIENT_ID"],
        "client_secret": env["OPENEMR_CLIENT_SECRET"],
        "refresh_token": env["OPENEMR_REFRESH_TOKEN"],
    }).encode()

    req = urllib.request.Request(
        "https://localhost:9300/oauth2/default/token",
        data=data,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )

    with urllib.request.urlopen(req, context=ctx) as resp:
        return json.loads(resp.read())


def main():
    force = "--force" in sys.argv

    env = load_env()

    if not force and is_token_valid(env.get("OPENEMR_ACCESS_TOKEN", "")):
        exp = decode_jwt_exp(env["OPENEMR_ACCESS_TOKEN"])
        remaining = exp - time.time()
        print(f"Access token still valid ({remaining/60:.0f} min remaining). Use --force to refresh anyway.")
        return

    print("Refreshing tokens...")
    result = refresh_tokens(env)

    if "access_token" not in result:
        print(f"Error: {json.dumps(result, indent=2)}", file=sys.stderr)
        sys.exit(1)

    env["OPENEMR_ACCESS_TOKEN"] = result["access_token"]
    env["OPENEMR_REFRESH_TOKEN"] = result["refresh_token"]
    save_env(env)

    exp = decode_jwt_exp(result["access_token"])
    remaining = exp - time.time()
    print(f"Tokens refreshed. New access token valid for {remaining/60:.0f} min.")


if __name__ == "__main__":
    main()
