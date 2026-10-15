# NCAP Brain - Central Cognitive Coordinator

The **NCAP Brain** is the cognitive coordinator for the NCAP (Neural Cell Awareness Protocol) distributed neural cell network. It acts as a small local LLM (0.6B-1.7B parameters, Q4_K_M, llama.cpp) that serves as the "cerebral cortex" for the distributed neural cell organism.

## Architecture

```
User/Smartphone
    ↓
Brain API (HTTP/JSON)
    ↓
Pequena LLM Local (llama.cpp)
    ↓
Plano JSON Estruturado (NCAP Plan Schema)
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

## Components

| Módulo | Descrição |
|--------|-----------|
| `ncap_brain.brain.model_client` | Cliente LLM (LlamaCppClient + DeterministicStubModel) |
| `ncap_brain.brain.planner` | Planner com validação JSON Schema + semântica |
| `ncap_brain.brain.orchestrator` | Orquestrador principal (BrainOrchestrator) |
| `ncap_brain.cells.registry` | Registro de células (descoberta, health, capacidades) |
| `ncap_brain.cells.tools` | ToolGateway (executa capabilities via hardware/organismo) |
| `ncap_brain.hardware.sensor_adapter` | Leitura serial Arduino (COM4 @ 9600) |
| `ncap_brain.hardware.arduino_interface` | Interface serial Arduino (JSON/linha) |
| `ncap_brain.hardware.phone_bridge` | PhoneBridge (ADB ↔ Serial) |
| `ncap_brain.hardware.discovery` | MDNSDiscovery (mDNS/DNS-SD mock) |
| `ncap_brain.hardware.organism_integration` | SensorAdapter → OrganismRegistryReplica |
| `ncap_brain.hardware.region_sensor_map` | Sensor → Region health mapping |
| `ncap_brain.hardware.organism_integration` | SensorAdapter → OrganismRegistryReplica |
| `ncap_brain.security.policy` | PolicyGate (integra GovernanceEngine NCAP) |
| `ncap_brain.api.http_server` | FastAPI server com métricas Prometheus |

## Capabilities Suportadas

| Capability | Descrição | Argumentos | Aprovação |
|------------|-----------|------------|-----------|
| `READ_TEMPERATURE` | Ler temperatura | `{}` | Não |
| `READ_HUMIDITY` | Ler umidade | `{}` | Não |
| `READ_LIGHT` | Ler luminosidade | `{}` | Não |
| `READ_PRESSURE` | Ler pressão | `{}` | Não |
| `READ_PROXIMITY` | Ler proximidade | `{}` | Não |
| `READ_MOTION` | Ler movimento | `{}` | Não |
| `READ_SYSTEM_STATUS` | Status do sistema | `{}` | Não |
| `ACTUATE_RELAY` | Acionar relé | `{"state": "on\|off"}` | **Sim** |
| `ACTUATE_LED` | Acionar LED | `{"state": "on\|off", "color": "rgb"}` | **Sim** |

## JSON Schema do Plano

```json
{
  "goal": "verificar temperatura e status do sistema",
  "risk": "LOW",
  "tasks": [
    {
      "task_id": "temp-1",
      "capability": "READ_TEMPERATURE",
      "target_scope": "laboratory",
      "arguments": {},
      "timeout_ms": 3000,
      "requires_approval": false
    },
    {
      "task_id": "sys-1",
      "capability": "READ_SYSTEM_STATUS",
      "target_scope": "local",
      "arguments": {},
      "timeout_ms": 3000,
      "requires_approval": false
    }
  ],
  "success_condition": "obter leitura de temperatura e status do sistema",
  "fallback": "informar quais dados estão indisponíveis"
}
```

## Instalação

```bash
cd ncap_brain
python -m venv .venv
. .venv/bin/activate
pip install -e .[dev,llama]
cp config/brain.example.env .env
# Edite .env conforme necessário
```

## Execução

```bash
# Modo desenvolvimento (stub model)
ncap-brain --host 127.0.0.1 --port 8090

# Com modelo real
NCAP_MODEL_TYPE=llama_cpp ncap-brain --host 127.0.0.1 --port 8090
```

## Uso da API

```bash
# Chat
curl -X POST http://127.0.0.1:8090/v1/brain/chat \
  -H "Content-Type: application/json" \
  -d '{"goal": "verifique a temperatura e status do computador", "context": ""}'

# Health check
curl http://127.0.0.1:8090/v1/brain/health

# Métricas Prometheus
curl http://127.0.0.1:8090/metrics

# Stats
curl http://127.0.0.1:8090/v1/brain/stats
```

## Exemplo de Resposta

```json
{
  "plan_id": "plan-1792016295123",
  "success": true,
  "summary": "Temperatura: 24.5°C, Sistema: CPU 15%, Memória 45%",
  "evidence": [
    {"sensor_id": "sensor_temp", "value": 24.5, "unit": "C", "frame": 1},
    {"sensor_id": "sensor_sys", "value": "CPU 15%, Mem 45%", "unit": "", "frame": 2}
  ],
  "fallback_triggered": false,
  "execution_time_ms": 1250.5,
  "plan": {...},
  "timestamp": "2026-10-14T20:30:00Z"
}
```

## Hardware Suportado

- **Arduino Uno/ESP32**: Via serial (COM4 @ 9600 baud)
- **ESP32**: MQTT + sensor integration
- **Smartphone**: ADB bridge (PhoneBridge)
- **Descoberta LAN**: mDNS/DNS-SD (`_ncap-hardware._tcp.local`)

## Segurança

- Bind HTTP apenas em 127.0.0.1 por padrão
- Exposição 0.0.0.0 requer `NCAP_OPERATIONAL_EXPOSE=yes`
- DB path obrigatório (`NCAP_DB_PATH`)
- Log HTTP religado (auditoria)
- Policy Gate integra com NCAP GovernanceEngine
- Aprovação humana obrigatória para ações críticas

## Benchmark (i5-3470, 8GB DDR3)

| Modelo | RAM | Velocidade | Planos corretos |
|--------|-----|------------|-----------------|
| Qwen3 0.6B Q4_K_M | ~1.2 GB | ~12 tok/s | ~62% |
| Qwen3 1.7B Q4_K_M | ~2.0 GB | ~6 tok/s | ~96% |
| 3B Q4_K_M | ~3.5 GB | ~2 tok/s | ~97% |

**Recomendado**: Qwen3 1.7B Q4_K_M (equilíbrio velocidade/qualidade)

## Configuração llama.cpp

```bash
llama-server \
  --model models/qwen3-1.7b-q4_k_m.gguf \
  --host 127.0.0.1 \
  --port 8080 \
  --ctx-size 2048 \
  --threads 3 \
  --parallel 1 \
  --n-gpu-layers 0
```

## Variáveis de Ambiente

| Variável | Padrão | Descrição |
|----------|--------|-----------|
| `NCAP_MODEL_TYPE` | `stub` | `stub`, `llama_cpp`, `auto` |
| `NCAP_MODEL_PATH` | - | Caminho do modelo GGUF |
| `NCAP_LLAMA_URL` | `http://127.0.0.1:8080` | URL do llama.cpp server |
| `NCAP_CONTEXT_TOKENS` | `2048` | Tamanho do contexto |
| `NCAP_THREADS` | `3` | Threads de inferência |
| `NCAP_MAX_OUTPUT_TOKENS` | `384` | Tokens máximos de saída |
| `NCAP_PARALLEL_REQUESTS` | `1` | Requisições paralelas |
| `NCAP_GPU_LAYERS` | `0` | Camadas GPU offload |
| `NCAP_BRAIN_HOST` | `127.0.0.1` | Host do servidor |
| `NCAP_BRAIN_PORT` | `8090` | Porta do servidor |
| `NCAP_DB_PATH` | `/data/ncap_brain.sqlite3` | Banco SQLite |
| `NCAP_ARDUINO_PORT` | `COM4` | Porta serial Arduino |
| `NCAP_ARDUINO_BAUDRATE` | `9600` | Baudrate serial |

## Desenvolvimento

```bash
# Testes
pytest tests/ -v

# Linting
ruff check .
black .
isort .

# Type checking
mypy src/
```

## Licença

MIT