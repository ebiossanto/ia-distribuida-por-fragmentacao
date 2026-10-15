"""Tests for persistent human approval: store, orchestrator and API."""

import pytest
from fastapi.testclient import TestClient

from ncap_brain.api.http_server import create_app
from ncap_brain.brain.model_client import DeterministicStubModel
from ncap_brain.brain.orchestrator import BrainOrchestrator
from ncap_brain.cells.registry import CellRegistry
from ncap_brain.cells.tools import ToolGateway
from ncap_brain.security.approvals import Approval, HumanApprovalStore
from ncap_brain.security.policy import PolicyGate


class TestHumanApprovalStore:
    def test_request_creates_pending(self):
        store = HumanApprovalStore()
        app = store.request("ACTUATE_LED", {"state": "on"})
        assert isinstance(app, Approval)
        assert app.state == "PENDING"
        assert app.action == "ACTUATE_LED"
        assert app.decided_at is None
        assert store.get(app.approval_id) == app

    def test_request_is_idempotent_for_same_action(self):
        store = HumanApprovalStore()
        a1 = store.request("ACTUATE_LED", {"state": "on"})
        a2 = store.request("ACTUATE_LED", {"state": "on"})
        assert a1.approval_id == a2.approval_id

    def test_different_payload_is_different_action(self):
        store = HumanApprovalStore()
        a1 = store.request("ACTUATE_LED", {"state": "on"})
        a2 = store.request("ACTUATE_LED", {"state": "off"})
        a3 = store.request("ACTUATE_RELAY", {"state": "on"})
        assert len({a1.approval_id, a2.approval_id, a3.approval_id}) == 3

    def test_decide_approve(self):
        store = HumanApprovalStore()
        app = store.request("ACTUATE_LED", {"state": "on"})
        decided = store.decide(app.approval_id, approved=True, decided_by="euzebio")
        assert decided.state == "APPROVED"
        assert decided.decided_by == "euzebio"
        assert decided.decided_at is not None

    def test_decide_twice_fails(self):
        store = HumanApprovalStore()
        app = store.request("ACTUATE_LED", {"state": "on"})
        store.decide(app.approval_id, approved=True)
        with pytest.raises(ValueError):
            store.decide(app.approval_id, approved=False)

    def test_decide_unknown_id_fails(self):
        with pytest.raises(ValueError):
            HumanApprovalStore().decide("nao-existe", approved=True)

    def test_rejected_is_not_reused(self):
        store = HumanApprovalStore()
        app = store.request("ACTUATE_LED", {"state": "on"})
        store.decide(app.approval_id, approved=False)
        # novo pedido da mesma acao: rejeicao nao autoriza nem reimposta
        again = store.request("ACTUATE_LED", {"state": "on"})
        assert again.state == "PENDING"
        assert again.approval_id != app.approval_id

    def test_approved_is_returned_until_consumed(self):
        store = HumanApprovalStore()
        app = store.request("ACTUATE_LED", {"state": "on"})
        store.decide(app.approval_id, approved=True)
        reused = store.request("ACTUATE_LED", {"state": "on"})
        assert reused.approval_id == app.approval_id
        assert reused.state == "APPROVED"

    def test_consume_is_one_shot(self):
        store = HumanApprovalStore()
        app = store.request("ACTUATE_LED", {"state": "on"})
        store.decide(app.approval_id, approved=True)
        consumed = store.consume(app.approval_id)
        assert consumed.state == "CONSUMED"
        with pytest.raises(ValueError):
            store.consume(app.approval_id)
        # proxima execucao da mesma acao exige nova aprovacao
        fresh = store.request("ACTUATE_LED", {"state": "on"})
        assert fresh.state == "PENDING"
        assert fresh.approval_id != app.approval_id

    def test_consume_pending_fails(self):
        store = HumanApprovalStore()
        app = store.request("ACTUATE_LED", {"state": "on"})
        with pytest.raises(ValueError):
            store.consume(app.approval_id)

    def test_pending_expires(self):
        store = HumanApprovalStore(ttl_seconds=1)
        app = store.request("ACTUATE_LED", {"state": "on"})
        assert [p.approval_id for p in store.pending()] == [app.approval_id]
        import time as _t
        _t.sleep(1.1)
        assert store.pending() == []
        assert store.get(app.approval_id).state == "EXPIRED"
        # novo pedido substitui o expirado
        fresh = store.request("ACTUATE_LED", {"state": "on"})
        assert fresh.state == "PENDING"
        assert fresh.approval_id != app.approval_id

    def test_decide_expired_fails(self):
        store = HumanApprovalStore(ttl_seconds=1)
        app = store.request("ACTUATE_LED", {"state": "on"})
        import time as _t
        _t.sleep(1.1)
        with pytest.raises(ValueError):
            store.decide(app.approval_id, approved=True)

    def test_stats(self):
        store = HumanApprovalStore()
        a = store.request("ACTUATE_LED", {"state": "on"})
        b = store.request("ACTUATE_LED", {"state": "off"})
        store.decide(a.approval_id, approved=True)
        store.consume(a.approval_id)
        store.decide(b.approval_id, approved=False)
        stats = store.stats()
        assert stats["total"] == 2
        assert stats["consumed"] == 1
        assert stats["rejected"] == 1
        assert stats["pending"] == 0

    def test_persists_across_instances(self, tmp_path):
        db = str(tmp_path / "approvals.db")
        store1 = HumanApprovalStore(db)
        app = store1.request("ACTUATE_LED", {"state": "on"})
        store1.decide(app.approval_id, approved=True)
        store1.close()

        store2 = HumanApprovalStore(db)
        assert store2.get(app.approval_id).state == "APPROVED"

    def test_invalid_ttl(self):
        with pytest.raises(ValueError):
            HumanApprovalStore(ttl_seconds=0)


def _make_orchestrator(approval_store=None, gateway=None) -> BrainOrchestrator:
    return BrainOrchestrator(
        model_client=DeterministicStubModel(delay_ms=0),
        policy_gate=PolicyGate(),
        tool_gateway=gateway or ToolGateway(),
        cell_registry=CellRegistry(),
        config={},
        approval_store=approval_store,
    )


def _spy_led_gateway():
    """Gateway que registra chamadas de ACTUATE_LED em vez de tocar hardware."""
    calls = []

    async def fake_led(args, target_scope):
        calls.append(dict(args))
        from ncap_brain.cells.tools import ToolResult

        return ToolResult(
            success=True,
            output={"led": 1, "state": args.get("state"), "executed": True, "simulated": False},
        )

    gw = ToolGateway(custom_handlers={"ACTUATE_LED": fake_led})
    gw.led_calls = calls
    return gw


class TestOrchestratorApprovalIntegration:
    @pytest.mark.asyncio
    async def test_critical_action_waits_for_human(self):
        store = HumanApprovalStore()
        gw = _spy_led_gateway()
        orch = _make_orchestrator(approval_store=store, gateway=gw)

        result = await orch.execute_plan("ligar o led", session_id="s1")

        assert result["success"] is False
        assert result["status"] == "awaiting_approval"
        assert result["approval"]["state"] == "PENDING"
        assert "ACTUATE_LED" in result["approval"]["action"]
        assert gw.led_calls == []  # nada executou ainda

    @pytest.mark.asyncio
    async def test_approved_action_executes_once(self):
        store = HumanApprovalStore()
        gw = _spy_led_gateway()
        orch = _make_orchestrator(approval_store=store, gateway=gw)

        first = await orch.execute_plan("ligar o led", session_id="s1")
        approval_id = first["approval"]["approval_id"]
        store.decide(approval_id, approved=True, decided_by="euzebio")

        second = await orch.execute_plan("ligar o led", session_id="s1")
        assert second["success"] is True
        assert second["status"] == "executed"
        assert gw.led_calls == [{"state": "on"}]
        assert store.get(approval_id).state == "CONSUMED"

        # one-shot: proxima execucao pede aprovacao de novo
        third = await orch.execute_plan("ligar o led", session_id="s1")
        assert third["status"] == "awaiting_approval"
        assert third["approval"]["approval_id"] != approval_id
        assert len(gw.led_calls) == 1

    @pytest.mark.asyncio
    async def test_rejected_action_never_executes(self):
        store = HumanApprovalStore()
        gw = _spy_led_gateway()
        orch = _make_orchestrator(approval_store=store, gateway=gw)

        first = await orch.execute_plan("ligar o led", session_id="s1")
        store.decide(first["approval"]["approval_id"], approved=False)

        second = await orch.execute_plan("ligar o led", session_id="s1")
        assert second["status"] == "awaiting_approval"  # rejeicao nao autoriza
        assert gw.led_calls == []

    @pytest.mark.asyncio
    async def test_read_goals_bypass_approval(self):
        store = HumanApprovalStore()
        orch = _make_orchestrator(approval_store=store)

        result = await orch.execute_plan("status do sistema", session_id="s1")
        assert result["success"] is True
        assert result["status"] == "executed"
        assert store.pending() == []

    @pytest.mark.asyncio
    async def test_legacy_auto_approval_without_store(self):
        gw = _spy_led_gateway()
        orch = _make_orchestrator(approval_store=None, gateway=gw)

        result = await orch.execute_plan("ligar o led", session_id="s1")
        assert result["status"] == "executed"
        assert gw.led_calls == [{"state": "on"}]


class TestApprovalAPI:
    @pytest.fixture
    def client(self):
        gw = _spy_led_gateway()
        orch = _make_orchestrator(approval_store=HumanApprovalStore(), gateway=gw)
        app = create_app(orchestrator=orch)
        with TestClient(app) as c:
            yield c

    def test_full_approval_flow(self, client):
        # 1) acao critica para
        resp = client.post("/v1/brain/chat", json={"goal": "ligar o led"})
        data = resp.json()
        assert data["success"] is False
        assert data["status"] == "awaiting_approval"
        approval_id = data["approval"]["approval_id"]

        # 2) pendencia visivel
        listing = client.get("/v1/brain/approvals").json()
        assert approval_id in [a["approval_id"] for a in listing["pending"]]

        # 3) humano aprova
        resp = client.post(
            "/v1/brain/approve",
            json={"approval_id": approval_id, "decision": "approve", "decided_by": "euzebio"},
        )
        assert resp.status_code == 200
        assert resp.json()["state"] == "APPROVED"

        # 4) repetir a meta executa de verdade
        resp = client.post("/v1/brain/chat", json={"goal": "ligar o led"})
        data = resp.json()
        assert data["success"] is True
        assert data["status"] == "executed"

        # 5) aprovacao consumida (one-shot)
        stats = client.get("/v1/brain/approvals").json()["stats"]
        assert stats["consumed"] == 1
        assert stats["pending"] == 0

    def test_approve_unknown_id_is_409(self, client):
        resp = client.post(
            "/v1/brain/approve",
            json={"approval_id": "nao-existe", "decision": "approve"},
        )
        assert resp.status_code == 409

    def test_approve_invalid_decision_is_422(self, client):
        resp = client.post(
            "/v1/brain/approve",
            json={"approval_id": "x", "decision": "talvez"},
        )
        assert resp.status_code == 422

    def test_double_approve_is_409(self, client):
        data = client.post("/v1/brain/chat", json={"goal": "ligar o led"}).json()
        approval_id = data["approval"]["approval_id"]
        client.post("/v1/brain/approve", json={"approval_id": approval_id, "decision": "approve"})
        resp = client.post(
            "/v1/brain/approve", json={"approval_id": approval_id, "decision": "approve"}
        )
        assert resp.status_code == 409

    def test_read_goal_still_works(self, client):
        resp = client.post("/v1/brain/chat", json={"goal": "status do sistema"})
        assert resp.status_code == 200
        assert resp.json()["status"] == "executed"
