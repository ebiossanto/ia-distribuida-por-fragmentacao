"""Init file for ncap_brain package."""

from .domain.errors import (
    BrainError,
    ModelError,
    ModelLoadError,
    ModelInferenceError,
    ValidationError,
    PlanValidationError,
    PlanSyntaxError,
    PlanSemanticError,
    SecurityError,
    UnauthorizedActionError,
    CapabilityNotFoundError,
    ApprovalRequiredError,
    CellError,
    CellNotFoundError,
    CellUnhealthyError,
    EvidenceError,
    EvidenceVerificationError,
    DatabaseError,
    ConfigurationError,
    ModelNotConfiguredError,
    LlamaCppConnectionError,
    TimeoutError,
    CircuitBreakerError,
)

from .domain.models import (
    Plan,
    Task,
    Capability,
    ALL_CAPABILITIES,
    RiskLevel,
    TaskStatus,
    Evidence,
    PlanResult,
    SensorEvent,
    BrainConfig,
    CellInfo,
    RegionInfo,
    BrainStats,
)

from .domain.schemas import PLAN_JSON_SCHEMA, PLAN_RESPONSE_FORMAT

from .brain.model_client import ModelClient, DeterministicStubModel, LlamaCppClient, ModelClientFactory
from .brain.planner import Planner, PlanValidator
from .brain.orchestrator import BrainOrchestrator, ExecutionContext
from .security.policy import PolicyGate, PolicyDecision, PolicyGateContext
from .cells.registry import CellRegistry, CellRegistryEntry, AsyncCellRegistry
from .cells.tools import ToolGateway, ToolResult
from .hardware import (
    ArduinoInterface,
    ArduinoCellIntegration,
    SensorAdapter,
    PhoneBridge,
    MDNSDiscovery,
    DiscoveredService,
    OrganismHardwareIntegration,
    RegionSensorMap,
    SensorRegionMapping,
    create_default_region_sensor_map,
)
from .api.http_server import create_app

__version__ = "0.1.0"

__all__ = [
    # Errors
    "BrainError",
    "ModelError",
    "ModelLoadError",
    "ModelInferenceError",
    "ValidationError",
    "PlanValidationError",
    "PlanSyntaxError",
    "PlanSemanticError",
    "SecurityError",
    "UnauthorizedActionError",
    "CapabilityNotFoundError",
    "ApprovalRequiredError",
    "CellError",
    "CellNotFoundError",
    "CellUnhealthyError",
    "EvidenceError",
    "EvidenceVerificationError",
    "DatabaseError",
    "ConfigurationError",
    "ModelNotConfiguredError",
    "LlamaCppConnectionError",
    "TimeoutError",
    "CircuitBreakerError",
    # Models
    "Plan",
    "Task",
    "Capability",
    "ALL_CAPABILITIES",
    "RiskLevel",
    "TaskStatus",
    "Evidence",
    "PlanResult",
    "SensorEvent",
    "BrainConfig",
    "CellInfo",
    "RegionInfo",
    "BrainStats",
    # Schemas
    "PLAN_JSON_SCHEMA",
    "PLAN_RESPONSE_FORMAT",
    # Brain
    "ModelClient",
    "DeterministicStubModel",
    "LlamaCppClient",
    "ModelClientFactory",
    "Planner",
    "PlanValidator",
    "BrainOrchestrator",
    "ExecutionContext",
    # Security
    "PolicyGate",
    "PolicyDecision",
    "PolicyGateContext",
    # Cells
    "CellRegistry",
    "CellRegistryEntry",
    "AsyncCellRegistry",
    "ToolGateway",
    "ToolResult",
    # Hardware
    "ArduinoInterface",
    "ArduinoCellIntegration",
    "SensorAdapter",
    "PhoneBridge",
    "MDNSDiscovery",
    "DiscoveredService",
    "OrganismHardwareIntegration",
    "RegionSensorMap",
    "SensorRegionMapping",
    "create_default_region_sensor_map",
    # API
    "create_app",
]