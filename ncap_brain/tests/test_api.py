"""Tests for the ncap_brain HTTP API (stub orchestrator, no hardware)."""

import pytest
from fastapi.testclient import TestClient

from ncap_brain.api.http_server import create_app
from ncap_brain.brain.model_client import DeterministicStubModel
from ncap_brain.brain.orchestrator import BrainOrchestrator
from ncap_brain.cells.registry import CellRegistry
from ncap_brain.cells.tools import ToolGateway
from ncap_brain.security.policy import PolicyGate


def _make_orchestrator() -> BrainOrchestrator:
    return BrainOrchestrator(
        model_client=DeterministicStubModel(delay_ms=0),
        policy_gate=PolicyGate(),
        tool_gateway=ToolGateway(),
        cell_registry=CellRegistry(),
        config={},
    )


@pytest.fixture()
def client():
    app = create_app(orchestrator=_make_orchestrator())
    with TestClient(app) as c:
        yield c


class TestChatEndpoint:
    def test_chat_temperature_goal(self, client):
        resp = client.post("/v1/brain/chat", json={"goal": "verificar temperatura"})
        assert resp.status_code == 200
        data = resp.json()
        assert data["success"] is True
        assert "temperature" in str(data["evidence"]).lower()
        assert data["plan"]["goal"] == "verificar temperatura"
        assert data["plan_id"].startswith("plan-")
        assert isinstance(data["execution_time_ms"], float)

    def test_chat_system_status_goal(self, client):
        resp = client.post("/v1/brain/chat", json={"goal": "status do sistema"})
        assert resp.status_code == 200
        assert resp.json()["success"] is True

    def test_chat_rejects_empty_goal(self, client):
        resp = client.post("/v1/brain/chat", json={"goal": ""})
        assert resp.status_code == 422

    def test_chat_rejects_missing_goal(self, client):
        resp = client.post("/v1/brain/chat", json={})
        assert resp.status_code == 422

    def test_chat_rejects_oversized_goal(self, client):
        resp = client.post("/v1/brain/chat", json={"goal": "x" * 1001})
        assert resp.status_code == 422


class TestHealthEndpoint:
    def test_health_reports_healthy(self, client):
        resp = client.get("/v1/brain/health")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "healthy"
        assert data["model_available"] is True
        assert "total_cells" in data["cells"]
        assert "plans_executed" in data["stats"]


class TestStatsEndpoint:
    def test_stats_after_execution(self, client):
        client.post("/v1/brain/chat", json={"goal": "verificar temperatura"})
        resp = client.get("/v1/brain/stats")
        assert resp.status_code == 200
        data = resp.json()
        assert data["plans_executed"] == 1
        assert data["plans_succeeded"] == 1
        assert data["success_rate"] == 1.0


class TestCellsEndpoint:
    def test_cells_empty_registry(self, client):
        resp = client.get("/v1/brain/cells")
        assert resp.status_code == 200
        assert resp.json()["total_cells"] == 0


class TestRegionsEndpoint:
    def test_regions_shape(self, client):
        resp = client.get("/v1/brain/regions")
        assert resp.status_code == 200
        # sem organismo injetado: resposta padrao com zeros
        assert resp.json() == {"regions": 0, "mappings": 0}


class TestMetricsEndpoint:
    def test_metrics_is_prometheus_text(self, client):
        client.get("/v1/brain/health")
        resp = client.get("/metrics")
        assert resp.status_code == 200
        assert "ncap_brain_requests_total" in resp.text


class TestApproveEndpoint:
    """Endpoint de aprovação humana (fluxo completo em test_approvals.py)."""

    def test_approve_requires_payload(self, client):
        resp = client.post("/v1/brain/approve", json={})
        assert resp.status_code == 422

    def test_approve_invalid_decision_rejected(self, client):
        resp = client.post(
            "/v1/brain/approve",
            json={"approval_id": "x", "decision": "talvez"},
        )
        assert resp.status_code == 422

    def test_approve_503_without_store(self, client):
        # O orquestrador injetado neste fixture não tem approval_store.
        resp = client.post(
            "/v1/brain/approve",
            json={"approval_id": "x", "decision": "approve"},
        )
        assert resp.status_code == 503
