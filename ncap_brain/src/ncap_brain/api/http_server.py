"""HTTP API Server for ncap_brain.

Endpoints:
- POST /v1/brain/chat    -> planeja e executa uma meta via orquestrador
- GET  /v1/brain/health  -> saude do modelo, hardware e celulas
- GET  /v1/brain/stats   -> estatisticas de execucao
- GET  /v1/brain/cells   -> celulas registradas
- GET  /v1/brain/regions -> mapeamentos regiao-sensor
- POST /v1/brain/approve -> decisao humana sobre acao critica pendente
- GET  /v1/brain/approvals -> aprovacoes pendentes + estatisticas
- GET  /metrics          -> Prometheus

Autenticacao: com NCAP_API_KEY definida (chaves separadas por virgula),
todos os endpoints exigem `Authorization: Bearer <chave>` ou
`X-API-Key: <chave>`; sem chave configurada, o servidor roda em modo dev
com aviso explicito.
"""

from __future__ import annotations

import os
import time
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field
from prometheus_client import Counter, Histogram, Gauge, generate_latest

from ncap_brain.brain.orchestrator import BrainOrchestrator
from ncap_brain.domain.models import BrainConfig
from ncap_brain.security.api_auth import ApiKeyAuth, load_api_keys_from_env

# Prometheus metrics
REQUEST_COUNT = Counter("ncap_brain_requests_total", "Total requests", ["method", "endpoint", "status"])
REQUEST_DURATION = Histogram("ncap_brain_request_duration_seconds", "Request duration")
ACTIVE_PLANS = Gauge("ncap_brain_active_plans", "Active plans")
MODEL_HEALTH = Gauge("ncap_brain_model_healthy", "Model health status")


class ChatRequest(BaseModel):
    goal: str = Field(..., min_length=1, max_length=1000)
    context: str = Field(default="", max_length=5000)
    session_id: str = Field(default="default", min_length=1, max_length=64)


class ChatResponse(BaseModel):
    plan_id: str
    success: bool
    summary: str
    evidence: list = []
    fallback_triggered: bool = False
    execution_time_ms: float
    plan: dict
    timestamp: str
    status: str = "executed"
    approval: Optional[dict] = None


class ApprovalDecisionRequest(BaseModel):
    approval_id: str = Field(..., min_length=1, max_length=64)
    decision: str = Field(..., pattern="^(approve|reject)$")
    decided_by: str = Field(default="operator", min_length=1, max_length=64)


class HealthResponse(BaseModel):
    status: str
    model_available: bool
    hardware: dict
    cells: dict
    stats: dict


async def _build_orchestrator(config: BrainConfig) -> BrainOrchestrator:
    """Build a fully wired orchestrator; hardware is optional and non-blocking."""
    from ncap_brain.brain.model_client import ModelClientFactory
    from ncap_brain.security.policy import PolicyGate
    from ncap_brain.cells.tools import ToolGateway
    from ncap_brain.cells.registry import CellRegistry

    model_client = await ModelClientFactory.create({
        "type": os.getenv("NCAP_MODEL_TYPE", "stub"),
        "llama_url": config.llama_url,
        "model": config.model_path or os.getenv("NCAP_MODEL_PATH"),
        "context_tokens": config.context_tokens,
        "max_tokens": config.max_output_tokens,
        "temperature": 0.2,
    })

    # Memoria episodica e opt-in: so persiste quando NCAP_EPISODIC_DB aponta
    # um caminho de banco (regra do projeto: nada de persistencia implicita).
    episodic_memory = None
    episodic_db = os.getenv("NCAP_EPISODIC_DB")
    if episodic_db:
        try:
            from ncap_brain.memory import EpisodicMemory

            episodic_memory = EpisodicMemory(episodic_db)
        except Exception as exc:
            print(f"Episodic memory disabled: {exc}")

    # Aprovacao humana: SEMPRE ativa no servidor — acoes criticas (ACTUATE_*)
    # param ate um ser humano decidir via POST /v1/brain/approve. Persistente
    # entre reinicios so quando NCAP_APPROVAL_DB aponta um caminho.
    approval_db = os.getenv("NCAP_APPROVAL_DB")
    try:
        from ncap_brain.security.approvals import HumanApprovalStore

        approval_store = HumanApprovalStore(approval_db or ":memory:")
    except Exception as exc:  # pragma: cover defensivo
        print(f"Approval store disabled: {exc}")
        approval_store = None

    # System-1 (Jev/Laya): opt-in via NCAP_JEV_MODEL_DIR / NCAP_JEV_URL.
    # Sem configuracao o cliente e None e o gate se comporta como antes.
    decision_client = None
    try:
        from ncap_brain.decision import build_jev_client_from_env

        decision_client = build_jev_client_from_env()
        if decision_client is not None:
            print(f"Jev/System-1 habilitado: {type(decision_client).__name__}")
    except Exception as exc:  # pragma: cover defensivo - nunca derruba o servidor
        print(f"Jev/System-1 desabilitado: {exc}")

    orchestrator = BrainOrchestrator(
        model_client=model_client,
        policy_gate=PolicyGate(decision_client=decision_client),
        tool_gateway=ToolGateway(),
        cell_registry=CellRegistry(),
        config={},
        episodic_memory=episodic_memory,
        approval_store=approval_store,
    )

    # Hardware: construir objetos e anexar sem abrir portas (connect() e explicito).
    # Qualquer falha nao pode impedir o servidor de subir.
    try:
        from ncap_brain.hardware import (
            ArduinoInterface,
            SensorAdapter,
            PhoneBridge,
        )

        port = os.getenv("NCAP_ARDUINO_PORT", config.arduino_port)
        baudrate = int(os.getenv("NCAP_ARDUINO_BAUDRATE", str(config.arduino_baudrate)))

        arduino_interface = ArduinoInterface(port=port, baudrate=baudrate)
        sensor_adapter = SensorAdapter(port=port, baudrate=baudrate)
        # Telefone como plataforma de telemetria real (modo ADB direto).
        # NCAP_ADB_PATH/NCAP_ADB_DEVICE permitem apontar o binario e o serial.
        phone_bridge = PhoneBridge(
            adb_device=os.getenv("NCAP_ADB_DEVICE") or None,
            adb_path=os.getenv("NCAP_ADB_PATH", "adb"),
        )

        organism_integration = None
        region_sensor_map = None
        try:
            from ncap_p0.organization.organism import (
                OrganismRegistryReplica,
                RegistryPolicy,
            )
            from ncap_p0.hardware.organism_integration import (
                OrganismHardwareIntegration,
            )
            from ncap_brain.hardware.region_sensor_map import (
                create_default_region_sensor_map,
            )

            organism = OrganismRegistryReplica(
                replica_id=os.getenv("NCAP_REPLICA_ID", "lab-replica-001"),
                organism_id=os.getenv("NCAP_ORGANISM_ID", "lab-organism"),
                policy=RegistryPolicy(),
            )
            organism_integration = OrganismHardwareIntegration(
                organism=organism,
                sensor_adapter=sensor_adapter,
                port=port,
                baudrate=baudrate,
            )
            region_sensor_map = create_default_region_sensor_map(organism)
        except Exception as exc:  # pragma: no cover - depende do core instalado
            print(f"Organism integration not available: {exc}")

        orchestrator.set_hardware(
            sensor_adapter=sensor_adapter,
            organism_integration=organism_integration,
            region_sensor_map=region_sensor_map,
            phone_bridge=phone_bridge,
            arduino_interface=arduino_interface,
        )
    except Exception as exc:  # pragma: no cover - hardware opcional
        print(f"Hardware initialization skipped: {exc}")

    return orchestrator


def create_app(
    config: Optional[BrainConfig] = None,
    orchestrator: Optional[BrainOrchestrator] = None,
    api_keys: Optional[list] = None,
) -> FastAPI:
    """Factory function to create the FastAPI app.

    ``orchestrator`` pode ser injetado para testes (evita hardware/LLM real).
    ``api_keys`` habilita autenticacao por chave (``None`` le ``NCAP_API_KEY``
    do ambiente, separadas por virgula; lista vazia explicita = dev aberto).
    """

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        cfg = config or BrainConfig()
        orch = orchestrator or await _build_orchestrator(cfg)
        orch.start()
        app.state.orchestrator = orch
        app.state.config = cfg
        yield
        orch.stop()

    app = FastAPI(
        title="NCAP Brain API",
        description="Central Brain API for NCAP distributed neural cell network",
        version="0.1.0",
        lifespan=lifespan,
    )

    # Autenticacao por chave de API: quando configurada, TODOS os endpoints
    # exigem Authorization: Bearer <chave> ou X-API-Key: <chave>.
    auth = ApiKeyAuth(api_keys if api_keys is not None else load_api_keys_from_env())
    app.state.api_auth = auth
    if auth.enabled:
        @app.middleware("http")
        async def require_api_key(request: Request, call_next):
            key = ApiKeyAuth.extract_key(request.headers)
            if not auth.is_valid(key):
                return JSONResponse(
                    status_code=401,
                    content={"detail": "Missing or invalid API key"},
                    headers={"WWW-Authenticate": "Bearer"},
                )
            return await call_next(request)
    else:
        print(
            "AVISO: API sem NCAP_API_KEY — autenticacao DESATIVADA "
            "(somente para desenvolvimento local)."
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
        start = time.time()
        response = await call_next(request)
        REQUEST_DURATION.observe(time.time() - start)
        REQUEST_COUNT.labels(
            method=request.method,
            endpoint=request.url.path,
            status=response.status_code,
        ).inc()
        return response

    @app.post("/v1/brain/chat", response_model=ChatResponse)
    async def chat(body: ChatRequest, request: Request):
        """Main chat endpoint - processes a goal through the brain orchestrator."""
        orch: BrainOrchestrator = request.app.state.orchestrator
        try:
            ACTIVE_PLANS.inc()
            result = await orch.chat(body.goal, body.context, session_id=body.session_id)
            return ChatResponse(**result)
        except Exception as exc:
            raise HTTPException(status_code=500, detail=str(exc))
        finally:
            ACTIVE_PLANS.dec()

    @app.get("/v1/brain/health", response_model=HealthResponse)
    async def health(request: Request):
        orch: BrainOrchestrator = request.app.state.orchestrator
        payload = await orch.health_check()
        MODEL_HEALTH.set(1 if payload.get("model_available") else 0)
        return HealthResponse(**payload)

    @app.get("/v1/brain/stats")
    async def stats(request: Request):
        orch: BrainOrchestrator = request.app.state.orchestrator
        return orch.get_stats()

    @app.get("/v1/brain/cells")
    async def list_cells(request: Request):
        orch: BrainOrchestrator = request.app.state.orchestrator
        return orch.cell_registry.get_stats()

    @app.get("/v1/brain/regions")
    async def list_regions(request: Request):
        orch: BrainOrchestrator = request.app.state.orchestrator
        if orch.region_sensor_map:
            return orch.region_sensor_map.get_stats()
        return {"regions": 0, "mappings": 0}

    @app.get("/v1/brain/jev")
    async def jev_status(request: Request):
        """Estado do System-1 (Jev/Laya): tipo de cliente e metricas."""
        orch: BrainOrchestrator = request.app.state.orchestrator
        client = getattr(orch.policy_gate, "decision_client", None)
        if client is None:
            return {"enabled": False, "client": None, "metrics": None}
        metrics = getattr(client, "metrics", None)
        return {
            "enabled": bool(getattr(client, "enabled", False)),
            "client": type(client).__name__,
            "model_dir": getattr(client, "model_dir", "") or None,
            "last_error": getattr(client, "last_error", None),
            "metrics": metrics.snapshot() if metrics is not None else None,
        }

    @app.get("/metrics")
    async def metrics():
        return Response(generate_latest(), media_type="text/plain")

    @app.post("/v1/brain/approve")
    async def approve(body: ApprovalDecisionRequest, request: Request):
        """Registra a decisao humana sobre uma acao critica pendente."""
        orch: BrainOrchestrator = request.app.state.orchestrator
        store = orch.approval_store
        if store is None:
            raise HTTPException(status_code=503, detail="Approval store not configured")
        try:
            approval = store.decide(
                body.approval_id,
                approved=body.decision == "approve",
                decided_by=body.decided_by,
            )
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc))
        return approval.to_dict()

    @app.get("/v1/brain/approvals")
    async def list_approvals(request: Request):
        """Lista aprovacoes pendentes (e estatisticas do armazenamento)."""
        orch: BrainOrchestrator = request.app.state.orchestrator
        store = orch.approval_store
        if store is None:
            raise HTTPException(status_code=503, detail="Approval store not configured")
        return {
            "pending": [a.to_dict() for a in store.pending()],
            "stats": store.stats(),
        }

    @app.exception_handler(Exception)
    async def global_exception_handler(request: Request, exc: Exception):
        return JSONResponse(
            status_code=500,
            content={"detail": f"Internal server error: {str(exc)}"},
        )

    return app


# App padrao para `uvicorn ncap_brain.api.http_server:app`.
app = create_app()
