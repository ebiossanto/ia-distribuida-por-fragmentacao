"""Tests for API key authentication (ncap_brain HTTP API)."""

import pytest
from fastapi.testclient import TestClient

from ncap_brain.api.http_server import create_app
from ncap_brain.brain.model_client import DeterministicStubModel
from ncap_brain.brain.orchestrator import BrainOrchestrator
from ncap_brain.cells.registry import CellRegistry
from ncap_brain.cells.tools import ToolGateway
from ncap_brain.security.api_auth import (
    ApiKeyAuth,
    generate_api_key,
    load_api_keys_from_env,
)
from ncap_brain.security.policy import PolicyGate


def _make_app(api_keys=None, approval_store=None) -> TestClient:
    orch = BrainOrchestrator(
        model_client=DeterministicStubModel(delay_ms=0),
        policy_gate=PolicyGate(),
        tool_gateway=ToolGateway(),
        cell_registry=CellRegistry(),
        config={},
        approval_store=approval_store,
    )
    app = create_app(orchestrator=orch, api_keys=api_keys)
    return TestClient(app)


class TestApiKeyAuthUnit:
    def test_disabled_without_keys(self):
        auth = ApiKeyAuth([])
        assert auth.enabled is False
        assert auth.is_valid(None) is True
        assert auth.is_valid("qualquer") is True

    def test_enabled_with_keys(self):
        auth = ApiKeyAuth(["k1"])
        assert auth.enabled is True
        assert auth.key_count == 1
        assert auth.is_valid("k1") is True
        assert auth.is_valid("errada") is False
        assert auth.is_valid(None) is False
        assert auth.is_valid("") is False

    def test_multiple_keys_rotation_window(self):
        auth = ApiKeyAuth(["antiga", "nova"])
        assert auth.is_valid("antiga") is True
        assert auth.is_valid("nova") is True

    def test_extract_bearer(self):
        assert ApiKeyAuth.extract_key({"authorization": "Bearer abc"}) == "abc"
        assert ApiKeyAuth.extract_key({"authorization": "bearer abc"}) == "abc"
        assert ApiKeyAuth.extract_key({"authorization": "BEARER abc"}) == "abc"

    def test_extract_api_key_header(self):
        assert ApiKeyAuth.extract_key({"x-api-key": "abc123"}) == "abc123"

    def test_extract_missing(self):
        assert ApiKeyAuth.extract_key({}) is None
        assert ApiKeyAuth.extract_key({"authorization": "Basic x"}) is None

    def test_extract_prefers_bearer(self):
        headers = {"authorization": "Bearer b1", "x-api-key": "x1"}
        assert ApiKeyAuth.extract_key(headers) == "b1"

    def test_load_from_env(self, monkeypatch):
        monkeypatch.setenv("NCAP_API_KEY", "  k1 , k2 ,,  ")
        assert load_api_keys_from_env() == ["k1", "k2"]

    def test_load_from_env_empty(self, monkeypatch):
        monkeypatch.delenv("NCAP_API_KEY", raising=False)
        assert load_api_keys_from_env() == []

    def test_generate_key(self):
        k1, k2 = generate_api_key(), generate_api_key()
        assert k1 != k2
        assert len(k1) >= 32


class TestAPIWithAuthentication:
    @pytest.fixture
    def client(self):
        from ncap_brain.security.approvals import HumanApprovalStore

        with _make_app(
            api_keys=["chave-secreta"], approval_store=HumanApprovalStore()
        ) as c:
            yield c

    def test_no_header_is_401(self, client):
        resp = client.post("/v1/brain/chat", json={"goal": "status do sistema"})
        assert resp.status_code == 401
        assert resp.json()["detail"] == "Missing or invalid API key"
        assert resp.headers["WWW-Authenticate"] == "Bearer"

    def test_wrong_key_is_401(self, client):
        resp = client.post(
            "/v1/brain/chat",
            json={"goal": "status do sistema"},
            headers={"Authorization": "Bearer errada"},
        )
        assert resp.status_code == 401

    def test_bearer_works(self, client):
        resp = client.post(
            "/v1/brain/chat",
            json={"goal": "status do sistema"},
            headers={"Authorization": "Bearer chave-secreta"},
        )
        assert resp.status_code == 200
        assert resp.json()["success"] is True

    def test_api_key_header_works(self, client):
        resp = client.get(
            "/v1/brain/stats", headers={"X-API-Key": "chave-secreta"}
        )
        assert resp.status_code == 200

    def test_health_is_protected(self, client):
        assert client.get("/v1/brain/health").status_code == 401
        resp = client.get(
            "/v1/brain/health", headers={"X-API-Key": "chave-secreta"}
        )
        assert resp.status_code == 200

    def test_metrics_is_protected(self, client):
        assert client.get("/metrics").status_code == 401
        resp = client.get("/metrics", headers={"X-API-Key": "chave-secreta"})
        assert resp.status_code == 200

    def test_approval_flow_requires_key(self, client):
        h = {"Authorization": "Bearer chave-secreta"}
        data = client.post(
            "/v1/brain/chat", json={"goal": "ligar o led"}, headers=h
        ).json()
        assert data["status"] == "awaiting_approval"
        approval_id = data["approval"]["approval_id"]
        # decidir sem chave continua negado
        assert client.post(
            "/v1/brain/approve",
            json={"approval_id": approval_id, "decision": "approve"},
        ).status_code == 401
        resp = client.post(
            "/v1/brain/approve",
            json={"approval_id": approval_id, "decision": "approve"},
            headers=h,
        )
        assert resp.status_code == 200


class TestAPIDevMode:
    def test_empty_keys_is_open(self):
        with _make_app(api_keys=[]) as client:
            resp = client.post("/v1/brain/chat", json={"goal": "status do sistema"})
            assert resp.status_code == 200

    def test_env_keys_are_used_by_default(self, monkeypatch):
        monkeypatch.setenv("NCAP_API_KEY", "vinda-do-env")
        with _make_app(api_keys=None) as client:
            assert client.get("/v1/brain/stats").status_code == 401
            resp = client.get(
                "/v1/brain/stats", headers={"X-API-Key": "vinda-do-env"}
            )
            assert resp.status_code == 200

    def test_rotation_window_both_keys_work(self):
        with _make_app(api_keys=["antiga", "nova"]) as client:
            for key in ("antiga", "nova"):
                resp = client.get(
                    "/v1/brain/stats", headers={"X-API-Key": key}
                )
                assert resp.status_code == 200
