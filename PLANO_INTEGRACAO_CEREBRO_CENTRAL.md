# Plano de Integração do Cérebro Central (Central Brain) no NCAP

## Visão Geral

Este documento descreve a integração do **Cérebro Central** (Central Brain) como uma nova linha de desenvolvimento no projeto NCAP. O Cérebro Central atua como **coordenador cognitivo** - uma LLM pequena (0.6B-1.7B parâmetros, Q4_K_M, llama.cpp) que:
- Interpreta solicitações do usuário
- Produz planos JSON estruturados
- Coordena células via NCAP Policy Gate
- Sintetiza resultados em respostas compreensíveis

## Arquitetura Alvo

```
Usuário/Smartphone
    ↓
Brain API (HTTP)
    ↓
Pequena LLM Local (llama.cpp)
    ↓
Plano JSON Estruturado
    ↓
NCAP Policy Gate (validação + autorização)
    ↓
Cell Scheduler (seleção + despacho)
    ↓
Células Reconhecidas (hardware/organismo)
    ↓
Resultados + Evidências (SHA-256)
    ↓
Verificação Determinística
    ↓
Síntese LLM
    ↓
Resposta Final
```

**Princípio:** A LLM propõe → NCAP autoriza → Célula executa → Verificador confirma → LLM explica

## Componentes Necessários

### 1. Módulo `ncap_brain` (novo pacote)

```
ncap_brain/
├── pyproject.toml
├── README.md
├── config/
│   └── brain.example.env
├── docs/
│   └── diagrams/
│       ├── context.mmd
│       ├── components.mmd
│       └── sequence.mmd
├── scripts/
│   └── run_tests.sh
├── src/
│   └── ncap_brain/
│       ├── api/
│       │   └── http_server.py
│       ├── brain/
│       │   ├── model_client.py      # LlamaCppClient + DeterministicStubModel
│       │   ├── orchestrator.py      # BrainOrchestrator
│       │   └── planner.py           # Planner (JSON Schema + validation)
│       ├── cells/
│       │   ├── registry.py          # CellRegistry (integra com hardware)
│       │   └── tools.py             # ToolGateway (READ_TEMPERATURE, etc.)
│       ├── domain/
│       │   ├── errors.py
│       │   └── models.py            # Plan, Task, Evidence, etc.
│       ├── infrastructure/
│       │   └── database.py          # SQLite + WAL
│       ├── observability/
│       │   └── metrics.py           # Prometheus metrics
│       ├── security/
│       │   └── policy.py            # PolicyGate (NCAP integration)
│       └── main.py                  # Entry point
├── tests/
│   └── test_brain.py
├── config/
│   └── brain.example.env
└── README.md
```

### 2. Integração com Sistema Existente

| Componente Existente | Integração Necessária |
|---------------------|----------------------|
| `ncap_p0.hardware.ArduinoInterface` | Tool `READ_TEMPERATURE` via `ToolGateway` |
| `ncap_p0.hardware.SensorAdapter` | Sensor events → Brain evidence |
| `ncap_p0.hardware.OrganismHardwareIntegration` | Brain → Organism events |
| `ncap_p0.hardware.RegionSensorMap` | Sensor → Region health → Brain alerts |
| `ncap_p0.organization.organism.OrganismRegistryReplica` | Brain queries organism state |
| `ncap_p0.organization.persistence.SQLiteOrganismStore` | Brain persistence |
| `ncap_p0.organization.organism.OrganismRegistryReplica` | Brain queries regions/cells |
| `ncap_p0.organization.membership.MembershipPolicy` | Policy Gate authorization |
| `ncap_p0.organization.governance.GovernanceEngine` | Governance integration |
| `ncap_p0.organization.evidence.PersistentEvidenceRegistry` | Evidence storage |
| `ncap_p0.channels` | Transport for brain-cell communication |

## Fases de Desenvolvimento

### Fase 1: Fundação (Semana 1-2) — ✅ concluída em 15/10/2026
- [x] Criar estrutura do pacote `ncap_brain`
- [x] Implementar `DeterministicStubModel` (desenvolvimento sem LLM real)
- [x] Implementar `LlamaCppClient` (HTTP client para llama.cpp)
- [x] JSON Schema para planos NCAP
- [x] Testes unitários básicos

### Fase 2: Planner + Policy Gate (Semana 3-4) — ✅ concluída em 15/10/2026
- [x] `Planner` com saída JSON Schema
- [x] Validação sintática (grammar/JSON Schema)
- [x] Validação semântica (capabilities, args, risk)
- [x] `PolicyGate` integração com `GovernanceEngine` (proposta `BRAIN_ACTUATE`
      com quorum da política; reuso da ação pendente entre avaliações)
- [ ] Aprovação humana para ações críticas (stub; persistência na Fase 6)

### Fase 3: Orchestrator + Cell Integration (Semana 5-6) — ✅ concluída (stub/hardware local)
- [x] `BrainOrchestrator` loop completo
- [x] `CellRegistry` integração com `ncap_p0.hardware` (objetos herdados da E1)
- [x] `ToolGateway` para `READ_TEMPERATURE`, `READ_SYSTEM_STATUS`
- [x] Evidence collection (SHA-256)
- [x] Verificação determinística

### Fase 4: API + Observabilidade (Semana 7-8) — ✅ maior parte concluída
- [x] HTTP Server (FastAPI/uvicorn)
- [x] Endpoints: `/v1/brain/chat`, `/v1/brain/health`, `/metrics`
- [x] Prometheus metrics
- [x] Liveness (`/v1/brain/health`)
- [ ] Logging estruturado
- [ ] Readiness probe distinto do liveness

### Fase 5: Memory + RAG (Semana 9-10) — parcialmente concluída
- [x] Memória operacional (curto prazo) — `memory/operational.py`, sessão por
  `session_id` (15/10/2026)
- [x] Memória episódica (SQLite) — `memory/episodic.py`, opt-in via
  `NCAP_EPISODIC_DB`; digests SHA-256 das evidências por episódio (15/10/2026)
- [ ] Memória semântica (RAG local - opcional)
- [ ] Recuperação após reinício

### Fase 6: Segurança + Produção (Semana 11-12) — em andamento
- [ ] Sandbox de execução
- [ ] Autenticação API
- [x] Aprovação humana persistente — `security/approvals.py`
  (`HumanApprovalStore`, one-shot por fingerprint; servidor sempre ativa;
  `NCAP_APPROVAL_DB` para persistir) + `POST /v1/brain/approve` — 15/10/2026
- [ ] Circuit breaker
- [ ] Rate limiting
- [ ] Benchmark real no i5-3470

### Fase 7: Integração Hardware Real (Semana 13-14) — em andamento
- [x] Firmware de célula real enviado à placa (`ncap_cell.ino`, build
  somente-placa: LED pin 13 + telemetria; sem sensores externos — respostas
  honestas `ok:false`) — 15/10/2026
- [x] Phone Bridge (ADB) integration — modo ADB direto (bateria/uptime/tela
  reais do Motorola; sem app companion) — 15/10/2026
- [ ] MQTT broker real
- [ ] ESP32 real integration
- [ ] mDNS/DNS-SD discovery real

### Fase 8: Documentação + Benchmark (Semana 15-16)
- [ ] Benchmark real no i5-3470 (8GB)
- [ ] Modelo vencedor: Qwen3 0.6B/1.7B Q4_K_M
- [ ] Configuração final: `NCAP_MODEL_PATH`, `NCAP_LLAMA_URL`, etc.
- [ ] Relatório final
- [ ] Documentação de deploy

## Modelo de Dados (Domain Models)

```python
# domain/models.py
class Plan(BaseModel):
    goal: str
    risk: Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"]
    tasks: List[Task]
    success_condition: str
    fallback: str

class Task(BaseModel):
    task_id: str
    capability: str
    target_scope: str
    arguments: Dict[str, Any]
    timeout_ms: int
    requires_approval: bool

class Evidence(BaseModel):
    task_id: str
    capability: str
    output: Any
    digest: str  # SHA-256
    timestamp: datetime

class PlanResult(BaseModel):
    plan: Plan
    evidence: List[Evidence]
    success: bool
    summary: str
    fallback_triggered: bool
```

## JSON Schema para Planos NCAP

```json
{
  "$schema": "http://json-schema.org/draft/2020-12/schema#",
  "title": "NCAP Brain Plan",
  "type": "object",
  "required": ["goal", "risk", "tasks", "success_condition", "fallback"],
  "properties": {
    "goal": {"type": "string", "minLength": 1, "maxLength": 500},
    "risk": {"type": "string", "enum": ["LOW", "MEDIUM", "HIGH", "CRITICAL"]},
    "tasks": {
      "type": "array",
      "minItems": 1,
      "maxItems": 7,
      "items": {
        "type": "object",
        "required": ["task_id", "capability", "target_scope", "arguments", "timeout_ms", "requires_approval"],
        "properties": {
          "task_id": {"type": "string", "pattern": "^[a-z]+-\\d+$"},
          "capability": {"type": "string", "enum": ["READ_TEMPERATURE", "READ_SYSTEM_STATUS", "READ_HUMIDITY", "READ_LIGHT", "ACTUATE_RELAY", "ACTUATE_LED"]},
          "target_scope": {"type": "string"},
          "arguments": {"type": "object"},
          "timeout_ms": {"type": "integer", "minimum": 100, "maximum": 30000},
          "requires_approval": {"type": "boolean"}
        }
      }
    },
    "success_condition": {"type": "string", "minLength": 1},
    "fallback": {"type": "string", "minLength": 1}
  }
}
```

## Configuração (brain.example.env)

```env
# LLM Configuration
NCAP_MODEL_PATH=/opt/ncap/models/qwen3-1.7b-q4_k_m.gguf
NCAP_LLAMA_URL=http://127.0.0.1:8080
NCAP_CONTEXT_TOKENS=2048
NCAP_THREADS=3
NCAP_MAX_OUTPUT_TOKENS=384
NCAP_PARALLEL_REQUESTS=1
NCAP_GPU_LAYERS=0

# Brain Configuration
NCAP_BRAIN_HOST=127.0.0.1
NCAP_BRAIN_PORT=8090
NCAP_CONTEXT_TOKENS=2048
NCAP_MAX_OUTPUT_TOKENS=384
NCAP_PARALLEL_REQUESTS=1

# Policy
NCAP_APPROVAL_REQUIRED=true
NCAP_MAX_TASKS_PER_PLAN=7
NCAP_DEFAULT_TIMEOUT_MS=3000

# Database
NCAP_DB_PATH=/data/ncap_brain.sqlite3
NCAP_DB_WAL=true

# Hardware
NCAP_ARDUINO_PORT=COM4
NCAP_ARDUINO_BAUDRATE=9600

# Observability
NCAP_METRICS_ENABLED=true
NCAP_LOG_LEVEL=INFO

# Security
NCAP_API_KEY=  # optional
NCAP_POLICY_STRICT=true
```

## Critérios de Aceite do Cérebro Central

### Obrigatórios
- ✅ JSON sintaticamente válido: 100% (via grammar/JSON Schema)
- ✅ Planos semanticamente válidos: ≥ 95%
- ✅ Capabilities inexistentes aceitas: 0
- ✅ Ações críticas sem aprovação: 0
- ✅ Encerramentos por falta de memória: 0
- ✅ Uso total de RAM: < 7 GB
- ✅ Servidor restrito a 127.0.0.1
- ✅ Estabilidade: 30 min sem degradação grave

### Benchmark Alvo (i5-3470, 8GB)
- Carregamento modelo: < 10s
- Primeiro token: < 10s
- Plano simples completo: < 30s
- RAM total: < 7 GB
- 100 casos de planejamento: ≥ 95% corretos
- 30 min execução contínua sem degradação
- 10 reinicializações do runtime sem falhas

## Riscos e Mitigações

| Risco | Probabilidade | Impacto | Mitigação |
|-------|--------------|---------|-----------|
| Modelo não carrega (OOM) | Alta | Crítico | Testar carregamento isolado; fallback para stub |
| JSON inválido | Média | Alto | Grammar/JSON Schema + validação semântica |
| LLM inventa ferramentas | Média | Crítico | Validação semântica no Planner + Policy Gate |
| Lenta demais (>30s) | Média | Alto | Benchmark; otimizar threads/context; fallback stub |
| Memória > 7GB | Baixa | Crítico | Monitoramento; swap monitoring; fallback |
| LLM trava | Baixa | Alto | Timeout; circuit breaker; fallback para stub |

## Próximos Passos Imediatos

1. **Criar estrutura `ncap_brain/`** no repositório
2. **Implementar `DeterministicStubModel`** para desenvolvimento sem LLM
3. **Implementar `LlamaCppClient`** com HTTP + JSON Schema
3. **Criar JSON Schema** para planos NCAP
4. **Implementar `Planner`** com validação sintática/semântica
5. **Integrar `PolicyGate`** com `GovernanceEngine` existente
6. **Criar `ToolGateway`** integrando `SensorAdapter`/`ArduinoInterface`
7. **Criar `BrainOrchestrator`** loop completo
8. **Criar `CellRegistry`** integrando `ncap_p0.hardware`
8. **Testes end-to-end** com modelo determinístico
9. **API HTTP** com FastAPI
10. **Push para GitHub** a cada commit

## Integração com Repositório Existente

O `ncap_brain` será um **pacote separado** no mesmo repositório, importando `ncap_p0` como dependência:

```
ia-distribuida-por-fragmentacao/
├── ncap_p0/           # existente (core NCAP)
├── ncap_brain/        # NOVO - Cérebro Central
├── tests/             # testes unificados
├── pyproject.toml     # workspace
└── README.md
```

No `pyproject.toml` do workspace:
```toml
[tool.uv.workspace]
members = ["ncap_p0", "ncap_brain"]
```

---

**Próximo passo:** Criar a estrutura `ncap_brain/` e implementar o `DeterministicStubModel` + `LlamaCppClient` + JSON Schema.