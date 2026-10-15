"""Tests for ncap_brain."""

import pytest
from ncap_brain.domain.models import Plan, Task, Capability, BrainConfig, SensorEvent
from ncap_brain.domain.errors import PlanValidationError, PlanSyntaxError, PlanSemanticError
from ncap_brain.brain.planner import Planner, PlanValidator
from ncap_brain.brain.model_client import DeterministicStubModel
from ncap_brain.security.policy import PolicyGate, PolicyDecision
from ncap_brain.cells.registry import CellRegistry, CellRegistryEntry
from ncap_brain.cells.tools import ToolGateway
from ncap_brain.hardware.sensor_adapter import SensorAdapter
from ncap_brain.domain.models import Plan, RiskLevel


class TestDomainModels:
    def test_plan_creation(self):
        plan = Plan(
            goal="test goal",
            risk="LOW",
            tasks=[
                Task(task_id="temp-1", capability="READ_TEMPERATURE", target_scope="lab", arguments={}, timeout_ms=3000, requires_approval=False)
            ],
            success_condition="test",
            fallback="fallback"
        )
        assert plan.goal == "test goal"
        assert plan.risk == "LOW"
        assert len(plan.tasks) == 1

    def test_plan_risk_validation(self):
        with pytest.raises(Exception):
            Plan(goal="test", risk="INVALID", tasks=[], success_condition="test", fallback="fb")

    def test_task_validation(self):
        task = Task(task_id="temp-1", capability="READ_TEMPERATURE", target_scope="lab")
        assert task.capability == "READ_TEMPERATURE"

    def test_invalid_capability(self):
        with pytest.raises(Exception):
            Task(task_id="test-1", capability="INVALID_CAP", target_scope="lab")

    def test_sensor_event(self):
        event = SensorEvent(sensor_id="sensor_temp", value=25.0, unit="C")
        assert event.sensor_id == "sensor_temp"
        assert event.value == 25.0

    def test_brain_config(self):
        config = BrainConfig()
        assert config.port == 8090
        assert config.host == "127.0.0.1"


class TestDeterministicStubModel:
    @pytest.mark.asyncio
    async def test_generate_plan_temperature(self):
        model = DeterministicStubModel(delay_ms=0)
        plan = await model.generate_plan("verificar temperatura")
        assert plan.goal == "verificar temperatura"
        assert plan.risk == "LOW"
        assert len(plan.tasks) == 1
        assert plan.tasks[0].capability == "READ_TEMPERATURE"

    @pytest.mark.asyncio
    async def test_generate_plan_system_status(self):
        model = DeterministicStubModel(delay_ms=0)
        plan = await model.generate_plan("verificar status do sistema")
        assert plan.tasks[0].capability == "READ_SYSTEM_STATUS"

    @pytest.mark.asyncio
    async def test_generate_plan_relay(self):
        model = DeterministicStubModel(delay_ms=0)
        plan = await model.generate_plan("acionar relé")
        assert plan.risk == "HIGH"
        assert plan.tasks[0].capability == "ACTUATE_RELAY"
        assert plan.tasks[0].requires_approval == True

    @pytest.mark.asyncio
    async def test_synthesize_response(self):
        model = DeterministicStubModel(delay_ms=0)
        evidence = [{"sensor_id": "sensor_temp", "value": 25.0, "unit": "C"}]
        response = await model.synthesize_response("temp", {}, evidence)
        assert "sensor_temp" in response
        assert "25.0" in response


class TestPlanner:
    @pytest.fixture
    def planner(self):
        model = DeterministicStubModel(delay_ms=0)
        return Planner(model)

    @pytest.mark.asyncio
    async def test_create_plan(self, planner):
        plan = await planner.create_plan("verificar temperatura")
        assert "goal" in plan
        assert "tasks" in plan
        assert len(plan["tasks"]) >= 1

    def test_validate_plan_syntax(self):
        validator = PlanValidator()
        valid_plan = {
            "goal": "test",
            "risk": "LOW",
            "tasks": [
                {"task_id": "temp-1", "capability": "READ_TEMPERATURE", "target_scope": "lab", "arguments": {}, "timeout_ms": 3000, "requires_approval": False}
            ],
            "success_condition": "test",
            "fallback": "fb"
        }
        is_valid, errors = PlanValidator.validate_plan_dict(valid_plan)
        assert is_valid == True
        assert len(errors) == 0

    def test_invalid_plan_syntax(self):
        invalid_plan = {"goal": "test"}  # missing required fields
        is_valid, errors = PlanValidator.validate_plan_dict(invalid_plan)
        assert is_valid == False
        assert len(errors) > 0


class TestPolicyGate:
    @pytest.fixture
    def policy_gate(self):
        return PolicyGate(strict=True)

    def test_basic_structure_valid(self, policy_gate):
        from ncap_brain.domain.models import Plan
        plan = Plan(
            goal="test",
            risk="LOW",
            tasks=[{"task_id": "t1", "capability": "READ_TEMPERATURE", "target_scope": "lab", "arguments": {}, "timeout_ms": 3000, "requires_approval": False}],
            success_condition="ok",
            fallback="fb"
        )
        decision = policy_gate._check_basic_structure(plan)
        assert decision.allowed == True

    def test_basic_structure_no_tasks(self, policy_gate):
        from ncap_brain.domain.models import Plan
        plan = Plan(goal="test", risk="LOW", tasks=[], success_condition="ok", fallback="fb")
        decision = policy_gate._check_basic_structure(plan)
        assert decision.allowed == False

    def test_capability_validation(self, policy_gate):
        from ncap_brain.domain.models import Plan, Task
        plan = Plan(goal="test", risk="LOW", tasks=[Task(task_id="t1", capability="INVALID", target_scope="lab", arguments={}, timeout_ms=3000, requires_approval=False)], success_condition="ok", fallback="fb")
        decision = policy_gate._check_capabilities(plan)
        assert decision.allowed == False

    def test_risk_limits(self, policy_gate):
        from ncap_brain.domain.models import Plan, Task
        plan = Plan(goal="test", risk="CRITICAL", tasks=[Task(task_id=f"t{i}", capability="READ_TEMPERATURE", target_scope="lab", arguments={}, timeout_ms=3000, requires_approval=False) for i in range(3)], success_condition="ok", fallback="fb")
        decision = policy_gate._check_risk_limits(plan)
        assert decision.allowed == False  # CRITICAL allows only 1 task

    def test_critical_capability_requires_approval(self, policy_gate):
        from ncap_brain.domain.models import Plan, Task
        plan = Plan(goal="test", risk="LOW", tasks=[Task(task_id="t1", capability="ACTUATE_RELAY", target_scope="lab", arguments={}, timeout_ms=3000, requires_approval=False)], success_condition="ok", fallback="fb")
        decision = policy_gate._check_approvals(plan)
        assert decision.allowed == False

    def test_critical_capability_with_approval(self, policy_gate):
        from ncap_brain.domain.models import Plan, Task
        plan = Plan(goal="test", risk="LOW", tasks=[Task(task_id="t1", capability="ACTUATE_RELAY", target_scope="lab", arguments={}, timeout_ms=3000, requires_approval=True)], success_condition="ok", fallback="fb")
        decision = policy_gate._check_approvals(plan)
        assert decision.allowed == True
        assert len(decision.required_approvals) > 0


class TestCellRegistry:
    def test_register_cell(self):
        registry = CellRegistry()
        from ncap_brain.domain.models import CellInfo
        cell = CellInfo(cell_id="cell-1", capabilities=["READ_TEMPERATURE"], region_ids=["region-1"])
        registry.register_cell(cell)
        assert "cell-1" in registry.cells

    def test_get_cells_by_capability(self):
        registry = CellRegistry()
        from ncap_brain.domain.models import CellInfo
        cell1 = CellInfo(cell_id="cell-1", capabilities=["READ_TEMPERATURE"], region_ids=["region-1"])
        cell2 = CellInfo(cell_id="cell-2", capabilities=["READ_HUMIDITY"], region_ids=["region-1"])
        registry.register_cell(cell1)
        registry.register_cell(cell2)
        cells = registry.get_cells_by_capability("READ_TEMPERATURE")
        assert len(cells) == 1
        assert cells[0].cell_id == "cell-1"

    def test_heartbeat(self):
        registry = CellRegistry()
        from ncap_brain.domain.models import CellInfo
        cell = CellInfo(cell_id="cell-1", capabilities=["READ_TEMPERATURE"], region_ids=["region-1"])
        registry.register_cell(cell)
        assert registry.heartbeat("cell-1") == True
        assert registry.heartbeat("nonexistent") == False

    def test_heartbeat_cleanup(self):
        registry = CellRegistry(heartbeat_timeout=1.0, max_missed_heartbeats=2)
        from ncap_brain.domain.models import CellInfo
        cell = CellInfo(cell_id="cell-1", capabilities=["READ_TEMPERATURE"])
        registry.register_cell(cell)
        # Simulate time passing
        import time
        time.sleep(1.5)
        removed = registry.cleanup()
        # Should not be removed yet (only 1 missed heartbeat)
        assert removed == 0


class TestToolGateway:
    @pytest.fixture
    def gateway(self):
        return ToolGateway()

    @pytest.mark.asyncio
    async def test_read_temperature(self, gateway):
        result = await gateway.execute("READ_TEMPERATURE", {})
        assert result.success == True
        assert "temperature" in result.output

    @pytest.mark.asyncio
    async def test_unknown_capability(self, gateway):
        result = await gateway.execute("UNKNOWN_CAPABILITY", {})
        assert result.success == False
        assert "não suportada" in result.error


class TestPolicyGate:
    def test_approve_critical_action(self):
        gate = PolicyGate()
        decision = gate.request_approval("critical_action", {"action": "ACTUATE_RELAY"})
        assert decision == False  # Default deny

    def test_cached_approval(self):
        gate = PolicyGate()
        gate.record_approval("action1", True)
        assert gate.check_cached_approval("action1") == True
        assert gate.check_cached_approval("action2") is None


class TestSensorAdapter:
    def test_sensor_adapter_creation(self):
        adapter = SensorAdapter(port="COM4", baudrate=9600)
        assert adapter.port == "COM4"
        assert adapter.baudrate == 9600


class TestIntegration:
    @pytest.mark.asyncio
    async def test_full_stack_simulation(self):
        """Test a simple end-to-end flow with stub model."""
        from ncap_brain.brain.model_client import DeterministicStubModel
        from ncap_brain.brain.planner import Planner
        from ncap_brain.security.policy import PolicyGate
        from ncap_brain.cells.tools import ToolGateway
        from ncap_brain.cells.registry import CellRegistry
        from ncap_brain.brain.orchestrator import BrainOrchestrator
        from ncap_brain.organization.organism import OrganismRegistryReplica, RegistryPolicy

        model = DeterministicStubModel(delay_ms=0)
        planner = Planner(DeterministicStubModel(delay_ms=0))
        policy = PolicyGate()
        tool_gateway = ToolGateway()
        cell_registry = CellRegistry()
        
        organism = OrganismRegistryReplica(
            replica_id="test-replica",
            organism_id="test-organism",
            policy=RegistryPolicy()
        )

        orchestrator = BrainOrchestrator(
            model_client=DeterministicStubModel(delay_ms=0),
            policy_gate=PolicyGate(),
            tool_gateway=ToolGateway(),
            cell_registry=CellRegistry(),
            config={}
        )

        result = await orchestrator.execute_plan("verificar temperatura", "")
        assert result["success"] == True
        assert "temperature" in str(result["evidence"]).lower()


if __name__ == "__main__":
    pytest.main([__file__, "-v"])