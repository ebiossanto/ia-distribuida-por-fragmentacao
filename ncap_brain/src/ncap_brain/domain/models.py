"""Domain models for ncap_brain."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field, field_validator
from uuid import uuid4


class RiskLevel(str, Enum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class TaskStatus(str, Enum):
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    APPROVAL_PENDING = "APPROVAL_PENDING"
    REJECTED = "REJECTED"


class Capability(str, Enum):
    READ_TEMPERATURE = "READ_TEMPERATURE"
    READ_HUMIDITY = "READ_HUMIDITY"
    READ_LIGHT = "READ_LIGHT"
    READ_PRESSURE = "READ_PRESSURE"
    READ_PROXIMITY = "READ_PROXIMITY"
    READ_MOTION = "READ_MOTION"
    READ_SYSTEM_STATUS = "READ_SYSTEM_STATUS"
    ACTUATE_RELAY = "ACTUATE_RELAY"
    ACTUATE_LED = "ACTUATE_LED"


ALL_CAPABILITIES = {c.value for c in Capability}


class Task(BaseModel):
    task_id: str = Field(pattern=r"^[a-z]+-\d+$")
    capability: str
    target_scope: str = "laboratory"
    arguments: Dict[str, Any] = Field(default_factory=dict)
    timeout_ms: int = Field(default=3000, ge=100, le=30000)
    requires_approval: bool = False
    status: TaskStatus = TaskStatus.PENDING
    assigned_cell: Optional[str] = None
    evidence: Optional[Dict[str, Any]] = None
    error: Optional[str] = None

    @field_validator("capability")
    @classmethod
    def validate_capability(cls, v: str) -> str:
        if v not in ALL_CAPABILITIES:
            raise ValueError(f"Unknown capability: {v}. Available: {sorted(ALL_CAPABILITIES)}")
        return v


class Plan(BaseModel):
    goal: str = Field(min_length=1, max_length=500)
    risk: RiskLevel
    tasks: List[Task] = Field(min_length=1, max_length=7)
    success_condition: str = Field(min_length=1)
    fallback: str = Field(min_length=1)

    def get_task(self, task_id: str) -> Optional[Task]:
        for task in self.tasks:
            if task.task_id == task_id:
                return task
        return None


class Evidence(BaseModel):
    task_id: str
    capability: str
    output: Any
    digest: str
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    cell_id: Optional[str] = None


class PlanResult(BaseModel):
    plan: Plan
    evidence: List[Evidence] = Field(default_factory=list)
    success: bool
    summary: str
    fallback_triggered: bool = False
    execution_time_ms: float = 0.0


class SensorEvent(BaseModel):
    sensor_id: str
    value: float
    unit: str
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    frame: int = 0
    status: str = "ok"
    region_ids: List[str] = Field(default_factory=list)


class BrainConfig(BaseModel):
    model_path: Optional[str] = None
    llama_url: str = "http://127.0.0.1:8080"
    context_tokens: int = 2048
    threads: int = 3
    max_output_tokens: int = 384
    parallel_requests: int = 1
    gpu_layers: int = 0
    host: str = "127.0.0.1"
    port: int = 8090
    context_tokens: int = 2048
    max_output_tokens: int = 384
    parallel_requests: int = 1
    approval_required: bool = True
    max_tasks_per_plan: int = 7
    default_timeout_ms: int = 3000
    db_path: str = "/data/ncap_brain.sqlite3"
    db_wal: bool = True
    arduino_port: str = "COM4"
    arduino_baudrate: int = 9600
    metrics_enabled: bool = True
    log_level: str = "INFO"
    api_key: Optional[str] = None
    policy_strict: bool = True

    class Config:
        env_prefix = "NCAP_"


class CellInfo(BaseModel):
    cell_id: str
    capabilities: List[str]
    region_ids: List[str] = Field(default_factory=list)
    health: str = "healthy"
    last_seen: datetime = Field(default_factory=datetime.utcnow)
    metadata: Dict[str, Any] = Field(default_factory=dict)


class RegionInfo(BaseModel):
    region_id: str
    sensor_ids: List[str] = Field(default_factory=list)
    cell_ids: List[str] = Field(default_factory=list)
    health: str = "healthy"
    last_evaluation: Optional[datetime] = None


class BrainStats(BaseModel):
    uptime_seconds: float
    plans_executed: int
    plans_succeeded: int
    plans_failed: int
    total_evidence_collected: int
    average_execution_time_ms: float
    memory_usage_mb: float
    active_cells: int
    active_regions: int