"""Unit tests for app.auth — token management."""

import base64
import json
import time
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.auth import TokenManager, _decode_jwt_exp, _load_env, _save_env


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_jwt(exp: int) -> str:
    """Build a minimal JWT with a given exp claim."""
    header = base64.urlsafe_b64encode(json.dumps({"alg": "none"}).encode()).rstrip(b"=").decode()
    payload = base64.urlsafe_b64encode(json.dumps({"exp": exp}).encode()).rstrip(b"=").decode()
    return f"{header}.{payload}.fakesig"


def _write_env(path: Path, env: dict[str, str]) -> None:
    path.write_text("\n".join(f"{k}={v}" for k, v in env.items()) + "\n")


def _make_env_file(tmp_path: Path, exp_offset: int = 3600) -> Path:
    """Create a .env.local with a token expiring at now + exp_offset."""
    env_file = tmp_path / ".env.local"
    token = _make_jwt(int(time.time()) + exp_offset)
    _write_env(env_file, {
        "OPENEMR_CLIENT_ID": "test-client-id",
        "OPENEMR_CLIENT_SECRET": "test-client-secret",
        "OPENEMR_ACCESS_TOKEN": token,
        "OPENEMR_REFRESH_TOKEN": "test-refresh-token",
    })
    return env_file


# ---------------------------------------------------------------------------
# _load_env / _save_env
# ---------------------------------------------------------------------------

class TestLoadEnv:
    def test_parses_key_value(self, tmp_path):
        f = tmp_path / ".env"
        f.write_text("FOO=bar\nBAZ=qux\n")
        assert _load_env(f) == {"FOO": "bar", "BAZ": "qux"}

    def test_skips_comments_and_blanks(self, tmp_path):
        f = tmp_path / ".env"
        f.write_text("# comment\n\nKEY=val\n  \n")
        assert _load_env(f) == {"KEY": "val"}

    def test_handles_equals_in_value(self, tmp_path):
        f = tmp_path / ".env"
        f.write_text("TOKEN=abc=def==\n")
        assert _load_env(f) == {"TOKEN": "abc=def=="}

    def test_empty_file(self, tmp_path):
        f = tmp_path / ".env"
        f.write_text("")
        assert _load_env(f) == {}


class TestSaveEnv:
    def test_roundtrip(self, tmp_path):
        f = tmp_path / ".env"
        env = {"A": "1", "B": "2"}
        _save_env(f, env)
        assert _load_env(f) == env

    def test_preserves_complex_values(self, tmp_path):
        f = tmp_path / ".env"
        env = {"TOKEN": "eyJ0eXAi.eyJleHA.sig=="}
        _save_env(f, env)
        assert _load_env(f) == env


# ---------------------------------------------------------------------------
# _decode_jwt_exp
# ---------------------------------------------------------------------------

class TestDecodeJwtExp:
    def test_extracts_exp(self):
        exp_time = 1700000000
        token = _make_jwt(exp_time)
        assert _decode_jwt_exp(token) == exp_time

    def test_returns_zero_if_no_exp(self):
        header = base64.urlsafe_b64encode(b'{"alg":"none"}').rstrip(b"=").decode()
        payload = base64.urlsafe_b64encode(b'{"sub":"user"}').rstrip(b"=").decode()
        token = f"{header}.{payload}.sig"
        assert _decode_jwt_exp(token) == 0

    def test_raises_on_garbage(self):
        with pytest.raises(Exception):
            _decode_jwt_exp("not.a.jwt.at.all")


# ---------------------------------------------------------------------------
# TokenManager._is_valid
# ---------------------------------------------------------------------------

class TestTokenValidity:
    def test_valid_token(self, tmp_path):
        env_file = _make_env_file(tmp_path, exp_offset=3600)  # 1h from now
        tm = TokenManager(env_file=env_file)
        assert tm._is_valid() is True

    def test_expired_token(self, tmp_path):
        env_file = _make_env_file(tmp_path, exp_offset=-60)  # 1min ago
        tm = TokenManager(env_file=env_file)
        assert tm._is_valid() is False

    def test_within_buffer(self, tmp_path):
        env_file = _make_env_file(tmp_path, exp_offset=200)  # 200s < 300s buffer
        tm = TokenManager(env_file=env_file)
        assert tm._is_valid() is False

    def test_just_outside_buffer(self, tmp_path):
        env_file = _make_env_file(tmp_path, exp_offset=400)  # 400s > 300s buffer
        tm = TokenManager(env_file=env_file)
        assert tm._is_valid() is True

    def test_empty_token(self, tmp_path):
        env_file = tmp_path / ".env.local"
        _write_env(env_file, {
            "OPENEMR_CLIENT_ID": "cid",
            "OPENEMR_CLIENT_SECRET": "cs",
            "OPENEMR_ACCESS_TOKEN": "",
            "OPENEMR_REFRESH_TOKEN": "rt",
        })
        tm = TokenManager(env_file=env_file)
        assert tm._is_valid() is False


# ---------------------------------------------------------------------------
# TokenManager._refresh
# ---------------------------------------------------------------------------

class TestTokenRefresh:
    @pytest.mark.asyncio
    async def test_refresh_updates_tokens(self, tmp_path):
        env_file = _make_env_file(tmp_path, exp_offset=-60)  # expired
        tm = TokenManager(env_file=env_file)

        new_access = _make_jwt(int(time.time()) + 3600)
        new_refresh = "new-refresh-token"

        mock_response = MagicMock()
        mock_response.json.return_value = {
            "access_token": new_access,
            "refresh_token": new_refresh,
        }

        mock_client = AsyncMock()
        mock_client.post.return_value = mock_response
        mock_client.__aenter__.return_value = mock_client
        mock_client.__aexit__.return_value = False

        with patch("app.auth.httpx.AsyncClient", return_value=mock_client):
            await tm._refresh()

        assert tm._access_token == new_access
        assert tm._env["OPENEMR_REFRESH_TOKEN"] == new_refresh

        # Verify .env.local was updated on disk
        saved = _load_env(env_file)
        assert saved["OPENEMR_ACCESS_TOKEN"] == new_access
        assert saved["OPENEMR_REFRESH_TOKEN"] == new_refresh

    @pytest.mark.asyncio
    async def test_refresh_sends_correct_params(self, tmp_path):
        env_file = _make_env_file(tmp_path, exp_offset=-60)
        tm = TokenManager(env_file=env_file)

        new_access = _make_jwt(int(time.time()) + 3600)
        mock_response = MagicMock()
        mock_response.json.return_value = {
            "access_token": new_access,
            "refresh_token": "rt2",
        }

        mock_client = AsyncMock()
        mock_client.post.return_value = mock_response
        mock_client.__aenter__.return_value = mock_client
        mock_client.__aexit__.return_value = False

        with patch("app.auth.httpx.AsyncClient", return_value=mock_client):
            await tm._refresh()

        call_kwargs = mock_client.post.call_args
        assert call_kwargs[1]["data"]["grant_type"] == "refresh_token"
        assert call_kwargs[1]["data"]["client_id"] == "test-client-id"
        assert call_kwargs[1]["data"]["client_secret"] == "test-client-secret"

    @pytest.mark.asyncio
    async def test_refresh_re_reads_env_file(self, tmp_path):
        """Refresh should re-read .env.local in case another process updated it."""
        env_file = _make_env_file(tmp_path, exp_offset=-60)
        tm = TokenManager(env_file=env_file)

        # Simulate another process updating the refresh token
        env = _load_env(env_file)
        env["OPENEMR_REFRESH_TOKEN"] = "externally-updated-token"
        _save_env(env_file, env)

        new_access = _make_jwt(int(time.time()) + 3600)
        mock_response = MagicMock()
        mock_response.json.return_value = {
            "access_token": new_access,
            "refresh_token": "rt-new",
        }

        mock_client = AsyncMock()
        mock_client.post.return_value = mock_response
        mock_client.__aenter__.return_value = mock_client
        mock_client.__aexit__.return_value = False

        with patch("app.auth.httpx.AsyncClient", return_value=mock_client):
            await tm._refresh()

        call_kwargs = mock_client.post.call_args
        assert call_kwargs[1]["data"]["refresh_token"] == "externally-updated-token"


# ---------------------------------------------------------------------------
# TokenManager.get_headers
# ---------------------------------------------------------------------------

class TestGetHeaders:
    @pytest.mark.asyncio
    async def test_returns_cached_when_valid(self, tmp_path):
        env_file = _make_env_file(tmp_path, exp_offset=3600)
        tm = TokenManager(env_file=env_file)

        with patch.object(tm, "_refresh", new_callable=AsyncMock) as mock_refresh:
            headers = await tm.get_headers()
            mock_refresh.assert_not_called()

        assert "Authorization" in headers
        assert headers["Authorization"].startswith("Bearer ")

    @pytest.mark.asyncio
    async def test_refreshes_when_expired(self, tmp_path):
        env_file = _make_env_file(tmp_path, exp_offset=-60)
        tm = TokenManager(env_file=env_file)

        new_token = _make_jwt(int(time.time()) + 3600)

        async def fake_refresh():
            tm._access_token = new_token

        with patch.object(tm, "_refresh", side_effect=fake_refresh):
            headers = await tm.get_headers()

        assert headers["Authorization"] == f"Bearer {new_token}"
