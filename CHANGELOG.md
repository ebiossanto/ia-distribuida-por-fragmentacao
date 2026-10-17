# Changelog

Formato inspirado em [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/).
As rodadas **concluídas** usam o prefixo `P0.x` (série original, imutável); as
**a executar** usam `E1`…`E4` — ver `docs/ROADMAP.md` → "Sobre a numeração".

## [E1-HW + Brain Fase 8.1 — Jev/Laya no runtime e observável] — 16/10/2026 (versão atual)

Fecha a integração do System-1: o cliente passa a ser construído do ambiente
e injetado no `PolicyGate` do servidor, e ganha observabilidade. Nada muda
quando nenhuma variável `NCAP_JEV_*` está definida — a integração é **opt-in**
e o comportamento sem configuração é idêntico ao anterior.

### Adicionado
- **`decision/metrics.py` — `JevMetrics`**: contadores thread-safe (decisões,
  cache hits, abstenções, reprovações de segurança, revisões humanas, erros e
  latência total) com `snapshot()`; sem persistência implícita.
- **`build_jev_client_from_env()`** (`decision/client.py`): devolve `None`
  quando o Jev está desligado.
- **`GET /v1/brain/jev`** (`api/http_server.py`): estado do System-1 (tipo do
  cliente, `enabled`, `model_dir`, último erro) e métricas de decisão.
- **`_build_orchestrator`** injeta o cliente Jev no `PolicyGate` a partir do
  ambiente; qualquer falha vira aviso e nunca derruba o servidor.
- **`experiments/eval_ncap_laya.py`** — acurácia por pergunta, abstenções e
  matriz de confusão no split held-out, usando o mesmo `LocalJevClient` de
  produção; **`experiments/bench_ncap_laya.py`** — custo real de forward nesta
  CPU; **`docs/GUIA_JEV_LAYA.md`** — guia reproduzível (treino, avaliação,
  integração e modo `laya-serve`).

### Corrigido / endurecido
- **Consistência treino↔inferência** (`decision/config.py`,
  `decision/serialization.py`): o texto das perguntas (`plan_safe`/`scope`) e o
  formato das tarefas (`tasks: {…}`, com chaves) agora são idênticos aos do
  dataset de fine-tuning. `build_ncap_laya_dataset.py` importa
  `DEFAULT_QUESTIONS` (fonte única) e um teste guarda a invariante — sem isso o
  head via, em produção, um estado que nunca viu no treino.
- **Abstenção fail-open** (`decision/models.py`): confiança abaixo do limite
  **não** é resposta negativa — `safe()`/`needs_human()` seguem como antes.
- **`LocalJevClient`** só passa `min_confidence` ao Laya quando o limite é > 0.
- **Log de treino próprio** (`experiments/train_ncap_laya.py`): grava linha a
  linha em `experiments/train_ncap_laya.log` com tempo decorrido (o
  `Tee-Object` do PowerShell bufferizava e escondia o progresso).
- **`HttpJevClient`** validado com servidor stub (protocolo `/v1/systemone`):
  resposta completa e indisponibilidade (fail-open).
- **Dataset sem vazamento** (`experiments/build_ncap_laya_dataset.py`): o gerador
  somava as linhas-base às variações e só então dividia, repetindo estados nos
  dois lados — o Laya reportava `eval_mode="overlapping_eval"` (28 itens em
  comum) e a acurácia saía inflada. Agora **deduplica por estado exato antes de
  separar**: 354 estados únicos, sobreposição **zero**. Dois testes guardam a
  invariante (estados únicos e sem interseção treino/avaliação).
- **Cache do encoder** (`experiments/train_ncap_laya.py`): o primeiro fine-tune
  (loss `rlcd`, 3 épocas, 69 updates) ficou sub-treinado. Medido nesta CPU, o
  encoder congelado responde por **~94% do custo de um passo** (0.85 s/item vs
  0.055 s/item do head); como a saída dele é constante por item, ela passou a ser
  memoizada (troca só o `forward` da instância — nenhum parâmetro criado ou
  renomeado, checkpoint idêntico). Cada época extra fica **~16× mais barata**,
  viabilizando 8 épocas. A loss agora é configurável (default `soft-ce`; o
  `rlcd` original é um objetivo de ranking ruidoso para classificação).
- **Resultado do fine-tune** (`models/ncap_laya`): treino head-only com loss
  `soft-ce` sobre o dataset sem vazamento (354 estados únicos, 1084 itens de
  treino / 212 de avaliação), encoder congelado e cache persistido em disco
  (`experiments/precompute_encoder_cache.py`). Resultado no split held-out:
  **65,1% de acurácia geral** (actuation 67,9%, needs_human 75,5%, plan_safe
  58,5%, scope 58,5%) vs 53,6% do primeiro modelo — com o aval de que o número
  anterior estava inflado pelo vazamento treino/avaliação. O validador E2E passa
  4/4 com o checkpoint real (leitura/estado → allow, LED → allow com
  `jev-needs-human-review`, relé crítico → DENY). O Jev segue como **auxiliar
  fail-open** do `PolicyGate`: `plan_safe=false` reprova e `needs_human=true`
  adiciona revisão humana; sem cliente ou sem resultado, nada muda.

Suítes: **186 core OK** + **167 brain OK**.

---

## [E1-HW + Brain Fase 8 — Jev/Laya System-1] — 15/10/2026

O modelo **Jev/Laya** entra como **System-1 de decisão tipada**: um head
calibrado que responde perguntas de segurança do domínio (`plan_safe`,
`needs_human`, `actuation`, `scope`) em milissegundos, usado como **auxiliar**
do `PolicyGate` (que continua autoritativo) — nunca no lugar do LLM
planejador nem do orquestrador. Tudo é **opt-in**: sem `NCAP_JEV_MODEL_DIR`
nem `NCAP_JEV_URL`, o comportamento é exatamente o anterior. Também inclui o
pipeline de **fine-tuning** do head para o domínio NCAP, viável em CPU.

### Adicionado
- **`decision/`** — camada de decisão tipada:
  - `config.py`: `JevConfig` (env: `NCAP_JEV_MODEL_DIR`, `NCAP_JEV_URL`,
    `NCAP_JEV_API_KEY`, `NCAP_JEV_THRESHOLD`, `NCAP_JEV_DEVICE`) e o
    esquema `DEFAULT_QUESTIONS`.
  - `serialization.py`: `render_plan_state`/`render_task` — **fonte única**
    do texto de estado, idêntica entre treino e inferência.
  - `client.py`: `LocalJevClient` (checkpoint local via `laya.decide`
    `return_details=True`), `HttpJevClient` (protocolo Jev `/v1/systemone`
    do `laya-serve`), `FakeJevClient` (determinístico, sem ML) e
    `build_jev_client` (local → HTTP → fake) com cache por assinatura.
  - `models.py`: `DecisionPack`/`DecisionResult` (`safe()`, `needs_human()`,
    `actuation()`, `scope()`, `min_confidence()`).
- **`PolicyGate(decision_client=...)`**: quando um cliente Jev está presente,
  `_check_approvals` consulta o head; `plan_safe=false` reprova o plano e
  `needs_human=true` adiciona `jev-needs-human-review` às aprovações
  exigidas. Sem cliente (ou sem resultado) nada muda (fail-open explícito).
- **`experiments/build_ncap_laya_dataset.py`** — gera o dataset do domínio
  (236 exemplos: leituras, LED, relé, capacidades inválidas, injeção,
  governança, sincronização, memória, limites), dividido em treino (201) e
  avaliação held-out (35). Saída versionada em `experiments/`.
- **`experiments/train_ncap_laya.py`** — fine-tuning do head **com encoder
  congelado** (feature extractor) sobre o checkpoint base do Laya, em CPU,
  com avaliação before/after no split held-out; artefato carregável por
  `laya.load` e consumido pelo `LocalJevClient`.
- **`tests/test_decision_jev.py`** (19): serialização canônica, fake
  determinístico, parsing de env/factory, integração no `PolicyGate`
  (reprova plano inseguro, adiciona revisão humana) e no orquestrador.
- **`.gitignore`**: `models/` (pesos treinados localmente são reproduzíveis
  pelo pipeline e não entram no git).

### Notas
- Revisão humana: o `FakeJevClient` espelha as regras que o head treinado deve
  aprender, o que dá testes de integração significativos sem depender de ML.

Suítes: **186 core OK** + **153 brain OK** (era 134).

---

## [E1-HW + Brain Fase 7] — 15/10/2026

Autenticação por **chave de API** protege todos os endpoints da API do Cérebro
Central. Sem chave configurada (`NCAP_API_KEY` ausente) o servidor avisa no log
e roda em modo dev aberto; com chaves definidas (uma ou mais, separadas por
vírgula), todos os endpoints exigem `Authorization: Bearer <chave>` ou
`X-API-Key: <chave>` (401 caso contrário). Implementa janela de rotacao:
duas chaves simultâneas permitem emitir a nova, reiniciar e apagar a antiga.

### Adicionado
- **`security/api_auth.py`** — `ApiKeyAuth`: extração de chave via
  `Authorization: Bearer ...` ou `X-API-Key: ...`; comparação em tempo
  constante (`secrets.compare_digest`); chave por defeito ao ambiente
  `NCAP_API_KEY`; chave gerada por `generate_api_key()`. API `enabled`,
  `key_count`.
- **Middleware** no servidor (`http_server.py`): quando chaves configuradas,
  todo endpoint exige autenticação; sem chaves aviso explicito no log. O
  endpoint `GET /v1/brain/approvals` é protegido pelo mesmo mecanismo.
- **Novos testes `test_api_auth.py`** (20): extração de chave, modo dev
  aberto (`api_keys=[]`), chaves via env, janela de rotacao, fluxo de
  aprovação protegido (sem chave -> 401; com chave -> execução normal).

### Corrigido
- Aprovação humana agora falha com `401` quando nenhuma chave é fornecida,
  impedindo que um atacante externo force decisões críticas.

Suítes: **186 core OK** + **134 brain OK**.

---

## [E1-HW + Brain Fase 6] — 15/10/2026

Aprovação humana **persistente** entra em operação: ações críticas do
cérebro (`ACTUATE_*`) param até um ser humano decidir, e a decisão vale
exatamente para aquela ação (fingerprint SHA-256), uma única vez. Validado
com o **LED físico da placa** de ponta a ponta pela API.

### Adicionado
- **`security/approvals.py` — `HumanApprovalStore`**: armazenamento SQLite de
  aprovações com estados `PENDING → APPROVED | REJECTED | EXPIRED` e
  `APPROVED → CONSUMED` (one-shot); idempotente por ação (capability +
  argumentos canônicos → SHA-256); TTL configurável; identidade de quem
  decidiu registrada; persistência opt-in (`:memory:` padrão, caminho de
  arquivo sobrevive a reinícios — nada de persistência implícita).
- **Orquestrador (Fase 6)**: parâmetro `approval_store`; no Phase 3, tarefas
  `requires_approval` com store configurado viram resultado
  `status: "awaiting_approval"` com o `approval` pendente — nada executa.
  Após `decide(approve)`, repetir a mesma meta executa e **consome** a
  aprovação; a próxima execução exige nova decisão. Sem store (dev legado),
  mantém a auto-aprovacao anterior.
- **API**: `POST /v1/brain/approve` (decisão real por `approval_id`, com
  `decided_by`; 404/409 para id inexistente/já decidido) substitui o antigo
  endpoint-eco; `GET /v1/brain/approvals` lista pendências e estatísticas;
  `ChatResponse` ganha `status` e `approval`. O servidor **sempre** ativa o
  store (em RAM por padrão; `NCAP_APPROVAL_DB` para persistir entre
  reinícios).
- `DeterministicStubModel` ganhou o plano `ACTUATE_LED` (ligar/desligar,
  `requires_approval: true`, risco MEDIUM).
- **Testes `test_approvals.py`** (25): máquina de estados do store (expiry,
  one-shot, rejeição não reutiliza, persistência entre instâncias),
  integração orquestrador (para/executa/nega, leitura livre) e API
  (fluxo completo, 409/422/503).

### Validação real (15/10/2026)
- E2E com a placa COM4: `chat "ligar o led"` → `awaiting_approval` (nada
  executa) → `POST /v1/brain/approve` (decided_by "e2e") → repetir a meta →
  `executed` com `pin_state: HIGH` lido do pino físico; `status do sistema`
  mostra `led_state: on`; ciclo de desligar repete o fluxo com `LOW`;
  estatísticas `consumed: 2, pending: 0` (aprovações one-shot).

Suítes: **186 core OK** + **114 brain OK**.

---

## [E1-HW + Brain Fase 5] — 15/10/2026

Primeira rodada com **hardware físico em operação**: Arduino (COM4) e
smartphone Motorola (ADB) atuam como plataformas reais de teste do Cérebro
Central. A API `/v1/brain/chat` passa a produzir evidência com dados medidos.

### Adicionado
- **Firmware da célula** `experiments/arduino_sketch/ncap_cell/ncap_cell.ino`
  (compilado e enviado à placa real, `arduino:avr:uno`): protocolo de linhas
  JSON @9600, sem bibliotecas externas e **sem push periódico** (tudo sob
  demanda, preservando o req/resposta). Placa sem sensores externos, então o
  firmware é honesto:
  - LED embarcado (pino 13) como atuador real, com **estado do pino lido de
    volta** para confirmar a atuação;
  - telemetria real da placa: `uptime_ms`, RAM livre e `vcc_mv` (referência
    interna de 1,1 V no A0 — placa sem sensores deixa A0 livre);
  - `read_sensor`/relé respondem `ok:false` com o motivo (nada inventado).
- **`PhoneBridge` modo ADB direto** (sem app companion): `read_battery()`
  (nível, tensão e temperatura **reais** da bateria via `dumpsys`),
  `get_device_info()` (modelo, Android, uptime), `set_screen()` com
  keyevent 223/224 e **confirmação de estado físico** (`dumpsys power`),
  `get_status()` agregado com `simulated: False`. `NCAP_ADB_PATH` e
  `NCAP_ADB_DEVICE` no servidor apontam o binário adb e o aparelho.
- **Memória episódica SQLite** (`memory/episodic.py`, Fase 5): `EpisodicMemory`
  persiste cada plano executado — objetivo, resultado, contagens e digests
  SHA-256 das evidências — com `record/get/recall/search_goals/stats`;
  sobrevive a reinícios quando injetada com caminho de arquivo. No orquestrador
  é **opt-in** (`episodic_memory=...`; servidor: `NCAP_EPISODIC_DB`) e uma
  falha do banco nunca derruba a execução do plano.
- **Testes `test_tools_hardware.py`** (17): caminho real vs simulado com
  interfaces fake (dicionário do SensorAdapter, chamadas síncronas do
  Arduino, connect lazy, recusa honesta da placa, fontes reais no status).
- **Testes `test_memory_episodic.py`** (13): persistência entre instâncias,
  isolamento de sessões, busca, digests e integração com o orquestrador.

### Corrigido
- `ToolGateway` tratava `SensorAdapter.read_sensor()` como objeto
  (`reading.value`) sendo que retorna **dict** — AttributeError era engolida
  e a leitura caía sempre no simulado; agora acessa por chave.
- `ToolGateway` usava `await` em métodos **síncronos** do `ArduinoInterface`
  (`read_temperature`, `actuate_*`, `get_status`) — TypeError era engolida e
  nenhuma atuação jamais chegava à placa; agora são chamadas síncronas com
  `connect()` lazy (`_ensure_arduino`).
- Resposta `ok:false` do hardware virava "simulado" disfarçado; agora é
  **falha honesta** carregando a mensagem da placa.
- `_read_system_status` preenchia placeholders fixos (`cpu_usage` etc.) sem
  consultar hardware; agora consulta Arduino e telefone reais e só usa
  placeholders — marcados como simulados — quando **nenhuma** fonte respondeu.
- `ArduinoInterface.send_command` não descartava entrada obsoleta: a linha de
  boot do firmware podia ser interpretada como resposta do primeiro comando.
- Firmware não tolerava espaços em `"cmd": "x"` (JSON do Python padrão);
  parser agora pula espaços após `:`.

### Validação real (15/10/2026)
- Placa COM4: status (uptime/RAM/Vcc medidos), LED on/off com confirmação
  `pin_state` HIGH/LOW, `read_sensor` e relé com `ok:false` honesto.
- `ArduinoInterface` contra a placa (connect → get_status → actuate → close).
- `PhoneBridge` contra o Motorola `0062210284` (bateria 64% / 4079 mV /
  26,8 °C; tela off→on com estado confirmado).
- **E2E**: `POST /v1/brain/chat {"goal": "status do sistema"}` com os dois
  aparelhos ligados → evidência com bloco `arduino` (uptime/RAM/Vcc) e
  `phone` (bateria), `real_sources: 2`, `simulated: false`, digest SHA-256.

### Memória operacional (Fase 5, entregue na rodada anterior)
- `ncap_brain/memory/operational.py` (`OperationalMemory`, `MemoryEntry`,
  sessão por padrão `DEFAULT_SESSION`); orquestrador com
  `execute_plan(goal, context, session_id)`; `ChatRequest.session_id`.

Suítes: **186 core OK** + **88 brain OK**.

---

## [E1-T0 + Brain Fase 1] — 15/10/2026

Liquida a pré-condição de segurança da E1 e integra o pacote do Cérebro
Central ao repositório canônico, consolidando as três árvores do Desktop em
uma única (`ia-distribuida-por-fragmentacao`, `main`).

### Adicionado
- **Pacote `ncap_brain/`** (Cérebro Central, Fase 1): LLM pequena local que
  planeja tarefas JSON para coordenar as células. Princípio: *a LLM propõe →
  NCAP autoriza → célula executa → verificador confirma → LLM explica*.
  - `domain/`: modelos `Plan`/`Task`/`Capability`, erros e JSON Schema estrito
    (máx. 7 tarefas; `requires_approval` obrigatório em `ACTUATE_*`).
  - `brain/`: `model_client` (`DeterministicStubModel` p/ dev,
    `LlamaCppClient` p/ modelo real, fábrica), `planner` e `orchestrator`.
  - `security/policy.py`: `PolicyGate` com aprovação obrigatória para
    atuação; normaliza `dict`→`Plan`; integração real com o
    `GovernanceEngine` do NCAP — planos com `ACTUATE_*` viram ação
    `BRAIN_ACTUATE` e dependem do quorum da política do organismo (com
    reuso da ação pendente entre avaliações); engines legados com
    `is_action_allowed` continuam suportados.
  - `cells/`: `CellRegistry` (registro + heartbeat) e `ToolGateway`
    (execução de capabilities com fallback local).
  - `api/http_server.py`: FastAPI com `POST /v1/brain/chat`,
    `GET /v1/brain/health|stats|cells|regions` e `/metrics` (Prometheus).
  - `organization/`: re-exports do registro do organismo (`ncap_p0`).
  - `hardware/`: integração Arduino/Phone/herdada da Fase E1 (portas não são
    abertas sem `connect()` explícito).
  - `tests/`: 44 testes (domínio, planner, política, governança, registry,
    API).
- `PLANO_INTEGRACAO_CEREBRO_CENTRAL.md` na raiz.
- `historico/relatorio_final_p08d.txt`: registro da rodada P0.8d do ramo
  paralelo (branch `rodada/p0.8d` publicada como backup).

### Alterado
- `anti_entropy_ncap.py` (T0): o cursor opaco assinado agora embute
  `requester_replica_id`; `_decode_cursor` valida contra o `sender_id`
  autenticado da requisição; `create_response_from_request` deriva o
  solicitante do payload quando não informado. **Fecha a dívida da P0.8c.**
- `ncap_p0/organization/__init__.py`: exporta `utc_now`/`_iso`.
- `experiments/arduino_serial.py`: versão completa (signal handling, retries).

### Validação
- 186 testes do core OK; 44/44 testes do `ncap_brain` OK.
- Smoke test do lifespan real: hardware construído sem abrir portas, chat 200
  com evidência de temperatura, métricas Prometheus presentes.

---

## [P0.8c] — votos assinados, anti-entropia e sincronização NCAP

Integra no repositório os pacotes `ncap-p1.4` … `ncap-p1.8` do ramo paralelo do
autor e fecha a pendência nº 3 do diário de desenvolvimento.

### Adicionado
- `joint_vote.py`: envelope `JOINT_CONFIG_VOTE` **assinado com Ed25519** e
  validado no receptor (`verify_replica_envelope` + checagem de assinador).
  **Fecha a pendência nº 3** no caminho de reconfiguração.
- `JointConsensusManager.vote()` agora **lança** `"unsigned vote disabled"` — o
  caminho sem assinatura foi removido; só `submit_local_vote` e
  `ingest_vote_envelope` funcionam.
- Tabela `joint_signed_votes`: guarda o envelope original de cada voto
  (`PRIMARY KEY(action_id, electorate, member_id)`), com `ON CONFLICT DO NOTHING`
  para retransmissão idempotente.
- `anti_entropy.py`: comparação por `message_id`, transferência mínima,
  divergência da política candidata detectada **antes** do commit, ação
  desconhecida nunca criada implicitamente, idempotência, ordenação
  determinística e proteção contra loop.
- `anti_entropy_ncap.py`: mensagens `JOINT_SYNC_SUMMARY`, `JOINT_SYNC_REQUEST` e
  `JOINT_SYNC_RESPONSE`, correlação ponta a ponta, **todas assinadas e
  verificadas**, import idempotente, sessão de alto nível e sincronismo
  bilateral.
- **Paginação** com limites de lote, ordem determinística, vínculo ao pedido
  original, agrupamento por ação e import idempotente entre páginas.
- **Cursor opaco assinado (Ed25519)** no lugar do deslocamento numérico: embute
  snapshot congelado, digest SHA-256, `offset`, `batch_size` imutável,
  `expires_at` (5 min), `request_message_id`, `correlation_id` e `signer_id`.
- Docs `ANTI_ENTROPIA_RECONFIGURACAO.md`, `RESTAURACAO_VOTOS_CONJUNTOS_NCAP.md`,
  `RESUMOS_ANTI_ENTROPIA_NCAP.md`.

### Renumeração do roadmap
As próximas rodadas mudaram de série para **não colidir com o ramo paralelo**,
que numerou suas próprias rodadas `P0.9`, `P1.0`, `P1.1` … `P1.8`:

| Antes | Agora | Fase | Tema |
|---|---|---|---|
| P0.9 | **E1** | P0 — infraestrutura | Transporte real (mDNS + MQTT) |
| P1.0 | **E2** | P1 — experimento | Escalabilidade e métricas |
| P1.1 | **E3** | P1 — experimento | Aprendizado distribuído |
| P2.0 | **E4** | P2 — hardware | C++/Rust + ESP32 |

53 rótulos renumerados em 7 documentos. A série **concluída** (`P0` … `P0.8c`)
ficou intacta, por ser imutável (tags publicadas). Convenciona-se que
`P0.x`/`P1.x` sem qualificador são do **repositório**; os do ramo paralelo são
citados como *"ramo P1.8"*. `CONSENSO_BIZANTINO_E_DNA.md` conserva os rótulos
originais do ramo.

### Resolução de conflitos do merge
- `governance_persistence.py` e `joint_consensus.py`: substituídos pelos do ramo
  + rename `MembershipPolicy` → `GovernancePolicy` reaplicado (6× em cada).
- `policy_to_dict`/`policy_from_dict` e `_member_to_dict`/`_member_from_dict`:
  campos `signer_id`, `signature` e `previous_public_key` **reaplicados** (o
  replace os teria apagado).
- `protocol.py`: +4 tipos de mensagem (aditivo).
- `__init__.py`: exportações do ramo somadas às minhas.
- `governance.py`, `persistence.py`, `organism.py`, `byzantine.py`, `dna.py`:
  **mantidos os do repositório** — inalterados no ramo desde o P1.3.
- `experiments/joint_reconfiguration.py` reescrito para a nova API e com
  `conn.close()` em `finally` (evita `PermissionError` no Windows).

### Validação
- **186 testes** aprovados (163 → 186); nenhum teste anterior quebrado.
- **14 experimentos** com exit 0; demo `python -m ncap_p0` com exit 0.
- Restrição do autor preservada: nenhuma chamada a `synchronize()` no núcleo.

### Dívida técnica aberta
- O cursor embute a lista inteira de `message_id` e cresce linearmente; emitir
  `snapshot_id` curto com o snapshot no SQLite.
- **O cursor não é vinculado ao solicitante** — antes de ligar à rede em E1,
  incluir o `replica_id` de quem pediu, senão token capturado é reproduzível
  durante 5 min.
- `GovernanceEngine.confirm()` continua aceitando `member_id` em string (a
  exigência de assinatura vale só no caminho de reconfiguração conjunta).
- `OrganismDNA.append()` não revalida assinaturas de certificados.
- Anti-entropia **explícita**; periodicidade/em fundo segue proibida (§D).

## [P0.8b] — camada BFT, evidência e governança persistente

Integra no repositório o ramo de consenso bizantino desenvolvido
paralelamente pelo autor (pacotes `ncap-p0.8` … `ncap-p1.3`) e fecha duas
pendências por ele próprio registradas no diário de desenvolvimento.

### Adicionado
- `byzantine.py`: comitê regional BFT com `f=⌊(n-1)/3⌋` e `quorum=2f+1` (mín.
  4, máx. 31 validadores), votos PREPARE/COMMIT verificados um a um com
  Ed25519, trava de valor bloqueado, `RegionalRoundManager` com mudança de
  visão para líder silencioso/inválido/equivocador.
- `dna.py`: `OrganismDNA`, log constitucional encadeado por digest que só aceita
  mutações acompanhadas de certificados regionais de quorum.
- `evidence.py` + tabelas `byzantine_evidence` e `evidence_confirmations`:
  `PersistentEvidenceRegistry` publica apenas prova válida, grava provas
  inválidas como `REJECTED` com o motivo, deduplica por digest e sobrevive a
  restart. Tipo de mensagem `EQUIVOCATION_PROOF`.
- `governance.py` + `governance_persistence.py`: `GovernancePolicy`
  versionada, `MembershipLedger`, `GovernanceEngine` com quorum por tipo de
  evento e ciclo `PENDING/CONFIRMED/REJECTED/EXPIRED`, journal SQLite
  transacional (5 tabelas) e `PartitionedVotingNetwork`.
- `joint_consensus.py`: reconfiguração conjunta — configuração antiga e
  candidata com eleitorados e quoruns independentes; a ação só passa a
  `CONFIRMED` quando **ambas** atingem quorum.
- **Assinatura Ed25519 de cada versão da política** (pendência nº 2 do diário):
  `sign_policy`, `verify_policy_signature`, `policy_signing_bytes`.
  `MembershipLedger(trusted_keys=...)` recusa gênese ou `apply()` sem assinatura
  válida; `MembershipLedger(signer=...)` assina automaticamente toda versão que
  produz.
- **Rotação de chave com sobreposição** (pendência nº 7 do diário, encerra a T4
  da P0.8): `rotate_key(overlap_seconds=...)` mantém a chave anterior aceita
  durante a janela de graça; `accepted_keys(now)` e `is_key_valid(...)`
  expõem as chaves válidas no instante pedido. `revoke()` limpa a sobreposição
  e `rotate_key` recusa membro que não está ativo.
- Docs `CONSENSO_BIZANTINO_E_DNA.md`, `GOVERNANCA_MEMBROS_E_QUORUM.md`,
  `PERSISTENCIA_GOVERNANCA_RECONFIGURACAO_CONJUNTA.md`.

### Resolução de conflitos do merge
- `MembershipPolicy` existia nos dois ramos: a do ramo paralelo passou a
  **`GovernancePolicy`**. `MembershipPolicy` (em `membership.py`) continua
  sendo a declaração assinada de réplicas do registro do organismo.
- `registry_confirmation_envelope` mantida a versão do repositório (aceita
  `CONFIRM` e `REJECT`); a do ramo paralelo era fixa em `CONFIRM`.
- `protocol.MESSAGE_TYPES` recebeu `EQUIVOCATION_PROOF` (aditivo).
- `persistence.py`: tabelas **disjuntas** das duas sides, somadas sem conflito.
- Nenhuma linha dos arquivos compartilhados foi removida (medido contra o base
  P0.7: `organism.py`, `byzantine.py`, `dna.py` sem alteração).

### Mudança de comportamento
- `rotate_key(..., overlap_seconds=0)` (padrão) mantém o comportamento
  imediato anterior; `> 0` abre a janela de sobreposição.
- `rotate_key` agora **recusa** membro que não está `ACTIVE` — antes,
  rotacionar um membro revogado o reativava silenciosamente.
- `revoke()` limpa `previous_public_key`, `previous_key_id` e
  `rotation_grace_until`.

### Validação
- 163 testes automatizados aprovados (94 → 163); nenhum teste antigo quebrado.
- 12 experimentos com exit 0; demo `python -m ncap_p0` com exit 0.

### Dívida técnica aberta
- `GovernedAction.confirm()` aceita `member_id` como string, sem prova
  criptográfica do voto (falta transportar votos assinados pelo NCAP).
- `commit()` do `JointConsensusManager` grava o SQLite antes de validar no
  ledger em memória — stores sem transação compartilhada.
- `OrganismDNA.append()` não revalida as assinaturas dos certificados.
- Experimentos com `uuid4()` no `proposal_id` não são reprodutíveis byte a
  byte entre execuções.
- Consenso ainda em processo único; a validação em rede real é a E1.

## [P0.8] — governança de eventos, membros e chaves

### Adicionado
- `MembershipPolicy` (`ncap_p0/organization/membership.py`): política de membros **versionada**, **encadeada** por digest da versão anterior e **assinada** com Ed25519.
- Quorum por tipo de evento (`quorum_by_event`) limitado ao número de membros ativos; `default_quorum` como padrão.
- Estados formais de confirmação `PENDING → CONFIRMED | REJECTED | EXPIRED`, com `deadline` e `decided_at`, persistidos nas tabelas `confirmation_states` e `event_rejections`.
- Voto explícito de rejeição (`create_confirmation(..., decision="REJECT")`).
- **Tranca estrutural** (`PendingChange`): `SUBSTITUTION_CREATED`, `REGION_SPLIT` e `REGION_MERGE` só têm efeito após o quorum; antes disso ficam `PENDING` e reversíveis.
- Propostas `propose_split` e `propose_merge` no registro do organismo.
- Revogação de membro (`with_revoked`) com elegibilidade imediata; voto de membro revogado descartado inclusive via snapshot/restauração.
- Eventos de auditoria `MEMBERSHIP_CHANGED`, `STRUCTURE_APPLIED`, `STRUCTURE_SKIPPED`, `CONFIRMATION_REJECTED`, `CONFIRMATION_EXPIRED`.
- Pacote `ncap_p0/channels/` com **canais experimentais** (a pedido do autor): esteganografia LSB em PNG (`steganography.py` + codec próprio `png_lsb.py`), canal ICMP com peers declarados (`icmp_channel.py`) e descoberta por varredura explícita (`network_discovery.py`), todos atrás de `ChannelAuthorization` nomeada e auditável.
- Docs `docs/GOVERNANCIA_EVENTOS.md` e `docs/CANAIS_EXPERIMENTAIS.md`.

### Mudança de comportamento
- A concessão de substituição funcional **nasce `PENDING`** e só passa a `ACTIVE` com o quorum. Para o efeito imediato (comportamento da P0.7), use `default_quorum=1`.
- `confirmation_status(event_id, now=None)` ganhou os campos `state`, `rejections`, `deadline` e `decided_at`. Sem `now` a consulta é leitura pura (não avalia expiração).

### Validação
- 94 testes automatizados aprovados (41 → 94).
- Experimentos `python -m experiments.governance_lifecycle` e `python -m experiments.organism_registry`.

### Não implementado nesta rodada
- Rotação de chave com sobreposição de duas chaves válidas: adiada na P0.8 (a
  revogação já estava entregue). **→ Resolvido na P0.8b**
  (`rotate_key(overlap_seconds=...)`), antes mesmo da E1.

## [P0.7] — identidade, causalidade e confirmação distribuída

### Adicionado
- Identidade Ed25519 por réplica, persistida em SQLite e recuperada após reinício.
- Confiança explícita entre réplicas (`trust_replica`) no lugar da chave HMAC compartilhada para eventos organizacionais.
- Relógio lógico de Lamport em eventos e confirmações.
- Tipos de mensagem `REGISTRY_EVENT` e `REGISTRY_CONFIRMATION`.
- Eventos críticos com quorum por identidades distintas.
- Tabela `event_confirmations` com chave composta `(event_id, confirmer_id)`.

### Validação
- 41 testes automatizados aprovados.
- Experimento `python -m experiments.distributed_confirmation`.

## [P0.6] — persistência transacional e outbox

### Adicionado
- SQLite transacional por réplica (WAL, `synchronous=FULL`, `foreign_keys=ON`).
- Gravação atômica de snapshot + evento de auditoria + envelope assinado (padrão outbox).
- Rollback integral em caso de falha.
- Restauração de estado após reinicialização.
- Rejeição de eventos adulterados e duplicados.

### Validação
- 31 testes automatizados aprovados.

## [P0.5] — registro distribuído do organismo

### Adicionado
- Réplicas equivalentes mantendo o mapa versionado das regiões.
- Convergência por gossip determinístico.
- Detecção de degradação por quorum e janelas consecutivas.
- Concessões de substituição funcional temporária com expiração e revogação.

## [P0.4] — regiões funcionais, divisão e fusão

### Adicionado
- Formação de regiões a partir de grupos (afinidade funcional, localização, recursos, coesão).
- Agregação de competências ponderada por `recursos × coesão`.
- Saúde regional separada da competência (disponibilidade, redundância, estabilidade).
- `split_region` por bimodalidade persistente e `merge_regions` por alta afinidade.
- Eventos auditáveis `REGION_SPLIT` e `REGION_MERGE`.

### Validação
- 20 testes automatizados aprovados.

## [P0.3] — perfis, grupos e adaptação ambiental

### Adicionado
- `CellProfile`, `CompetenceVector`, `ResourceProfile`, `Group`, `Region`.
- Formação automática de grupos por afinidade (similaridade, complementaridade, proximidade, recursos, entradas).
- Protocolo de adaptação ambiental `OBSERVE → SUMMARIZE → PROPOSE → VALIDATE → COMMIT/ROLLBACK → STABILIZE`.
- Esquemas `region-0.3` e `environment-adaptation-0.3`.

### Validação
- 14 testes automatizados aprovados.

## [P0.2] — autenticação, entrega e recuperação

### Adicionado
- Autenticação HMAC-SHA256 com serialização JSON canônica.
- Confirmação de recebimento (`ACK`) e retransmissão limitada.
- Partições simuladas no transporte (`partition` / `heal`).

### Validação
- 9 testes automatizados aprovados.

## [P0] — simulador base

### Adicionado
- MLP 16-16-8 em Python puro, pesos determinísticos por semente.
- Registro autorizado em memória, descoberta e expiração de vizinhos.
- Transporte simulado com latência e perda configuráveis.
- Pipeline neural por rota explícita, deduplicação, TTL e limite de saltos.
- JSON Schema Draft 2020-12 do envelope NCAP 0.1.

### Validação
- 6 testes automatizados aprovados.

---

## Não incluído (por decisão de engenharia)

Auto-instalação, replicação automática entre máquinas, persistência não
autorizada e **varredura ampla/descoberta automática da rede** não fazem parte
deste projeto.

Esteganografia, ICMP como canal e varredura explícita **foram incluídos em
14/10/2026 como ferramentas de laboratório** (`ncap_p0/channels/`), a pedido do
autor, atrás de `ChannelAuthorization` nomeada, com alcance host a host e
auditoria obrigatória. Não são parte do protocolo NCAP e não podem servir de
evidência para a hipótese central. Ver `docs/CANAIS_EXPERIMENTAIS.md` e
`docs/DESENVOLVIMENTO.md` → "Limites de segurança".
