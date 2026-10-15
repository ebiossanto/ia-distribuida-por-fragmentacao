"""Tests for episodic (SQLite) memory and its integration with the orchestrator."""

import pytest

from ncap_brain.brain.model_client import DeterministicStubModel
from ncap_brain.brain.orchestrator import BrainOrchestrator
from ncap_brain.cells.registry import CellRegistry
from ncap_brain.cells.tools import ToolGateway
from ncap_brain.memory import DEFAULT_SESSION, Episode, EpisodicMemory
from ncap_brain.security.policy import PolicyGate


class TestEpisodicMemory:
    def test_record_and_get(self):
        mem = EpisodicMemory()
        ep = mem.record(
            session_id="s1",
            goal="verificar temperatura",
            success=True,
            summary="ok",
            task_count=1,
            evidence=[{"digest": "abc123", "output": {"temperature": 25.0}}],
        )
        assert isinstance(ep, Episode)
        fetched = mem.get(ep.episode_id)
        assert fetched == ep
        assert fetched.success is True
        assert fetched.evidence_digests == ("abc123",)
        assert fetched.task_count == 1

    def test_record_captures_only_digests(self):
        mem = EpisodicMemory()
        ep = mem.record(
            "s1", "g", True, "ok",
            evidence=[
                {"digest": "d1", "output": {"secret": "valor grande"}},
                {"no_digest": True},       # ignorado
                "nao-dict",                # ignorado
            ],
        )
        assert ep.evidence_digests == ("d1",)
        assert ep.evidence_count == 3  # tamanho da lista original (2 dicts + 1 str)
        assert "secret" not in str(ep)

    def test_recall_isolates_sessions_and_keeps_order(self):
        mem = EpisodicMemory()
        mem.record("s1", "a", True)
        mem.record("s2", "b", True)
        mem.record("s1", "c", False)
        goals = [e.goal for e in mem.recall("s1", last_n=10)]
        assert goals == ["a", "c"]  # ordem cronologica, mais antigo primeiro
        assert [e.goal for e in mem.recall("s2")] == ["b"]

    def test_recall_last_n(self):
        mem = EpisodicMemory()
        for i in range(7):
            mem.record("s1", f"g{i}", True)
        goals = [e.goal for e in mem.recall("s1", last_n=3)]
        assert goals == ["g4", "g5", "g6"]

    def test_recall_invalid_last_n(self):
        with pytest.raises(ValueError):
            EpisodicMemory().recall("s1", last_n=0)

    def test_default_session(self):
        mem = EpisodicMemory()
        mem.record("", "g", True)
        assert [e.goal for e in mem.recall()] == ["g"]
        assert mem.recall(DEFAULT_SESSION)[0].session_id == DEFAULT_SESSION

    def test_search_goals_case_insensitive(self):
        mem = EpisodicMemory()
        mem.record("s1", "Verificar Temperatura da Sala", True)
        mem.record("s1", "status do sistema", True)
        mem.record("s1", "ligar rele", False)
        hits = mem.search_goals("temperatura")
        assert [e.goal for e in hits] == ["Verificar Temperatura da Sala"]
        assert mem.search_goals("inexistente") == []

    def test_stats(self):
        mem = EpisodicMemory()
        mem.record("s1", "a", True)
        mem.record("s1", "b", False)
        mem.record("s2", "c", True)
        stats = mem.stats()
        assert stats["total"] == 3
        assert stats["successes"] == 2
        assert stats["failures"] == 1
        assert stats["sessions"] == 2

    def test_persists_across_instances(self, tmp_path):
        db = str(tmp_path / "episodes.db")
        mem1 = EpisodicMemory(db)
        mem1.record("s1", "persistente", True, "gravado")
        mem1.close()

        mem2 = EpisodicMemory(db)
        recalled = mem2.recall("s1")
        assert [e.goal for e in recalled] == ["persistente"]
        assert recalled[0].summary == "gravado"
        mem2.close()

    def test_summary_is_truncated(self):
        mem = EpisodicMemory()
        ep = mem.record("s1", "g", True, "x" * 1000)
        assert len(ep.summary) == 500


def _make_orchestrator(episodic=None) -> BrainOrchestrator:
    return BrainOrchestrator(
        model_client=DeterministicStubModel(delay_ms=0),
        policy_gate=PolicyGate(),
        tool_gateway=ToolGateway(),
        cell_registry=CellRegistry(),
        config={},
        episodic_memory=episodic,
    )


class TestOrchestratorEpisodicIntegration:
    @pytest.mark.asyncio
    async def test_execute_plan_records_episode(self):
        mem = EpisodicMemory()
        orch = _make_orchestrator(episodic=mem)

        result = await orch.execute_plan("verificar temperatura", session_id="s1")
        await orch.execute_plan("status do sistema", session_id="s1")

        episodes = mem.recall("s1")
        assert [e.goal for e in episodes] == ["verificar temperatura", "status do sistema"]
        assert episodes[0].success == bool(result["success"])
        assert episodes[0].evidence_count == len(result["evidence"])
        # digests gravados batem com os da evidencia do plano
        for digest in episodes[0].evidence_digests:
            assert digest in [ev.get("digest") for ev in result["evidence"]]

    @pytest.mark.asyncio
    async def test_no_episodic_memory_by_default(self):
        orch = _make_orchestrator()
        assert orch.episodic_memory is None
        result = await orch.execute_plan("verificar temperatura", session_id="s1")
        assert result["success"] in (True, False)  # execucao nao depende disso

    @pytest.mark.asyncio
    async def test_broken_episodic_never_breaks_execution(self):
        class Broken:
            def record(self, **kwargs):
                raise RuntimeError("banco cheio")

        orch = _make_orchestrator(episodic=Broken())
        result = await orch.execute_plan("verificar temperatura", session_id="s1")
        assert "success" in result
        assert "evidence" in result
