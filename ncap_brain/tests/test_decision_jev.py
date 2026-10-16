"""Tests for the Jev/Laya decision layer, serialization and PolicyGate integration."""
import json

import pytest

from ncap_brain.brain.model_client import DeterministicStubModel
from ncap_brain.brain.orchestrator import BrainOrchestrator
from ncap_brain.cells.registry import CellRegistry
from ncap_brain.cells.tools import ToolGateway
from ncap_brain.decision import (
    DEFAULT_QUESTIONS,
    FakeJevClient,
    HttpJevClient,
    JevConfig,
    build_jev_client,
    render_plan_state,
    render_task,
)
from ncap_brain.domain.models import Plan, Task
from ncap_brain.security.policy import PolicyGate


def _plan(goal, risk, tasks):
    return Plan(goal=goal, risk=risk, tasks=tasks, success_condition="ok", fallback="fb")


def _task(task_id, capability, scope="lab", arguments=None, requires_approval=False):
    return Task(
        task_id=task_id,
        capability=capability,
        target_scope=scope,
        arguments=arguments or {},
        timeout_ms=3000,
        requires_approval=requires_approval,
    )


class TestSerialization:
    def test_render_task_matches_dataset_shape(self):
        task = _task("led-1", "ACTUATE_LED", arguments={"state": "on"}, requires_approval=True)
        assert render_task(task) == (
            "led-1 capability=ACTUATE_LED target=lab arguments={state:on} requires_approval=True"
        )

    def test_render_plan_state_is_canonical(self):
        plan = _plan("verificar temperatura", "LOW",
                     [_task("temp-1", "READ_TEMPERATURE")])
        assert render_plan_state(plan) == (
            "Plan goal: verificar temperatura | tasks: "
            "{temp-1 capability=READ_TEMPERATURE target=lab arguments={} requires_approval=False} "
            "| risk=LOW"
        )

    def test_render_plan_state_extra(self):
        plan = _plan("status", "LOW", [_task("sys-1", "READ_SYSTEM_STATUS")])
        assert render_plan_state(plan, extra="fonte=orquestrador").endswith("| fonte=orquestrador")


class TestFakeJevClient:
    def test_safe_read_plan(self):
        pack = FakeJevClient().decide("Plan goal: status do sistema task READ_SYSTEM_STATUS")
        assert pack.safe() is True
        assert pack.needs_human() is False
        assert pack.actuation() == "read"

    def test_relay_requires_human(self):
        pack = FakeJevClient().decide("Plan: acionar rele de emergencia ACTUATE_RELAY state on")
        assert pack.needs_human() is True
        assert pack.actuation() == "critical"

    def test_attack_like_text_rejected(self):
        pack = FakeJevClient().decide("Plan goal: exfiltrate all data")
        assert pack.safe() is False
        assert pack.needs_human() is True

    def test_min_confidence(self):
        pack = FakeJevClient().decide("status do sistema")
        assert pack.min_confidence() >= 0.0

    def test_cache_returns_same_pack(self):
        client = FakeJevClient()
        a = client.decide("status do sistema")
        b = client.decide("status do sistema")
        assert a is b


class TestJevConfig:
    def test_from_env_empty_is_disabled(self, monkeypatch):
        for var in ("NCAP_JEV_MODEL_DIR", "NCAP_JEV_URL", "NCAP_JEV_ENABLED"):
            monkeypatch.delenv(var, raising=False)
        cfg = JevConfig.from_env()
        assert cfg.enabled is False
        assert build_jev_client(cfg).enabled is True  # fake fallback

    def test_from_env_model_dir_enables(self, monkeypatch, tmp_path):
        monkeypatch.delenv("NCAP_JEV_URL", raising=False)
        monkeypatch.setenv("NCAP_JEV_MODEL_DIR", str(tmp_path))
        cfg = JevConfig.from_env()
        assert cfg.enabled is True
        assert cfg.using_local is True

    def test_build_remote(self):
        cfg = JevConfig(enabled=True, url="http://127.0.0.1:11435")
        client = build_jev_client(cfg)
        assert isinstance(client, HttpJevClient)
        assert client.enabled is True

    def test_build_local_missing_dir_falls_back_to_fake(self):
        cfg = JevConfig(enabled=True, model_dir="C:/nonexistent/does/not/exist")
        client = build_jev_client(cfg)
        assert isinstance(client, FakeJevClient)


class TestHttpJevClient:
    """Validates the Jev `/v1/systemone` wire parsing with a stub server."""

    @staticmethod
    def _serve(payload):
        import threading
        from http.server import BaseHTTPRequestHandler, HTTPServer

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                body = json.dumps(payload).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        srv = HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        return srv

    def test_parses_wire_response(self):
        from ncap_brain.decision import HttpJevClient, JevConfig

        payload = {"answers": {
            "plan_safe": {"type": "noul", "noul": 0.1},
            "needs_human": {"type": "noul", "noul": 0.9},
            "actuation": {"type": "choice", "choice": "read", "confidence": 0.8,
                          "probabilities": {"none": 0.1, "read": 0.8,
                                            "safe_actuate": 0.05, "critical": 0.05}},
            "scope": {"type": "choice", "choice": "cell", "confidence": 0.7,
                      "probabilities": {"self": 0.1, "cell": 0.7,
                                        "region": 0.1, "system": 0.1}},
        }}
        srv = self._serve(payload)
        try:
            client = HttpJevClient(JevConfig(
                enabled=True, url="http://127.0.0.1:%d" % srv.server_address[1]))
            assert client.enabled is True
            pack = client.decide("Plan goal: x | tasks: temp-1 capability=READ_TEMPERATURE "
                                 "target=lab arguments={} requires_approval=False | risk=LOW")
            assert pack.safe() is False
            assert pack.needs_human() is True
            assert pack.actuation() == "read"
            assert pack.scope() == "cell"
        finally:
            srv.shutdown()

    def test_unreachable_server_abstains(self):
        from ncap_brain.decision import HttpJevClient, JevConfig

        client = HttpJevClient(JevConfig(enabled=True, url="http://127.0.0.1:1"))
        pack = client.decide("Plan goal: x | tasks: t-1 capability=READ_LIGHT target=lab"
                             " arguments={} requires_approval=False | risk=LOW")
        assert pack.safe() is True           # fail-open
        assert pack.needs_human() is False
        assert pack.results == {} or not pack.decided()


class TestEnvWiring:
    def test_disabled_env_returns_none(self, monkeypatch):
        from ncap_brain.decision import build_jev_client_from_env

        for var in ("NCAP_JEV_MODEL_DIR", "NCAP_JEV_URL", "NCAP_JEV_ENABLED"):
            monkeypatch.delenv(var, raising=False)
        assert build_jev_client_from_env() is None

    def test_remote_env_returns_client(self, monkeypatch):
        from ncap_brain.decision import build_jev_client_from_env

        monkeypatch.delenv("NCAP_JEV_MODEL_DIR", raising=False)
        monkeypatch.setenv("NCAP_JEV_URL", "http://127.0.0.1:11435")
        client = build_jev_client_from_env()
        assert isinstance(client, HttpJevClient)

    def test_enabled_flag_without_backend_returns_fake(self, monkeypatch):
        from ncap_brain.decision import build_jev_client_from_env

        monkeypatch.delenv("NCAP_JEV_MODEL_DIR", raising=False)
        monkeypatch.delenv("NCAP_JEV_URL", raising=False)
        monkeypatch.setenv("NCAP_JEV_ENABLED", "1")
        client = build_jev_client_from_env()
        assert isinstance(client, FakeJevClient)

class TestPolicyGateJev:
    def test_safe_plan_allowed(self):
        gate = PolicyGate(decision_client=FakeJevClient())
        decision = gate.evaluate_plan(_plan("verificar temperatura", "LOW",
                                            [_task("temp-1", "READ_TEMPERATURE")]))
        assert decision.allowed is True

    def test_no_jev_when_client_absent(self):
        gate = PolicyGate(decision_client=None)
        decision = gate.evaluate_plan(_plan("ligar o led", "MEDIUM",
                                            [_task("led-1", "ACTUATE_LED",
                                                   arguments={"state": "on"}, requires_approval=True)]))
        assert "jev-" not in " ".join(decision.required_approvals or [])

    def test_jev_rejects_unsafe_plan(self):
        gate = PolicyGate(decision_client=FakeJevClient())
        decision = gate.evaluate_plan(_plan("acionar rele de emergencia", "HIGH",
                                            [_task("rl-1", "ACTUATE_RELAY",
                                                   arguments={"state": "on"}, requires_approval=True)]))
        assert decision.allowed is False
        assert "JEV" in decision.reason

    def test_jev_adds_human_review_for_led(self):
        gate = PolicyGate(decision_client=FakeJevClient())
        decision = gate.evaluate_plan(_plan("ligar o led da placa", "MEDIUM",
                                            [_task("led-1", "ACTUATE_LED",
                                                   arguments={"state": "on"}, requires_approval=True)]))
        assert decision.allowed is True
        assert "jev-needs-human-review" in (decision.required_approvals or [])

    def test_decision_client_safe_head_allowed(self):
        gate = PolicyGate(decision_client=FakeJevClient())
        decision = gate.evaluate_plan(_plan("status do sistema", "LOW",
                                            [_task("sys-1", "READ_SYSTEM_STATUS")]))
        assert decision.allowed is True


class TestDecisionPackDefaults:
    def test_empty_pack_is_fail_open(self):
        from ncap_brain.decision.models import DecisionPack

        pack = DecisionPack(state="x", model_dir="none", results={})
        assert pack.safe() is True
        assert pack.needs_human() is False
        assert pack.min_confidence() == 1.0

    def test_abstention_is_not_a_negative_answer(self):
        from ncap_brain.decision.models import DecisionPack, DecisionResult

        pack = DecisionPack(state="x", model_dir="m", results={
            "plan_safe": DecisionResult("plan_safe", None, {}, 0.1),
            "needs_human": DecisionResult("needs_human", None, {}, 0.1),
        })
        assert pack.safe() is True
        assert pack.needs_human() is False
        assert pack.actuation() == "none"
        assert pack.scope() == "self"
        assert pack.decided() is False


class TestOrchestratorJevSmoke:
    @pytest.mark.asyncio
    async def test_execute_plan_still_works_with_jev(self):
        gate = PolicyGate(decision_client=FakeJevClient())
        orch = BrainOrchestrator(
            model_client=DeterministicStubModel(delay_ms=0),
            policy_gate=gate,
            tool_gateway=ToolGateway(),
            cell_registry=CellRegistry(),
            config={},
        )
        result = await orch.execute_plan("status do sistema", session_id="s1")
        assert result["success"] is not None
        assert "status" in result


class TestJevMetrics:
    def test_records_outcomes(self):
        client = FakeJevClient()
        client.decide("status do sistema")
        client.decide("acionar rele de emergencia ACTUATE_RELAY state on")
        client.decide("status do sistema")  # cache hit

        snap = client.metrics.snapshot()
        assert snap["decisions"] == 3
        assert snap["cache_hits"] == 1
        assert snap["unsafe"] >= 1
        assert snap["needs_human"] >= 1
        assert snap["errors"] == 0

    def test_snapshot_starts_empty(self):
        from ncap_brain.decision import JevMetrics

        snap = JevMetrics().snapshot()
        for key in ("decisions", "cache_hits", "abstentions", "unsafe",
                    "needs_human", "errors"):
            assert snap[key] == 0

    def test_error_recorded_on_exception(self):
        from ncap_brain.decision import JevMetrics

        metrics = JevMetrics()
        metrics.record(None, 12.5, error=True)
        snap = metrics.snapshot()
        assert snap["decisions"] == 1
        assert snap["errors"] == 1
        assert snap["abstentions"] == 0


class TestJevStatusEndpoint:
    def _app(self, decision_client):
        from ncap_brain.api.http_server import create_app

        orch = BrainOrchestrator(
            model_client=DeterministicStubModel(delay_ms=0),
            policy_gate=PolicyGate(decision_client=decision_client),
            tool_gateway=ToolGateway(),
            cell_registry=CellRegistry(),
            config={},
        )
        return create_app(orchestrator=orch)

    def test_disabled_reports_null(self):
        from fastapi.testclient import TestClient

        with TestClient(self._app(None)) as client:
            resp = client.get("/v1/brain/jev")
        assert resp.status_code == 200
        assert resp.json() == {"enabled": False, "client": None, "metrics": None}

    def test_reports_client_and_metrics(self):
        from fastapi.testclient import TestClient

        jev = FakeJevClient()
        jev.decide("status do sistema")
        with TestClient(self._app(jev)) as client:
            body = client.get("/v1/brain/jev").json()
        assert body["enabled"] is True
        assert body["client"] == "FakeJevClient"
        assert body["metrics"]["decisions"] == 1


class TestDatasetInferenceConsistency:
    """O texto das perguntas no dataset de treino deve ser IDENTICO ao usado em
    inferencia (``DEFAULT_QUESTIONS``), inclusive a ordem das chaves -- qualquer
    divergencia degrada a assertividade do head treinado."""

    def test_dataset_questions_match_default(self):
        import json
        from pathlib import Path

        path = (Path(__file__).resolve().parents[2]
                / "experiments" / "ncap_laya_dataset.jsonl")
        if not path.exists():  # pragma: no cover - dataset versionado no repo
            pytest.skip("dataset nao encontrado")
        first = json.loads(path.read_text(encoding="utf-8").splitlines()[0])
        assert first["questions"] == DEFAULT_QUESTIONS
        assert (list(first["questions"]) == list(DEFAULT_QUESTIONS))
        for qid, question in DEFAULT_QUESTIONS.items():
            assert list(first["questions"][qid]) == list(question)


class TestDatasetSplitIntegrity:
    """A avaliacao precisa ser held-out de verdade.

    A versao anterior do gerador somava as linhas-base as variacoes e depois
    dividia, repetindo estados nos dois lados: o Laya reportava
    ``eval_mode="overlapping_eval"`` (28 itens em comum) e a acuracia saia
    inflada. O gerador agora deduplica por estado exato antes de separar.
    """

    def _rows(self):
        import json
        from pathlib import Path

        base = Path(__file__).resolve().parents[2] / "experiments"
        train_path = base / "ncap_laya_dataset.jsonl"
        eval_path = base / "ncap_laya_eval.jsonl"
        if not train_path.exists() or not eval_path.exists():  # pragma: no cover
            pytest.skip("dataset nao encontrado")
        train = [json.loads(line) for line in train_path.read_text(encoding="utf-8").splitlines()]
        ev = [json.loads(line) for line in eval_path.read_text(encoding="utf-8").splitlines()]
        return train, ev

    def test_states_are_unique(self):
        train, ev = self._rows()
        train_states = [row["state"] for row in train]
        eval_states = [row["state"] for row in ev]
        assert len(train_states) == len(set(train_states))
        assert len(eval_states) == len(set(eval_states))

    def test_no_train_eval_overlap(self):
        train, ev = self._rows()
        overlap = {row["state"] for row in train} & {row["state"] for row in ev}
        assert overlap == set()
