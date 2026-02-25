"""Unit tests for app.main — FastAPI endpoints."""

from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

from app.agent import AgentResult
from app.main import app


@pytest.fixture
def client():
    return TestClient(app)


class TestHealthEndpoint:
    def test_returns_ok(self, client):
        resp = client.get("/api/health")
        assert resp.status_code == 200
        assert resp.json() == {"status": "ok"}

    def test_method_not_allowed_post(self, client):
        resp = client.post("/api/health")
        assert resp.status_code == 405


class TestChatEndpoint:
    @patch("app.main.run_agent", new_callable=AsyncMock)
    def test_returns_agent_response(self, mock_run, client):
        mock_run.return_value = AgentResult(response="Medication review complete.", tools_called=[])
        resp = client.post(
            "/api/chat",
            json={"patient_id": "p1", "message": "Check meds"},
        )
        assert resp.status_code == 200
        assert resp.json()["response"] == "Medication review complete."
        mock_run.assert_awaited_once_with("p1", "Check meds", "default")

    @patch("app.main.run_agent", new_callable=AsyncMock)
    def test_includes_session_id(self, mock_run, client):
        mock_run.return_value = AgentResult(response="OK", tools_called=[])
        resp = client.post(
            "/api/chat",
            json={"patient_id": "p1", "message": "hi"},
        )
        assert resp.json()["session_id"] == "default"

    @patch("app.main.run_agent", new_callable=AsyncMock)
    def test_custom_session_id(self, mock_run, client):
        mock_run.return_value = AgentResult(response="OK", tools_called=[])
        resp = client.post(
            "/api/chat",
            json={"patient_id": "p1", "message": "hi", "session_id": "sess-42"},
        )
        assert resp.status_code == 200
        assert resp.json()["session_id"] == "sess-42"
        mock_run.assert_awaited_once_with("p1", "hi", "sess-42")

    def test_missing_patient_id(self, client):
        resp = client.post("/api/chat", json={"message": "hi"})
        assert resp.status_code == 422

    def test_missing_message(self, client):
        resp = client.post("/api/chat", json={"patient_id": "p1"})
        assert resp.status_code == 422

    @patch("app.main.run_agent", new_callable=AsyncMock)
    def test_agent_error_returns_500(self, mock_run, client):
        mock_run.side_effect = RuntimeError("LLM timeout")
        resp = client.post(
            "/api/chat",
            json={"patient_id": "p1", "message": "hi"},
        )
        assert resp.status_code == 500
        assert "detail" in resp.json()


class TestHistoryEndpoint:
    @patch("app.main.get_history", new_callable=AsyncMock)
    def test_returns_message_list(self, mock_hist, client):
        mock_hist.return_value = [
            {"role": "user", "content": "Check meds"},
            {"role": "assistant", "content": "Here are your medications."},
        ]
        resp = client.get(
            "/api/chat/history",
            params={"session_id": "s1", "patient_id": "p1"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert len(data) == 2
        assert data[0]["role"] == "user"
        assert data[1]["role"] == "assistant"

    @patch("app.main.get_history", new_callable=AsyncMock)
    def test_empty_session(self, mock_hist, client):
        mock_hist.return_value = []
        resp = client.get(
            "/api/chat/history",
            params={"session_id": "no-such", "patient_id": "p1"},
        )
        assert resp.status_code == 200
        assert resp.json() == []

    def test_missing_session_id(self, client):
        resp = client.get(
            "/api/chat/history",
            params={"patient_id": "p1"},
        )
        assert resp.status_code == 422

    def test_missing_patient_id(self, client):
        resp = client.get(
            "/api/chat/history",
            params={"session_id": "s1"},
        )
        assert resp.status_code == 422


class TestCORS:
    def test_cors_headers_present(self, client):
        resp = client.options(
            "/api/health",
            headers={
                "Origin": "https://localhost:9300",
                "Access-Control-Request-Method": "GET",
            },
        )
        assert "access-control-allow-origin" in resp.headers
