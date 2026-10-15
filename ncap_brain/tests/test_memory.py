"""Tests for operational memory and its integration with the orchestrator/API."""

import pytest

from ncap_brain.brain.model_client import DeterministicStubModel
from ncap_brain.brain.orchestrator import BrainOrchestrator
from ncap_brain.cells.registry import CellRegistry
from ncap_brain.cells.tools import ToolGateway
from ncap_brain.memory import DEFAULT_SESSION, MemoryEntry, OperationalMemory
from ncap_brain.security.policy import PolicyGate


class TestOperationalMemory:
    def test_record_and_recent(self):
        mem = OperationalMemory()
        mem.record("s1", "goal-a", True, "ok", 1)
        mem.record("s1", "goal-b", False, "falhou", 0)
        entries = mem.recent("s1")
        assert [e.goal for e in entries] == ["goal-a", "goal-b"]
        assert all(isinstance(e, MemoryEntry) for e in entries)

    def test_bounded_capacity(self):
        mem = OperationalMemory(max_entries_per_session=3)
        for i in range(10):
            mem.record("s1", f"goal-{i}", True, "ok", 1)
        entries = mem.recent("s1", last_n=10)
        assert [e.goal for e in entries] == ["goal-7", "goal-8", "goal-9"]

    def test_sessions_are_isolated(self):
        mem = OperationalMemory()
        mem.record("s1", "goal-a", True, "ok", 1)
        assert mem.recent("s2") == []
        # recent() usa get e nao cria sessao fantasma
        assert mem.session_count() == 1
        mem.record("s2", "goal-b", True, "ok", 1)
        assert [e.goal for e in mem.recent("s1")] == ["goal-a"]
        assert [e.goal for e in mem.recent("s2")] == ["goal-b"]

    def test_context_for_empty_session(self):
        assert OperationalMemory().context_for("nada") == ""

    def test_context_for_formats_entries(self):
        mem = OperationalMemory()
        mem.record("s1", "verificar temperatura", True, "ok", 2)
        mem.record("s1", "ligar rele", False, "negado", 0)
        ctx = mem.context_for("s1")
        assert "Interações recentes nesta sessão:" in ctx
        assert '"verificar temperatura" -> ok (2 evidências)' in ctx
        assert '"ligar rele" -> falhou (0 evidências)' in ctx

    def test_clear(self):
        mem = OperationalMemory()
        mem.record("s1", "a", True, "ok", 1)
        mem.record("s2", "b", True, "ok", 1)
        mem.clear("s1")
        assert mem.recent("s1") == []
        assert mem.recent("s2") != []
        mem.clear()
        assert mem.session_count() == 0

    def test_invalid_capacity(self):
        with pytest.raises(ValueError):
            OperationalMemory(max_entries_per_session=0)

    def test_summary_is_truncated(self):
        mem = OperationalMemory()
        entry = mem.record("s1", "g", True, "x" * 500, 1)
        assert len(entry.summary) == 200


class _SpyModel(DeterministicStubModel):
    """Stub that records the context received by the planner."""

    def __init__(self):
        super().__init__(delay_ms=0)
        self.seen_contexts = []

    async def generate_plan(self, goal: str, context: str = ""):
        self.seen_contexts.append(context)
        return await super().generate_plan(goal, context)


def _make_orchestrator(model=None, memory=None) -> BrainOrchestrator:
    return BrainOrchestrator(
        model_client=model or DeterministicStubModel(delay_ms=0),
        policy_gate=PolicyGate(),
        tool_gateway=ToolGateway(),
        cell_registry=CellRegistry(),
        config={},
        operational_memory=memory,
    )


class TestOrchestratorMemoryIntegration:
    @pytest.mark.asyncio
    async def test_second_turn_receives_first_goal_as_context(self):
        model = _SpyModel()
        orch = _make_orchestrator(model=model)

        await orch.execute_plan("verificar temperatura", session_id="s1")
        await orch.execute_plan("status do sistema", session_id="s1")

        first_ctx, second_ctx = model.seen_contexts
        assert first_ctx == ""  # sem histórico na primeira vez
        assert "verificar temperatura" in second_ctx
        assert "Interações recentes nesta sessão:" in second_ctx

    @pytest.mark.asyncio
    async def test_sessions_do_not_leak(self):
        model = _SpyModel()
        orch = _make_orchestrator(model=model)

        await orch.execute_plan("verificar temperatura", session_id="s1")
        await orch.execute_plan("status do sistema", session_id="s2")

        assert model.seen_contexts[1] == ""  # s2 não vê o histórico de s1

    @pytest.mark.asyncio
    async def test_explicit_context_is_preserved(self):
        model = _SpyModel()
        orch = _make_orchestrator(model=model)

        await orch.execute_plan("verificar temperatura", context="sala 2", session_id="s1")
        await orch.execute_plan("status do sistema", context="urgente", session_id="s1")

        second_ctx = model.seen_contexts[1]
        assert "urgente" in second_ctx          # contexto explícito preservado
        assert "verificar temperatura" in second_ctx  # memória anexada

    @pytest.mark.asyncio
    async def test_failures_are_recorded_too(self):
        mem = OperationalMemory()
        orch = _make_orchestrator(memory=mem)

        # goal sem keyword conhecida -> stub gera plano vazio -> falha
        result = await orch.execute_plan("algo sem keyword", session_id="s1")
        entries = mem.recent("s1")
        assert len(entries) == 1
        assert entries[0].success == bool(result["success"])


class TestApiSessionMemory:
    def test_chat_accepts_session_id(self):
        from fastapi.testclient import TestClient
        from ncap_brain.api.http_server import create_app

        app = create_app(orchestrator=_make_orchestrator())
        with TestClient(app) as c:
            r1 = c.post(
                "/v1/brain/chat",
                json={"goal": "verificar temperatura", "session_id": "sess-42"},
            )
            r2 = c.post(
                "/v1/brain/chat",
                json={"goal": "status do sistema", "session_id": "sess-42"},
            )
            assert r1.status_code == 200
            assert r2.status_code == 200

    def test_chat_rejects_oversized_session_id(self):
        from fastapi.testclient import TestClient
        from ncap_brain.api.http_server import create_app

        app = create_app(orchestrator=_make_orchestrator())
        with TestClient(app) as c:
            r = c.post(
                "/v1/brain/chat",
                json={"goal": "ver temperatura", "session_id": "x" * 65},
            )
            assert r.status_code == 422
