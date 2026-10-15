"""HTTP API Server for ncap_brain."""

from __future__ import annotations

import os
from contextlib import asynccontextmanager
from typing import Any, Dict, Optional

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from prometheus_client import Counter, Histogram, Gauge, generate_latest
from fastapi.responses import Response

from ncap_brain.brain.orchestrator import BrainOrchestrator
from ncap_brain.domain.models import BrainConfig
from ncap_brain.brain.model_client import ModelClientFactory

# Prometheus metrics
REQUEST_COUNT = Counter("ncap_brain_requests_total", "Total requests", ["method", "endpoint", "status"])
REQUEST_DURATION = Histogram("ncap_brain_request_duration_seconds", "Request duration")
ACTIVE_PLANS = Gauge("ncap_brain_active_plans", "Active plans")
MODEL_HEALTH = Gauge("ncap_brain_model_healthy", "Model health status")


class ChatRequest(BaseModel):
    goal: str = Field(..., min_length=1, max_length=1000)
    context: str = Field(default="", max_length=5000)


class ChatResponse(BaseModel):
    plan_id: str
    success: bool
    summary: str
    evidence: list = []
    fallback_triggered: bool = False
    execution_time_ms: float
    plan: dict
    timestamp: str


class HealthResponse(BaseModel):
    status: str
    model_available: bool
    hardware: dict
    cells: dict
    stats: dict


class MetricsResponse(BaseModel):
    metrics: str


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    config = BrainConfig()
    model_config = {
        "type": os.getenv("NCAP_MODEL_TYPE", "stub"),
        "llama_url": config.llama_url,
        "model": os.getenv("NCAP_MODEL_PATH"),
        "context_tokens": config.context_tokens,
        "max_tokens": config.max_output_tokens,
        "temperature": 0.2,
    }

    model_client = await ModelClientFactory.create(model_config)

    # Initialize hardware components
    from ncap_brain.hardware import (
        ArduinoInterface,
        ArduinoCellIntegration,
        SensorAdapter,
        OrganismHardwareIntegration,
        PhoneBridge,
        MDNSDiscovery,
        RegionSensorMap,
    )

    # Initialize hardware (will use simulated if not available)
    arduino_interface = ArduinoInterface(port="COM4", baudrate=9600)
    sensor_adapter = SensorAdapter(port="COM4", baudrate=9600)
    arduino_integration = ArduinoCellIntegration(port="COM4", baudrate=9600)

    # Try to create organism integration
    organism_integration = None
    try:
        from ncap_p0.organization.organism import OrganismRegistryReplica, RegistryPolicy
        from ncap_p0.hardware.organism_integration import OrganismHardwareIntegration

        organism = OrganismRegistryReplica(
            replica_id="lab-replica-001",
            organism_id="lab-organism",
            policy=RegistryPolicy(),
        )
        sensor_adapter = SensorAdapter(port="COM4", baudrate=9600)
        organism_integration = OrganismHardwareIntegration(
            organism=organism,
            sensor_adapter=sensor_adapter,
            port="COM4",
            baudrate=9600,
        )
    except Exception as e:
        print(f"Organism integration not available: {e}")

    # Create core components
    from ncap_brain.brain.model_client import ModelClientFactory
    from ncap_brain.brain.planner import Planner
    from ncap_brain.security.policy import PolicyGate
    from ncap_brain.cells.tools import ToolGateway
    from ncap_brain.cells.registry import CellRegistry
    from ncap_brain.brain.orchestrator import BrainOrchestrator
    from ncap_brain.hardware import PhoneBridge, MDNSDiscovery

    model_client = await ModelClientFactory.create({"type": "stub"})  # Use stub for now
    policy_gate = PolicyGate()
    tool_gateway = ToolGateway()
    cell_registry = CellRegistry()

    orchestrator = BrainOrchestrator(
        model_client=model_client,
        policy_gate=policy_gate,
        tool_gateway=tool_gateway,
        cell_registry=cell_registry,
        config={},
    )

    # Attach hardware
    orchestrator.sensor_adapter = sensor_adapter
    orchestrator.organism_integration = organism_integration
    orchestrator.start()

    app.state.orchestrator = orchestrator
    app.state.config = config

    yield

    # Shutdown
    orchestrator.stop()


app = FastAPI(
    title="NCAP Brain API",
    description="Central Brain API for NCAP distributed neural cell network",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def add_metrics(request: Request, call_next):
    REQUEST_COUNT.labels(method=request.method, endpoint=request.url.path, status="pending").inc()
    start_time = time.time()
    response = await call_next(request)
    duration = time.time() - start_time
    REQUEST_DURATION.observe(duration)
    REQUEST_COUNT.labels(
        method=request.method,
        endpoint=request.url.path,
        status=response.status_code
    ).inc()
    return response


@app.post("/v1/brain/chat", response_model=ChatResponse)
async def chat(request: ChatRequest):
    """Main chat endpoint - processes a goal through the brain orchestrator."""
    orchestrator: BrainOrchestrator = request.app.state.orchestrator

    try:
        result = await orchestrator.chat(request.goal, request.context)
        return ChatResponse(**result)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/v1/brain/health", response_model=HealthResponse)
async def health(request: Request):
    orchestrator: BrainOrchestrator = request.app.state.orchestrator
    health = await orchestrator.health_check()
    return HealthResponse(**health)


@app.get("/v1/brain/stats")
async def stats(request: Request):
    orchestrator: BrainOrchestrator = request.app.state.orchestrator
    return orchestrator.get_stats()


@app.get("/v1/brain/cells")
async def list_cells(request: Request):
    orchestrator: BrainOrchestrator = request.app.state.orchestrator
    return orchestrator.cell_registry.get_stats()


@app.get("/v1/brain/regions")
async def list_regions(request: Request):
    orchestrator: BrainOrchestrator = request.app.state.orchestrator
    if hasattr(orchestrator, 'region_sensor_map') and orchestrator.region_sensor_map:
        return orchestrator.region_sensor_map.get_stats()
    return {"regions": 0, "mappings": 0}


@app.get("/metrics")
async def metrics():
    return Response(generate_latest(), media_type="text/plain")


@app.post("/v1/brain/approve/{plan_id}/{task_id}")
async def approve_task(plan_id: str, task_id: str, approved: bool = True):
    """Approve or reject a task requiring approval."""
    # In a real implementation, this would update the orchestrator's approval state
    return {"plan_id": plan_id, "task_id": task_id, "approved": approved}


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    return JSONResponse(
        status_code=500,
        content={"detail": f"Internal server error: {str(exc)}"},
    )


def create_app(config: Optional[BrainConfig] = None) -> FastAPI:
    """Factory function to create the FastAPI app (for testing)."""
    return app