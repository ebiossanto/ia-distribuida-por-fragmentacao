"""Domain errors for ncap_brain."""

from __future__ import annotations


class BrainError(Exception):
    """Base exception for ncap_brain errors."""
    pass


class ModelError(BrainError):
    """Errors related to LLM model operations."""
    pass


class ModelLoadError(ModelError):
    """Failed to load model."""
    pass


class ModelInferenceError(ModelError):
    """Failed during model inference."""
    pass


class ValidationError(BrainError):
    """Validation errors."""
    pass


class PlanValidationError(ValidationError):
    """Plan validation failed."""
    pass


class PlanSyntaxError(PlanValidationError):
    """Plan JSON syntax error."""
    pass


class PlanSemanticError(PlanValidationError):
    """Plan semantic error (invalid capability, args, etc.)."""
    pass


class SecurityError(BrainError):
    """Security-related errors."""
    pass


class UnauthorizedActionError(SecurityError):
    """Action not authorized by policy."""
    pass


class CapabilityNotFoundError(SecurityError):
    """Capability not found in registry."""
    pass


class ApprovalRequiredError(SecurityError):
    """Action requires human approval."""
    pass


class CellError(BrainError):
    """Cell-related errors."""
    pass


class CellNotFoundError(CellError):
    """Cell not found in registry."""
    pass


class CellUnhealthyError(CellError):
    """Cell is unhealthy or unavailable."""
    pass


class EvidenceError(BrainError):
    """Evidence-related errors."""
    pass


class EvidenceVerificationError(EvidenceError):
    """Evidence verification failed."""
    pass


class DatabaseError(BrainError):
    """Database-related errors."""
    pass


class ConfigurationError(BrainError):
    """Configuration errors."""
    pass


class ModelNotConfiguredError(ConfigurationError):
    """Model not configured."""
    pass


class LlamaCppConnectionError(ModelError):
    """Failed to connect to llama.cpp server."""
    pass


class TimeoutError(BrainError):
    """Operation timeout."""
    pass


class CircuitBreakerError(BrainError):
    """Circuit breaker open."""
    pass


class ToolExecutionError(BrainError):
    """Tool execution error."""
    pass


class PlanExecutionError(BrainError):
    """Plan execution error."""
    pass