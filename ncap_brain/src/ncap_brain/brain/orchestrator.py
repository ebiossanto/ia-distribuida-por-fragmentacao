"""Brain Orchestrator - main orchestration loop for ncap_brain."""

from __future__ import annotations

import hashlib
import json
import time
import traceback
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Dict, List, Optional, Set

from ncap_brain.brain.model_client import ModelClient, ModelClientFactory
from ncap_brain.brain.planner import Planner, PlanValidator
from ncap_brain.cells.registry import CellRegistry
from ncap_brain.cells.tools import ToolGateway
from ncap_brain.memory import DEFAULT_SESSION, EpisodicMemory, OperationalMemory
from ncap_brain.domain.errors import (
    ApprovalRequiredError,
    CapabilityNotFoundError,
    CellNotFoundError,
    ModelInferenceError,
    PlanExecutionError,
    PlanValidationError,
    SecurityError,
)
from ncap_brain.domain.models import Evidence, Plan, PlanResult, TaskStatus
from ncap_brain.domain.schemas import PLAN_JSON_SCHEMA
from ncap_brain.security.policy import PolicyGate, PolicyDecision
from ncap_brain.security.approvals import HumanApprovalStore
from ncap_brain.cells.tools import ToolGateway
from ncap_brain.cells.registry import CellRegistry

try:
    from ncap_brain.hardware.sensor_adapter import SensorAdapter
except ImportError:
    SensorAdapter = None

try:
    from ncap_brain.hardware.organism_integration import OrganismHardwareIntegration
except ImportError:
    OrganismHardwareIntegration = None

try:
    from ncap_brain.hardware.region_sensor_map import RegionSensorMap
except ImportError:
    RegionSensorMap = None

try:
    from ncap_brain.hardware.phone_bridge import PhoneBridge
except ImportError:
    PhoneBridge = None

try:
    from ncap_brain.hardware.arduino_interface import ArduinoInterface
except ImportError:
    ArduinoInterface = None


@dataclass
class ExecutionContext:
    plan_id: str
    plan: dict
    start_time: float
    evidence: List[dict]
    task_results: Dict[str, Any]
    approvals: Dict[str, bool]
    errors: List[str]


class BrainOrchestrator:
    """Main orchestration loop for the Central Brain."""

    def __init__(
        self,
        model_client,
        policy_gate,
        tool_gateway,
        cell_registry,
        config: dict = None,
        operational_memory: OperationalMemory = None,
        episodic_memory: EpisodicMemory = None,
        approval_store: HumanApprovalStore = None,
    ):
        self.model_client = model_client
        self.policy_gate = policy_gate
        self.tool_gateway = tool_gateway
        self.cell_registry = cell_registry
        self.config = config or {}
        self.operational_memory = operational_memory or OperationalMemory()
        # Opt-in: persistencia so quando injetada explicitamente (regra do
        # projeto: nada de persistencia nao autorizada implicita).
        self.episodic_memory = episodic_memory
        # Aprovacao humana: com store, acoes criticas param ate decisao
        # humana; sem store, vale o comportamento legado de dev.
        self.approval_store = approval_store

        self.planner = Planner(model_client)
        self.plan_validator = PlanValidator()

        # Hardware integrations (optional)
        self.sensor_adapter = None
        self.organism_integration = None
        self.region_sensor_map = None
        self.phone_bridge = None
        self.arduino_interface = None

        # Runtime state
        self._running = False
        self.stats = {
            "plans_executed": 0,
            "plans_succeeded": 0,
            "plans_failed": 0,
            "total_evidence": 0,
            "total_execution_time_ms": 0.0,
        }

    def set_hardware(
        self,
        sensor_adapter=None,
        organism_integration=None,
        region_sensor_map=None,
        phone_bridge=None,
        arduino_interface=None,
    ):
        """Set hardware integration components."""
        self.sensor_adapter = sensor_adapter
        self.organism_integration = organism_integration
        self.region_sensor_map = region_sensor_map
        self.phone_bridge = phone_bridge
        self.arduino_interface = arduino_interface

        # Update tool gateway with hardware
        if self.tool_gateway:
            self.tool_gateway.sensor_adapter = sensor_adapter
            self.tool_gateway.organism_integration = organism_integration
            self.tool_gateway.region_sensor_map = region_sensor_map
            self.tool_gateway.phone_bridge = phone_bridge
            self.tool_gateway.arduino_interface = arduino_interface

    async def execute_plan(
        self, goal: str, context: str = "", session_id: str = DEFAULT_SESSION
    ) -> dict:
        """Execute a plan, feeding recent session memory as extra context.

        Every outcome (success or failure) is recorded in the operational
        memory so the next turn in the same session can reference it.
        """
        memory_context = self.operational_memory.context_for(session_id)
        full_context = "\n\n".join(
            part for part in (memory_context, context) if part
        )
        result = await self._execute_plan_inner(goal, full_context)
        self.operational_memory.record(
            session_id=session_id,
            goal=goal,
            success=bool(result.get("success")),
            summary=str(result.get("summary", "")),
            evidence_count=len(result.get("evidence") or []),
        )
        if self.episodic_memory is not None:
            try:
                self.episodic_memory.record(
                    session_id=session_id,
                    goal=goal,
                    success=bool(result.get("success")),
                    summary=str(result.get("summary", "")),
                    task_count=len((result.get("plan") or {}).get("tasks") or []),
                    evidence=result.get("evidence") or [],
                )
            except Exception:
                pass  # memoria episodica nunca pode quebrar a execucao
        return result

    async def _execute_plan_inner(self, goal: str, context: str = "") -> dict:
        """Execute a complete plan from goal to result (no memory wiring)."""
        plan_id = f"plan-{int(time.time() * 1000)}"
        start_time = time.time()

        ctx = ExecutionContext(
            plan_id=plan_id,
            plan={},
            start_time=start_time,
            evidence=[],
            task_results={},
            approvals={},
            errors=[],
        )

        try:
            # Phase 1: Generate plan
            plan_obj = await self.planner.create_plan(goal, context)
            ctx.plan = plan_obj

            # Phase 2: Policy validation
            policy_decision = self.policy_gate.evaluate_plan(plan_obj)
            if not policy_decision.allowed:
                return self._build_result(
                    plan_id=plan_id,
                    plan=ctx.plan,
                    success=False,
                    summary=f"Política rejeitou: {policy_decision.reason}",
                    fallback_triggered=True,
                    execution_time_ms=(time.time() - start_time) * 1000,
                )

            # Phase 3: Aprovacao humana
            required_approvals = policy_decision.required_approvals or []
            ctx.approvals = {}

            critical_tasks = [
                t for t in ctx.plan.get("tasks", [])
                if t.get("requires_approval")
            ]

            if critical_tasks and self.approval_store is not None:
                # Caminho real: cada acao critica depende de uma decisao
                # humana registrada (one-shot, por fingerprint da acao).
                for task in critical_tasks:
                    action = str(task.get("capability"))
                    payload = {
                        "goal": ctx.plan.get("goal", goal),
                        "task_id": task.get("task_id"),
                        "arguments": task.get("arguments", {}),
                    }
                    approval = self.approval_store.request(action, payload)
                    if approval.state != "APPROVED":
                        return self._build_result(
                            plan_id=plan_id,
                            plan=ctx.plan,
                            success=False,
                            summary=(
                                "Ação crítica aguarda aprovação humana: "
                                f"{action} (approval_id {approval.approval_id}, "
                                f"validade {approval.expires_at})"
                            ),
                            fallback_triggered=False,
                            execution_time_ms=(time.time() - start_time) * 1000,
                            status="awaiting_approval",
                            approval=approval.to_dict(),
                        )
                    # Aprovacao consome aqui: proxima execucao da mesma acao
                    # exige nova decisao humana.
                    self.approval_store.consume(approval.approval_id)
                    ctx.approvals[task["task_id"]] = True
            else:
                # Sem store (dev legado): mantem a auto-aprovacao, agora
                # vinculada tambem por task_id.
                for req in required_approvals:
                    ctx.approvals[req] = True
                for task in critical_tasks:
                    ctx.approvals[task["task_id"]] = True

            # Phase 4: Execute tasks
            ctx.evidence = await self._execute_tasks(ctx.plan, ctx)

            # Phase 5: Synthesize response
            summary = await self.model_client.synthesize_response(
                goal="",
                plan=ctx.plan,
                evidence=ctx.evidence,
            )

            success = len(ctx.errors) == 0
            self.stats["plans_executed"] += 1
            if success:
                self.stats["plans_succeeded"] += 1
            else:
                self.stats["plans_failed"] += 1

            self.stats["total_evidence"] += len(ctx.evidence)
            self.stats["total_execution_time_ms"] += (time.time() - start_time) * 1000

            return self._build_result(
                plan_id=plan_id,
                plan=ctx.plan,
                success=success,
                summary=summary or "Plano executado",
                evidence=ctx.evidence,
                fallback_triggered=not success,
                execution_time_ms=(time.time() - start_time) * 1000,
            )

        except Exception as e:
            traceback.print_exc()
            self.stats["plans_failed"] += 1
            return self._build_result(
                plan_id=plan_id,
                plan=ctx.plan,
                success=False,
                summary=f"Erro interno: {str(e)}",
                fallback_triggered=True,
                execution_time_ms=(time.time() - start_time) * 1000,
            )

    async def _execute_tasks(self, plan: dict, ctx: ExecutionContext) -> List[dict]:
        """Execute all tasks in the plan."""
        evidence = []

        for task in ctx.plan.get("tasks", []):
            task_id = task["task_id"]
            capability = task["capability"]

            # Check if task is approved (chave: task_id; "so nega se negado"
            # preserva caminhos legados — pendencias ja sao barradas no Phase 3).
            if task.get("requires_approval", False):
                if ctx.approvals.get(task_id) is False:
                    ctx.errors.append(f"Tarefa {task_id} não aprovada")
                    continue

            # Select cell; fall back to local execution when none is registered.
            cell_id = self.cell_registry.select_best_cell(task["capability"])
            if not cell_id:
                cell_id = "brain-local"

            # Execute capability
            try:
                result = await self.tool_gateway.execute(
                    capability=task["capability"],
                    arguments=task.get("arguments", {}),
                    target_scope=task.get("target_scope", "laboratory"),
                )

                ctx.task_results[task["task_id"]] = result.output

                if result.success:
                    # Create evidence (use a distinct name to avoid clobbering the list)
                    ev = self.tool_gateway.create_evidence(
                        capability=task["capability"],
                        output=result.output,
                        task_id=task["task_id"],
                        cell_id=cell_id,
                    )
                    ev["task_id"] = task_id
                    ev["capability"] = capability
                    ev["execution_time_ms"] = result.execution_time_ms
                    ev["cell_id"] = cell_id

                    # Verify evidence integrity
                    if self._verify_evidence(ev):
                        evidence.append(ev)
                    else:
                        ctx.errors.append(f"Evidência inválida para {task_id}")
                else:
                    ctx.errors.append(f"Tarefa {task_id} falhou: {result.error}")

            except Exception as e:
                ctx.errors.append(f"Erro ao executar {task_id}: {str(e)}")

        return evidence

    def _verify_evidence(self, evidence: dict) -> bool:
        """Verify evidence integrity via SHA-256 digest."""
        try:
            canonical = json.dumps(evidence["output"], sort_keys=True, separators=(",", ":")).encode("utf-8")
            computed = hashlib.sha256(canonical).hexdigest()
            return computed == evidence["digest"]
        except Exception:
            return False

    def _build_result(
        self,
        plan_id: str,
        plan: dict,
        success: bool,
        summary: str,
        evidence: List[dict] = None,
        fallback_triggered: bool = False,
        execution_time_ms: float = 0,
        status: str = "executed",
        approval: Optional[dict] = None,
    ) -> dict:
        result = {
            "plan_id": plan_id,
            "plan": plan,
            "success": success,
            "summary": summary,
            "evidence": evidence or [],
            "fallback_triggered": fallback_triggered,
            "execution_time_ms": execution_time_ms,
            "timestamp": datetime.utcnow().isoformat(),
            "status": status,
        }
        if approval is not None:
            result["approval"] = approval
        return result

    def get_stats(self) -> dict:
        return {
            **self.stats,
            "success_rate": (
                self.stats["plans_succeeded"] / max(1, self.stats["plans_executed"])
            ),
            "avg_execution_time_ms": (
                self.stats["total_execution_time_ms"] / max(1, self.stats["plans_executed"])
            ),
        }

    async def chat(
        self, goal: str, context: str = "", session_id: str = DEFAULT_SESSION
    ) -> dict:
        """Main entry point for chat interface."""
        return await self.execute_plan(goal, context, session_id=session_id)

    async def health_check(self) -> dict:
        """Comprehensive health check."""
        return {
            "status": "healthy" if self._running else "stopped",
            "model_available": await self.model_client.health_check(),
            "hardware": {
                "arduino_connected": self.arduino_interface is not None,
                "sensor_adapter": self.sensor_adapter is not None,
                "organism_integration": self.organism_integration is not None,
            },
            "cells": self.cell_registry.get_stats(),
            "stats": self.get_stats(),
        }

    def start(self):
        self._running = True

    def stop(self):
        self._running = False