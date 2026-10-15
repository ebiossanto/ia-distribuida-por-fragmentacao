"""Tests for PolicyGate <-> NCAP GovernanceEngine integration."""

import pytest

from ncap_brain.domain.models import Capability, Plan, RiskLevel, Task
from ncap_brain.security.policy import PolicyGate
from ncap_p0.organization.governance import (
    GovernanceEngine,
    GovernancePolicy,
    MemberRecord,
    MembershipLedger,
)


def _make_engine(quorum: int = 2, members=("brain-001", "cell-001")) -> GovernanceEngine:
    records = {
        mid: MemberRecord(
            member_id=mid,
            region_id="lab",
            public_key=b"\x00" * 32,
            key_id=f"{mid}-key",
        )
        for mid in members
    }
    policy = GovernancePolicy(
        policy_id="gov-test",
        version=1,
        previous_digest="",
        members=records,
        quorum_by_event={"BRAIN_ACTUATE": quorum, "DEFAULT": 1},
        effective_at="2026-10-15T00:00:00Z",
    )
    return GovernanceEngine(MembershipLedger(policy))


def _read_plan() -> Plan:
    return Plan(
        goal="verificar temperatura",
        risk=RiskLevel.LOW,
        tasks=[{
            "task_id": "temp-1",
            "capability": "READ_TEMPERATURE",
            "target_scope": "laboratory",
            "arguments": {},
            "timeout_ms": 3000,
            "requires_approval": False,
        }],
        success_condition="leitura obtida",
        fallback="informar falha",
    )


def _actuate_plan(requires_approval: bool = True) -> Plan:
    return Plan(
        goal="ligar o rele da bomba",
        risk=RiskLevel.MEDIUM,
        tasks=[{
            "task_id": "act-1",
            "capability": "ACTUATE_RELAY",
            "target_scope": "laboratory",
            "arguments": {"state": "on"},
            "timeout_ms": 1000,
            "requires_approval": requires_approval,
        }],
        success_condition="rele ligado",
        fallback="reportar falha",
    )


class TestGovernanceReadPlans:
    def test_read_plan_does_not_touch_governance(self):
        engine = _make_engine(quorum=5)
        gate = PolicyGate(governance_engine=engine)
        decision = gate.evaluate_plan(_read_plan())
        assert decision.allowed is True
        assert engine.actions == {}  # nenhuma GovernedAction criada

    def test_no_engine_means_no_governance_check(self):
        gate = PolicyGate()
        decision = gate.evaluate_plan(_actuate_plan())
        assert decision.allowed is True  # sem engine, só as demais checagens


class TestGovernanceActuation:
    def test_actuation_denied_without_quorum(self):
        engine = _make_engine(quorum=2)
        gate = PolicyGate(governance_engine=engine, brain_member_id="brain-001")
        decision = gate.evaluate_plan(_actuate_plan())
        assert decision.allowed is False
        assert "quorum" in decision.reason
        assert decision.required_approvals
        assert decision.required_approvals[0].startswith("governance:")
        # a ação ficou registrada no engine, aguardando confirmação
        assert len(engine.actions) == 1
        action = next(iter(engine.actions.values()))
        assert action.event_type == "BRAIN_ACTUATE"
        assert action.state == "PENDING"

    def test_actuation_allowed_when_quorum_is_single(self):
        # quorum 1: a própria proposição do cérebro já confirma
        engine = _make_engine(quorum=1)
        gate = PolicyGate(governance_engine=engine, brain_member_id="brain-001")
        decision = gate.evaluate_plan(_actuate_plan())
        assert decision.allowed is True
        assert "confirmada pela governança" in decision.reason

    def test_actuation_confirmed_after_external_votes(self):
        from datetime import datetime, timezone

        engine = _make_engine(quorum=2)
        gate = PolicyGate(governance_engine=engine, brain_member_id="brain-001")

        # 1ª avaliação: negada, ação pendente
        assert gate.evaluate_plan(_actuate_plan()).allowed is False
        action_id = next(iter(engine.actions))

        # membro externo confirma -> quorum alcançado
        engine.confirm(action_id, "cell-001", datetime.now(timezone.utc))
        assert engine.actions[action_id].state == "CONFIRMED"

        # 2ª avaliação: nova ação, agora confirmada pelo quorum (2 = brain + cell)
        decision = gate.evaluate_plan(_actuate_plan())
        assert decision.allowed is True
        assert "confirmada pela governança" in decision.reason

    def test_brain_not_member_is_denied(self):
        engine = _make_engine(quorum=1, members=("cell-001",))
        gate = PolicyGate(governance_engine=engine, brain_member_id="brain-001")
        decision = gate.evaluate_plan(_actuate_plan())
        assert decision.allowed is False
        assert "não autorizado" in decision.reason

    def test_non_strict_marks_pending_approval(self):
        engine = _make_engine(quorum=2)
        gate = PolicyGate(
            governance_engine=engine, brain_member_id="brain-001", strict=False
        )
        decision = gate.evaluate_plan(_actuate_plan())
        assert decision.allowed is True
        # lista acumulada: aprovação da capability + pendência de governança
        assert any(a.startswith("governance:") for a in decision.required_approvals)

    def test_requires_approval_flag_still_enforced(self):
        # regressão: requires_approval=false em ACTUATE continua rejeitado
        # mesmo antes da governança (checagem anterior).
        engine = _make_engine(quorum=1)
        gate = PolicyGate(governance_engine=engine)
        decision = gate.evaluate_plan(_actuate_plan(requires_approval=False))
        assert decision.allowed is False
        assert "requires_approval" in decision.reason


class TestLegacyEngineCompat:
    def test_duck_typed_engine_is_action_allowed(self):
        class LegacyEngine:
            def __init__(self):
                self.calls = []

            def is_action_allowed(self, action, context):
                self.calls.append((action, context["task_id"]))
                return action != Capability.ACTUATE_RELAY

        engine = LegacyEngine()
        gate = PolicyGate(governance_engine=engine)

        # leitura permitida
        assert gate.evaluate_plan(_read_plan()).allowed is True

        # atuação negada pelo engine legado
        decision = gate.evaluate_plan(_actuate_plan())
        assert decision.allowed is False
        assert "não permitida" in decision.reason
        assert engine.calls == [(Capability.ACTUATE_RELAY, "act-1")]
