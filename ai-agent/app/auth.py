"""OpenEMR OAuth2 token management."""

import base64
import json
import logging
import os
import time
from pathlib import Path

import httpx

logger = logging.getLogger(__name__)

_ENV_FILE = Path(
    os.environ.get(
        "OPENEMR_ENV_FILE",
        str(Path(__file__).resolve().parent.parent.parent / ".env.local"),
    )
)

_OPENEMR_TOKEN_URL = os.environ.get(
    "OPENEMR_TOKEN_URL", "https://localhost:9300/oauth2/default/token"
)


def _load_env(path: Path) -> dict[str, str]:
    env = {}
    if not path.exists():
        return env
    for line in path.read_text().splitlines():
        line = line.strip()
        if line and "=" in line and not line.startswith("#"):
            key, value = line.split("=", 1)
            env[key] = value
    return env


def _save_env(path: Path, env: dict[str, str]) -> None:
    lines = [f"{k}={v}" for k, v in env.items()]
    try:
        path.write_text("\n".join(lines) + "\n")
    except OSError as exc:
        # In env-var-only deployments (ECS, Fargate) the file path may not
        # be writable.  Log but don't crash — tokens still work in memory.
        logger.warning("Could not persist tokens to %s: %s", path, exc)


def _decode_jwt_exp(token: str) -> int:
    payload = token.split(".")[1]
    payload += "=" * (4 - len(payload) % 4)
    data = json.loads(base64.urlsafe_b64decode(payload))
    return data.get("exp", 0)


class TokenManager:
    """Manages OpenEMR OAuth2 access tokens with auto-refresh."""

    def __init__(self, env_file: Path = _ENV_FILE) -> None:
        self._env_file = env_file
        self._env = _load_env(env_file)
        # Fall back to os.environ for keys not in the env file
        # (ECS injects secrets as environment variables, not files)
        for key in (
            "OPENEMR_CLIENT_ID", "OPENEMR_CLIENT_SECRET",
            "OPENEMR_PASSWORD", "OPENEMR_ACCESS_TOKEN", "OPENEMR_REFRESH_TOKEN",
        ):
            if key not in self._env and key in os.environ:
                self._env[key] = os.environ[key]
        self._access_token: str = self._env.get("OPENEMR_ACCESS_TOKEN", "")

    def _is_valid(self, buffer_seconds: int = 300) -> bool:
        try:
            exp = _decode_jwt_exp(self._access_token)
            return time.time() < (exp - buffer_seconds)
        except Exception:
            return False

    async def _refresh(self) -> None:
        # Re-read env in case another process updated tokens
        self._env = _load_env(self._env_file)

        refresh_token = self._env.get("OPENEMR_REFRESH_TOKEN", "")
        use_password_grant = not refresh_token or refresh_token == "null"

        async with httpx.AsyncClient(verify=False) as client:
            if use_password_grant:
                logger.info("Refreshing token via password grant")
                resp = await client.post(
                    _OPENEMR_TOKEN_URL,
                    data={
                        "grant_type": "password",
                        "client_id": self._env["OPENEMR_CLIENT_ID"],
                        "client_secret": self._env["OPENEMR_CLIENT_SECRET"],
                        "username": self._env.get("OPENEMR_USERNAME", "admin"),
                        "password": self._env["OPENEMR_PASSWORD"],
                        "user_role": "users",
                        "scope": self._env.get(
                            "OPENEMR_SCOPES",
                            "openid api:fhir user/AllergyIntolerance.read "
                            "user/Condition.read user/DocumentReference.read "
                            "user/Encounter.read user/Immunization.read "
                            "user/MedicationRequest.read user/Observation.read "
                            "user/Patient.read user/Procedure.read",
                        ),
                    },
                )
            else:
                logger.info("Refreshing token via refresh_token grant")
                resp = await client.post(
                    _OPENEMR_TOKEN_URL,
                    data={
                        "grant_type": "refresh_token",
                        "client_id": self._env["OPENEMR_CLIENT_ID"],
                        "client_secret": self._env["OPENEMR_CLIENT_SECRET"],
                        "refresh_token": refresh_token,
                    },
                )

            if resp.status_code != 200:
                body = resp.text
                if "password grant is not enabled" in body.lower():
                    logger.error(
                        "Password grant is disabled in OpenEMR. "
                        "Enable it at Admin > Config > Connectors > "
                        'OAuth2 Password Grant > "on (all users)".'
                    )
                resp.raise_for_status()

            result = resp.json()

        self._access_token = result["access_token"]
        self._env["OPENEMR_ACCESS_TOKEN"] = result["access_token"]
        if "refresh_token" in result:
            self._env["OPENEMR_REFRESH_TOKEN"] = result["refresh_token"]
        _save_env(self._env_file, self._env)

    async def get_headers(self) -> dict[str, str]:
        """Return Authorization header, refreshing the token if needed."""
        if not self._is_valid():
            await self._refresh()
        return {"Authorization": f"Bearer {self._access_token}"}


# Module-level singleton
token_manager = TokenManager()
