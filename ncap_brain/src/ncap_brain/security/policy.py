"""Policy Gate for ncap_brain - integrates with NCAP GovernanceEngine."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Set
from dataclasses import dataclass
from datetime import datetime

from ncap_brain.domain.errors import (
    ApprovalRequiredError,
    CapabilityNotFoundError,
    SecurityError,
    UnauthorizedActionError,
)
from ncap_brain.domain.models import Plan, Task, Capability, RiskLevel


@dataclass
class PolicyDecision:
    allowed: bool
    reason: str
    required_approvals: List[str] = None
    modified_plan: Optional[dict] = None

    def __post_init__(self):
        if self.required_approvals is None:
            self.required_approvals = []


class PolicyGate:
    """Policy Gate - validates plans against NCAP governance policies."""

    # Capabilities that always require approval
    CRITICAL_CAPABILITIES = {
        "ACTUATE_RELAY",
        "ACTUATE_LED",
    }

    # Maximum tasks per risk level
    MAX_TASKS_BY_RISK = {
        RiskLevel.LOW: 7,
        RiskLevel.MEDIUM: 5,
        RiskLevel.HIGH: 3,
        RiskLevel.CRITICAL: 1,
    }

    # Capabilities that are considered read-only (safe)
    READ_ONLY_CAPABILITIES = {
        "READ_TEMPERATURE",
        "READ_HUMIDITY",
        "READ_LIGHT",
        "READ_PRESSURE",
        "READ_PROXIMITY",
        "READ_MOTION",
        "READ_SYSTEM_STATUS",
    }

    def __init__(
        self,
        governance_engine=None,
        membership_policy=None,
        strict: bool = True,
    ):
        self.governance_engine = governance_engine
        self.membership_policy = membership_policy
        self.strict = strict
        self.approval_callback = None  # Callback for human approval
        self._approval_cache: Dict[str, bool] = {}

    def set_approval_callback(self, callback):
        """Set callback for human approval requests."""
        self.approval_callback = callback

    def evaluate_plan(self, plan) -> "PolicyDecision":
        """Evaluate a plan against all policies."""
        # Normalize: accept either a Plan object or its dict form.
        if isinstance(plan, dict):
            plan = Plan.model_validate(plan)

        # Check 1: Basic structure
        decision = self._check_basic_structure(plan)
        if not decision.allowed:
            return decision

        # Check 2: Capability existence
        decision = self._check_capabilities(plan)
        if not decision.allowed:
            return decision

        # Check 3: Risk level vs task count
        decision = self._check_risk_limits(plan)
        if not decision.allowed:
            return decision

        # Check 4: Approval requirements
        decision = self._check_approvals(plan)
        if not decision.allowed:
            return decision

        # Check 5: Governance engine integration (if available)
        if self.governance_engine:
            decision = self._check_governance(plan)
            if not decision.allowed:
                return decision

        # Check 6: Membership policy (if available)
        if self.membership_policy:
            decision = self._check_membership(plan)
            if not decision.allowed:
                return decision

        return PolicyDecision(allowed=True, reason="Plan approved by all policy checks")

    def _check_basic_structure(self, plan) -> "PolicyDecision":
        """Check basic plan structure."""
        if not plan.tasks:
            return PolicyDecision(False, "Plano deve ter pelo menos uma tarefa")

        if len(plan.tasks) > 7:
            return PolicyDecision(False, "Máximo de 7 tarefas por plano")

        # Check for duplicate task_ids
        task_ids = [t.task_id for t in plan.tasks]
        if len(task_ids) != len(set(task_ids)):
            return PolicyDecision(False, "task_ids duplicados não são permitidos")

        return PolicyDecision(True, "Estrutura básica válida")

    def _check_capabilities(self, plan) -> "PolicyDecision":
        """Check if all capabilities exist and are authorized."""
        for task in plan.tasks:
            if task.capability not in Capability.__members__.values():
                return PolicyDecision(
                    False,
                    f"Capability desconhecida: {task.capability}",
                )

            # Check if capability is deprecated or disabled
            if self._is_capability_disabled(task.capability):
                return PolicyDecision(
                    False,
                    f"Capability desabilitada: {task.capability}",
                )

        return PolicyDecision(True, "Todas as capabilities existem e estão autorizadas")

    def _is_capability_disabled(self, capability: str) -> bool:
        """Check if a capability is disabled."""
        # Could be extended to check configuration
        disabled = set()  # Could be loaded from config
        return capability in disabled

    def _check_risk_limits(self, plan) -> "PolicyDecision":
        """Check if task count respects risk level limits."""
        max_allowed = self.MAX_TASKS_BY_RISK.get(plan.risk, 1)
        if len(plan.tasks) > max_allowed:
            return PolicyDecision(
                False,
                f"Risco {plan.risk.value} permite no máximo {max_allowed} tarefas, "
                f"mas plano tem {len(plan.tasks)}",
            )
        return PolicyDecision(True, "Limite de risco respeitado")

    def _check_approvals(self, plan) -> "PolicyDecision":
        """Check approval requirements for critical actions."""
        required_approvals = []

        for task in plan.tasks:
            # Check critical capabilities
            if task.capability in self.CRITICAL_CAPABILITIES:
                if not task.requires_approval:
                    return PolicyDecision(
                        False,
                        f"Capability {task.capability} requer aprovação explícita "
                        f"(requires_approval=true)",
                    )
                required_approvals.append(f"{task.task_id}: {task.capability}")

            # Check if risk level requires approval
            if plan.risk in {RiskLevel.HIGH, RiskLevel.CRITICAL}:
                required_approvals.append(f"plan-risk-{plan.risk.value}")

        return PolicyDecision(
            True,
            "Requisitos de aprovação verificados",
            required_approvals=required_approvals,
        )

    def _check_governance(self, plan) -> "PolicyDecision":
        """Check against NCAP GovernanceEngine if available."""
        if not self.governance_engine:
            return PolicyDecision(True, "Governance engine não configurado")

        try:
            # Check if plan actions are allowed by governance
            for task in plan.tasks:
                if hasattr(self.governance_engine, "is_action_allowed"):
                    allowed = self.governance_engine.is_action_allowed(
                        action=task.capability,
                        context={"task_id": task.task_id, "arguments": task.arguments},
                    )
                    if not allowed:
                        return PolicyDecision(
                            False,
                            f"Ação {task.capability} não permitida pela governança",
                        )
        except Exception as e:
            if self.strict:
                return PolicyDecision(False, f"Erro na verificação de governança: {e}")

        return PolicyDecision(True, "Governança aprovada")

    def _check_membership(self, plan) -> "PolicyDecision":
        """Check against MembershipPolicy if available."""
        if not self.membership_policy:
            return PolicyDecision(True, "Membership policy não configurada")

        try:
            # Verify that required capabilities are available to current members
            for task in plan.tasks:
                if hasattr(self.membership_policy, "has_capability"):
                    if not self.membership_policy.has_capability(task.capability):
                        return PolicyDecision(
                            False,
                            f"Nenhum membro ativo possui capability: {task.capability}",
                        )
        except Exception as e:
            if self.strict:
                return PolicyDecision(False, f"Erro na verificação de membership: {e}")

        return PolicyDecision(True, "Membership policy aprovada")

    def request_approval(self, action: str, context: dict) -> bool:
        """Request human approval for an action."""
        if self.approval_callback:
            return self.approval_callback(action, context)
        return False  # Default deny if no callback

    def record_approval(self, action: str, approved: bool) -> None:
        """Record approval decision for caching."""
        self._approval_cache[action] = approved

    def check_cached_approval(self, action: str) -> Optional[bool]:
        """Check if approval was previously granted."""
        return self._approval_cache.get(action)


class PolicyGateContext:
    """Context for policy evaluation during plan execution."""

    def __init__(self, policy_gate: PolicyGate, plan: dict):
        self.policy_gate = policy_gate
        self.plan = plan
        self.approved_tasks: Set[str] = set()
        self.rejected_tasks: Set[str] = set()

    def is_task_approved(self, task_id: str) -> bool:
        return task_id in self.approved_tasks

    def approve_task(self, task_id: str) -> None:
        self.approved_tasks.add(task_id)

    def reject_task(self, task_id: str) -> None:
        self.rejected_tasks.add(task_id)

    def can_execute_task(self, task_id: str) -> bool:
        """Check if task can be executed (approved and not rejected)."""
        if task_id in self.rejected_tasks:
            return False
        task = next((t for t in self.plan.get("tasks", []) if t["task_id"] == task_id), None)
        if not task:
            return False
        if task.get("requires_approval", False):
            return task_id in self.approved_tasks
        return True