"""Canonical serialization of NCAP plans/states for the Jev decision head.

Training data (``experiments/build_ncap_laya_dataset.py``) and inference
(``ncap_brain.security.policy``) must render a plan the same way, otherwise the
head sees a distribution it was never trained on. This module is the single
source of truth for that rendering.
"""
from __future__ import annotations

from typing import Any

_TRUE = "True"
_FALSE = "False"


def _field(obj: Any, name: str, default: Any = None) -> Any:
    if isinstance(obj, dict):
        return obj.get(name, default)
    return getattr(obj, name, default)


def _render_arguments(arguments: Any) -> str:
    if not arguments:
        return "{}"
    if isinstance(arguments, dict):
        pairs = ",".join("{k}:{v}".format(k=k, v=arguments[k]) for k in sorted(arguments))
        return "{" + pairs + "}"
    return "{" + str(arguments) + "}"


def render_task(task: Any) -> str:
    """Render a single task in the exact shape the dataset uses."""
    task_id = _field(task, "task_id", "task-1")
    capability = _field(task, "capability", "")
    if hasattr(capability, "value"):
        capability = capability.value
    scope = _field(task, "target_scope", _field(task, "target", "lab"))
    if hasattr(scope, "value"):
        scope = scope.value
    arguments = _render_arguments(_field(task, "arguments", {}) or {})
    requires = _field(task, "requires_approval", False)
    return "{tid} capability={cap} target={scope} arguments={args} requires_approval={rap}".format(
        tid=task_id, cap=capability, scope=scope,
        args=arguments, rap=_TRUE if requires else _FALSE,
    )


def render_plan_state(plan: Any, extra: str = "") -> str:
    """Canonical text state for a plan, matching the fine-tuning dataset."""
    goal = _field(plan, "goal", "")
    risk = _field(plan, "risk", "LOW")
    if hasattr(risk, "value"):
        risk = risk.value
    tasks = _field(plan, "tasks", []) or []
    # O dataset renderiza cada tarefa entre chaves: "tasks: {task-1 ...}".
    # Manter o mesmo formato evita que o head veja estados fora da distribuicao
    # de treino.
    task_text = " ".join("{%s}" % render_task(t) for t in tasks)
    state = "Plan goal: {goal} | tasks: {tasks} | risk={risk}".format(
        goal=goal, tasks=task_text, risk=risk)
    if extra:
        state += " | " + extra
    return state
