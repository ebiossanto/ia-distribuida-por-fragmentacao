"""JSON Schema for NCAP Brain Plans."""

PLAN_JSON_SCHEMA = {
    "$schema": "http://json-schema.org/draft/2020-12/schema#",
    "$id": "https://ncap.example.com/schemas/brain-plan-v1.json",
    "title": "NCAP Brain Plan",
    "type": "object",
    "required": ["goal", "risk", "tasks", "success_condition", "fallback"],
    "additionalProperties": False,
    "properties": {
        "goal": {
            "type": "string",
            "minLength": 1,
            "maxLength": 500,
            "description": "Human-readable description of the goal"
        },
        "risk": {
            "type": "string",
            "enum": ["LOW", "MEDIUM", "HIGH", "CRITICAL"],
            "description": "Risk level of the plan"
        },
        "tasks": {
            "type": "array",
            "minItems": 1,
            "maxItems": 7,
            "items": {
                "type": "object",
                "required": [
                    "task_id",
                    "capability",
                    "target_scope",
                    "arguments",
                    "timeout_ms",
                    "requires_approval"
                ],
                "additionalProperties": False,
                "properties": {
                    "task_id": {
                        "type": "string",
                        "pattern": "^[a-z]+-\\d+$",
                        "description": "Unique task identifier (e.g., temp-1, sensor-2)"
                    },
                    "capability": {
                        "type": "string",
                        "enum": [
                            "READ_TEMPERATURE",
                            "READ_HUMIDITY",
                            "READ_LIGHT",
                            "READ_PRESSURE",
                            "READ_PROXIMITY",
                            "READ_MOTION",
                            "READ_SYSTEM_STATUS",
                            "ACTUATE_RELAY",
                            "ACTUATE_LED"
                        ],
                        "description": "Capability required for this task"
                    },
                    "target_scope": {
                        "type": "string",
                        "default": "laboratory",
                        "description": "Target scope for the task"
                    },
                    "arguments": {
                        "type": "object",
                        "default": {},
                        "description": "Arguments for the capability"
                    },
                    "timeout_ms": {
                        "type": "integer",
                        "minimum": 100,
                        "maximum": 30000,
                        "default": 3000,
                        "description": "Timeout in milliseconds"
                    },
                    "requires_approval": {
                        "type": "boolean",
                        "default": False,
                        "description": "Whether this task requires human approval"
                    },
                    "assigned_cell": {
                        "type": ["string", "null"],
                        "description": "Assigned cell ID"
                    },
                    "error": {
                        "type": ["string", "null"],
                        "description": "Error message if task failed"
                    },
                    "evidence": {
                        "type": ["object", "null"],
                        "description": "Evidence collected for this task"
                    },
                    "status": {
                        "type": "string",
                        "enum": ["PENDING", "RUNNING", "COMPLETED", "FAILED", "APPROVAL_PENDING", "REJECTED"],
                        "description": "Task status"
                    }
                }
            }
        },
        "success_condition": {
            "type": "string",
            "minLength": 1,
            "description": "Condition for plan success"
        },
        "fallback": {
            "type": "string",
            "minLength": 1,
            "description": "Fallback action if plan fails"
        }
    }
}


CAPABILITY_SCHEMA = {
    "type": "object",
    "properties": {
        "capability": {"type": "string"},
        "description": {"type": "string"},
        "input_schema": {"type": "object"},
        "output_schema": {"type": "object"},
        "requires_approval": {"type": "boolean"},
        "timeout_ms": {"type": "integer", "minimum": 100},
    },
    "required": ["capability", "description", "input_schema", "output_schema", "requires_approval", "timeout_ms"],
}


PLAN_RESPONSE_FORMAT = {
    "type": "json_schema",
    "json_schema": {
        "name": "ncap_brain_plan",
        "strict": True,
        "schema": PLAN_JSON_SCHEMA
    }
}