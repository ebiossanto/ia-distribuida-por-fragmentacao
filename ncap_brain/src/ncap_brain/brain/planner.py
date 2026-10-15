"""Planner module for ncap_brain - generates and validates structured plans."""

from __future__ import annotations

import json
import jsonschema
from typing import Any, Dict, List, Optional

from ncap_brain.domain.errors import PlanSemanticError, PlanSyntaxError, PlanValidationError
from ncap_brain.domain.models import Plan, Task, Capability, ALL_CAPABILITIES
from ncap_brain.domain.schemas import PLAN_JSON_SCHEMA


class Planner:
    """Generates and validates structured plans from natural language goals."""

    def __init__(self, model_client, strict: bool = True):
        self.model_client = model_client
        self.strict = strict

    async def create_plan(self, goal: str, context: str = "") -> dict:
        """Generate a plan from a goal using the model client."""
        plan = await self.model_client.generate_plan(goal, context)
        validated = self.validate_plan(plan)
        return validated

    def validate_plan(self, plan: Plan) -> dict:
        """Validate a plan comprehensively."""
        plan_dict = plan.model_dump()

        # Level 1: Syntax validation (JSON Schema)
        self._validate_syntax(plan_dict)

        # Level 2: Semantic validation
        self._validate_semantics(plan)

        # Level 3: Policy validation (will be done by PolicyGate)
        # Done separately in PolicyGate

        return plan_dict

    def _validate_syntax(self, plan_dict: dict) -> None:
        """Validate JSON syntax against schema."""
        try:
            jsonschema.validate(instance=plan_dict, schema=PLAN_JSON_SCHEMA)
        except jsonschema.ValidationError as e:
            raise PlanSyntaxError(f"Plano não corresponde ao schema JSON: {e.message}")

    def _validate_semantics(self, plan: Plan) -> None:
        """Validate semantic correctness of the plan."""
        # Check task count
        if len(plan.tasks) > 7:
            raise PlanSemanticError(f"Máximo de 7 tarefas permitidas, recebido {len(plan.tasks)}")

        # Check for duplicate task_ids
        task_ids = [t.task_id for t in plan.tasks]
        if len(task_ids) != len(set(task_ids)):
            raise PlanSemanticError("task_ids duplicados encontrados")

        # Validate each task
        for task in plan.tasks:
            self._validate_task(task)

        # Check goal-task coherence
        if not self._check_goal_task_coherence(plan):
            raise PlanSemanticError("Plano não parece coerente com o objetivo declarado")

    def _validate_task(self, task: Task) -> None:
        """Validate a single task."""
        # Task ID format already validated by schema pattern

        # Check capability exists (already validated by enum in schema)

        # Check timeout is reasonable
        if task.timeout_ms < 100 or task.timeout_ms > 30000:
            raise PlanSemanticError(f"Timeout inválido para tarefa {task.task_id}: {task.timeout_ms}ms")

        # Check approval requirements for critical capabilities
        if task.capability in {"ACTUATE_RELAY", "ACTUATE_LED"} and not task.requires_approval:
            raise PlanSemanticError(
                f"Capability {task.capability} requer aprovação (requires_approval=true)"
            )

        # Validate task_id format (already checked by schema, but double-check)
        if not task.task_id or not task.task_id[0].islower():
            raise PlanSemanticError(f"task_id deve começar com letra minúscula: {task.task_id}")

    def _check_goal_task_coherence(self, plan: Plan) -> bool:
        """Basic check if tasks seem relevant to goal."""
        goal_lower = plan.goal.lower()
        task_capabilities = {t.capability.lower() for t in plan.tasks}

        # Simple keyword matching
        keywords_map = {
            "temperatur": {"read_temperature"},
            "temperatura": {"read_temperature"},
            "umidade": {"read_humidity"},
            "humidity": {"read_humidity"},
            "luz": {"read_light"},
            "luminosidade": {"read_light"},
            "pressão": {"read_pressure"},
            "pressao": {"read_pressure"},
            "proximidade": {"read_proximity"},
            "movimento": {"read_motion"},
            "movement": {"read_motion"},
            "sistema": {"read_system_status"},
            "status": {"read_system_status"},
            "relé": {"actuate_relay"},
            "rele": {"actuate_relay"},
            "relay": {"actuate_relay"},
            "led": {"actuate_led"},
        }

        for keyword, expected_caps in keywords_map.items():
            if keyword in goal_lower:
                if not any(cap in task_capabilities for cap in expected_caps):
                    return False
        return True


class PlanValidator:
    """Standalone plan validator for use outside the planner."""

    @staticmethod
    def validate_plan_dict(plan_dict: dict) -> tuple[bool, List[str]]:
        """Validate a plan dictionary. Returns (is_valid, errors)."""
        errors = []

        try:
            plan = Plan(**plan_dict)
        except Exception as e:
            errors.append(f"Estrutura básica inválida: {e}")
            return False, errors

        # Syntax validation
        try:
            from ncap_brain.domain.schemas import PLAN_JSON_SCHEMA
            import jsonschema
            jsonschema.validate(instance=plan_dict, schema=PLAN_JSON_SCHEMA)
        except jsonschema.ValidationError as e:
            errors.append(f"Schema inválido: {e.message}")

        # Semantic validation
        planner = Planner(None)  # type: ignore
        try:
            planner._validate_semantics(plan)
        except PlanSemanticError as e:
            errors.append(f"Semântica: {e}")
        except PlanSyntaxError as e:
            errors.append(f"Sintaxe: {e}")

        return len(errors) == 0, errors