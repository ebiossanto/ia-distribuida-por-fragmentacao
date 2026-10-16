# Plano de Integracao — Jev/Laya como Guardiao de Decisao (System-1)

> Ponto de ancoragem: manter o principio do projeto
> "a LLM propoe -> NCAP autoriza -> celula executa -> verificador confirma -> LLM explica".
> O Jev/Laya NAO substitui o LLM planner nem o orquestrador; ocupa a camada
> intermediária de decisao tipada/calibrada que hoje e heuristica no PolicyGate.

## 1. Por que integrar e o que NAO e

NAO e:
- um segundo LLM generativo;
- um substituto do Planner (brain/planner.py);
- uma thread daemon alimentando o process.

E:
- um modelo rapido (322-421M, inferencia CPU ~0.3s/decisao) que classifica um
  JSON estruturado em choice calibrado com probabilidades;
- pronto como POST /v1/systemone (compativel com TypeSafe Jev), com runtimes
  off-line (Python/Ollama ollaya, ONNX, MPS Apple, laya-serve) e stuntd (traina
  head por decisao a partir de amostras rotuladas: 89.5% -> 100% em 12 labels).

Ganho operacional: substituir os ramos "auto-aprovar" do PolicyGate por decisao
calibrada + limites; ranquear celulas; triar fallbacks; detectar inputs
ambiguous em tasks do domínio.

## 2. Onde encaixa na arquitetura

| Camada atual (NCAP) | Adicao do Jev/Laya |
|---|---|
| brain/planner.py — LLM gera o Plan JSON | intacto (System-2) |
| security/policy.py — PolicyGate.evaluate_plan | nova decisao calibrada Jev antes do CriticalCapabilities |
| cells/registry.select_best_cell | Score de adequacao de candidato x carga |
| memory/operational.py e episodic.py | Jev pode consumir digests (Fases 3+) |
| cells/tools.py (hardware) | intacto |
| api/http_server.py | nova rota debug POST /v1/brain/decide (read-only, auth por chave) |

Regra de dependência mantida: System-1 está abaixo do LLM planner.

## 2.1 Status da implementacao (15/10/2026)

- **L1 — CONCLUIDO.** Pacote `ncap_brain/decision/`:
  `config.py` (`JevConfig` + `DEFAULT_QUESTIONS`), `models.py`
  (`DecisionPack`/`DecisionResult`), `serialization.py`
  (`render_plan_state`/`render_task` — fonte unica do texto de estado) e
  `client.py` (`LocalJevClient`, `HttpJevClient` no protocolo
  `/v1/systemone`, `FakeJevClient`, `build_jev_client`, cache por assinatura).
  Testes: `tests/test_decision_jev.py`.
- **L1.5 (novo) — fine-tuning do head para o dominio NCAP.** O Laya base nao
  vem assertivo para o nosso dominio; o pipeline
  `experiments/build_ncap_laya_dataset.py` (236 exemplos rotulados) +
  `experiments/train_ncap_laya.py` treina o head com **encoder congelado**
  (feature extractor) em CPU e grava `models/ncap_laya` (fora do git;
  reproduzivel). `LocalJevClient` consome esse diretorio.
- **L2 — CONCLUIDO (nucleo).** `PolicyGate(decision_client=...)` consulta o
  head `plan_safe`/`needs_human` dentro de `_check_approvals`: plano inseguro
  e reprovado; `needs_human=true` adiciona `jev-needs-human-review`.
  Sem cliente/resultado, o gate nao muda (fail-open explicito).
- **L3–L5 — pendentes** (selecao de celula ranqueada, cascata LLM<->Jev,
  observabilidade/rollback).

Variaveis de ambiente **reais** (substituem as do plano original):

| Env | Efeito |
|---|---|
| `NCAP_JEV_MODEL_DIR` | checkpoint local (ativa `LocalJevClient`) |
| `NCAP_JEV_URL` | servidor `laya-serve` (ativa `HttpJevClient`) |
| `NCAP_JEV_API_KEY` | bearer do servidor Laya |
| `NCAP_JEV_THRESHOLD` | confianca minima (default 0.75) |
| `NCAP_JEV_DEVICE` | `cpu`/`cuda` do checkpoint local |

Sem `NCAP_JEV_MODEL_DIR` nem `NCAP_JEV_URL`, o cliente e o `FakeJevClient`
deterministico e o comportamento e o anterior a esta integracao.

## 3. Fases de integracao

Fase L0 — Bench e adequacao (1 sessao)
- Instalar cliente minimo (pip install laya ou ollaya serve @11435) no i5-3470.
- Criar experiments/jev_decision_bench.py: estado = Plan JSON, questoes tipadas
  is_plan_safe(bool), which_action(choice), risk_level(choice) vs golden.
- Relatório historico/jev_bench_*.txt com latencia CPU e AUC.
- Decidir ponto de corte (~0.75/0.9).

Fase L1 — Modulo de clientes (1 sessao)
- Criar pacote ncap_brain/decision/:
  - client.py: JevClient HTTP, REST compat Jev, fallback quando desligado;
    modo FakeJevClient determinístico para testes.
  - models.py: DecisionResult (choice/bool/score + probs + checkpoint).
  - config.py: NCAP_JEV_URL, NCAP_JEV_CHECKPOINT, NCAP_JEV_ENABLED, TTL, threshold.
- JevClient complementar ao ModelClient: URL vazia -> no-op (dev mode atual).
- Testes unit (config, fake, parsing) + docs (README/API endpoints).
- metricas: jsvc_jev_decision_total, jsvc_jev_decision_latency_ms (optional).

Fase L2 — Gate de autorizacao calibrada (1-2 sessoes)
- Estender PolicyGate com decision_client optional:
  - durante evaluate_plan, antes de CRITICAL_CAPABILITIES, chamar Jev com
    estado serializado (Plan + Task[] + contexto) e perguntas:
      - plan_is_safe (bool): bloqueia se < threshold
      - needs_human_review (bool): sinaliza ao HumanApprovalStore (F6)
  - compativel com aprovações ja integradas (Fase L2 — human approval).
- required_approvals novos: "jev-safety" quando o gate falha -> fallback textual.
- threshold NCAP_JEV_THRESHOLD (default 0.75); retentativas (bounce) até 2.
- Reuso do plan_key SHA-256 existente para cachear decisões Jev.
- Jev desligado: gate decai e reporta "no-decision".
- +20 testes (fakes + roteamento do botão).

Fase L3 — Selecao de celula ranqueada (1 sessao)
- registry.select_best_cell aceita decision_client; rank por
  (fit_prob, load_adjusted_score).
- Metricas: jsvc_jev_select_total, jsvc_jev_select_latency_ms.
- bench de carga.

Fase L4 — Cascata LLM <-> Jev + calibracao (1 sessao)
- "Cascade decider": quando o planner do LLM gera plano, Jev decide se "safe".
  Se negativo -> recusar e recorrer a planos template (fallback) ou
  awaiting approval (passando por HumanApprovalStore).
- Calibracao NCAP_JEV_CALIBRATION_PATH (isotônica/sigmoid sobre testes).
- experiments/jev_cascade_bench.py + logs raw.
- regressão de calibração no CI (>0.90 pass).

Fase L5 — Observabilidade, rollback, validacao (1 sessao)
- GET /v1/brain/decision (debug read-only, auth por chave).
- /metrics: histograma latência + taxa negacao + taxa unknown.
- health: reporta jev: disabled quando desligado.
- Rollback: chave NCAP_JEV_CHECKPOINT_A/B + hot switch via env/config sem
  redeploy.

## 4. Dependências & ambiente

- Python 3.10+ (atual 3.12).
- pip install laya OU binário ollaya OU stuntd como drop-in HTTP.
- NCAP_JEV_ENABLED=0/1 (default: 1 se URL ok)
- NCAP_JEV_URL=http://127.0.0.1:11435
- NCAP_JEV_CHECKPOINT=laya:en | laya:multilingual | path (default: laya:en)
- NCAP_JEV_THRESHOLD=0.75
- NCAP_JEV_CALIBRATION_PATH=... (opcional)
- Porta 11435 não colide com 8090 NCAP / 11434 Ollama.

## 5. Riscos / limites

- Jev nao e generativo: tentar "fazer Jev planejar" quebra o contrato.
  manter no domínio de decisão tipada.
- Calibração pode falhar em dados OOD -> fallback a LLM / aprovação humana.
- Licença open weights: verificar cláusulas extras do checkpoint conforme
  model card.
- GPU opcional (CPU ok ~0.3s); 100 decisões/min suficientes.
- Modelo pode ficar stale com mudanças de schema de Task: Jev só decide.
- Governance NCAP continua soberana para ACTUATE_* quando integrado.

## 6. Métricas de sucesso

- p95 decisão completa <= 0.3s.
- Threshold accuracy em calibracao >= 0.9.
- Fallback a LLM/APPROVAL em 100% dos casos de baixa confiança.
- Cobertura de testes >= 90% em decision/.
- E2E real: chat meta ambigua -> Jev nega -> plano fallback.

## 7. Artefatos a produzir

| Fase | Artefato |
|---|---|
| L0 | experiments/jev_decision_bench.py |
| L1 | ncap_brain/decision/* + testes |
| L2 | PolicyGate com Jev + 20 testes |
| L3 | select_best_cell ranqueado + bench de carga |
| L4 | experiments/jev_cascade_bench.py |
| L5 | /v1/brain/decision + metrics |
| L6 | CHANGELOG + PLANO_INTEGRACAO + LICENSE review |

## 8. Alinhamento com dívidas atuais

- Aprovação humana PolicyGate: hoje é PolicyGate+HumanApprovalStore; Jev fortalece
  com calibração.
- LLM real (LlamaCpp) permanece: Jev complementa, nao substitui.
- Adicionar dívida: client Jev se desligado em (mode-no-op) validar.
- Nota: licença Apache 2.0 ok, validar cláusulas extras do checkpoint.

## 9. Calendário indicativo

Semana 1-2: L0/L1
Semana 3: L2
Semana 4: L3
Semana 5: L4
Semana 6: L5 + E2E real

## 10. Rollback

- Env default NCAP_JEV_ENABLED=0 (desligado) para não quebrar dev.
- Dependência não hard (requirements.txt não obrigação) — fallback null.
- NCAP_JEV_URL="" = igual ao comportamento atual.

## 11. Referências

- Laya: open-weight decision model (ModernBERT/mmBERT)
- Jev wire protocol: compat /v1/systemone (TypeSafe)
- Tools: ollaya, laya-serve, stuntd (rust on candle)
- Calibracao cascade: confidence-vs-choice em laya-jev-lab
- Benchmarks: experiments/jev_*_bench.py

---
*Documento criado em 15/10/2026 — complementar ao
PLANO_INTEGRACAO_CEREBRO_CENTRAL.md.*
