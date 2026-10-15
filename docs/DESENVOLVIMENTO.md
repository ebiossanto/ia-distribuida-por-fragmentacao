# Documento de desenvolvimento

> Público: quem vai **escrever, revisar ou manter código** neste repositório.
> Leia junto com `ROADMAP.md` (o que fazer) e `CONTINUIDADE.md` (de onde continuar).

---

## 1. O que é este software

O `ncap_p0` é um **simulador controlado, determinístico e executado em um único
processo** para pesquisar redes neurais fragmentadas. Não instala, não replica, não
oculta e não persiste células em outras máquinas. Toda célula é criada
explicitamente pelo experimento.

Ele existe para responder perguntas mensuráveis — não para rodar em produção.

---

## 2. Arquitetura em camadas

```text
┌─────────────────────────────────────────────────────────────────┐
│ 7. Experimentos (experiments/*.py)                              │
│     evidências reproduzíveis, saída JSON                        │
├─────────────────────────────────────────────────────────────────┤
│ 6. Organismo (organization/organism.py)                         │
│     registro replicado, gossip, degradação, substituição,       │
│     eventos críticos, quorum de confirmação                     │
├─────────────────────────────────────────────────────────────────┤
│ 5. Organização (organization/grouping.py, regions.py)           │
│     perfis, afinidade, grupos, regiões, divisão e fusão         │
├─────────────────────────────────────────────────────────────────┤
│ 4. Adaptação (adaptation/environment.py)                        │
│     OBSERVE→SUMMARIZE→PROPOSE→VALIDATE→COMMIT/ROLLBACK          │
├─────────────────────────────────────────────────────────────────┤
│ 3. Confiança (organization/identity.py, logical_clock.py,       │
│               event_envelope.py, persistence.py)                │
│     Ed25519, Lamport, envelope assinado, SQLite + outbox        │
├─────────────────────────────────────────────────────────────────┤
│ 2. Protocolo (protocol.py, security.py)                         │
│     envelope NCAP, tipos de mensagem, validação, HMAC           │
├─────────────────────────────────────────────────────────────────┤
│ 1. Runtime (runtime.py)                                         │
│     células, registro autorizado, transporte simulado,          │
│     roteamento, deduplicação, métricas, eventos                 │
├─────────────────────────────────────────────────────────────────┤
│ 0. Modelo neural (model.py)                                     │
│     MLP mínima 16-16-8, pesos determinísticos                   │
└─────────────────────────────────────────────────────────────────┘
```

**Regra de dependência:** uma camada só pode importar camadas **abaixo** dela.
`model.py` não conhece rede; `runtime.py` não conhece MQTT; `organization/` não
conhece sockets. Essa separação é o que permitirá trocar o simulador por um
transporte real ou por um núcleo embarcado sem reescrever o núcleo neural.

### Mapa de módulos

| Arquivo | Responsabilidade |
|---|---|
| `ncap_p0/model.py` | MLP, pesos por semente, forward |
| `ncap_p0/protocol.py` | `MESSAGE_TYPES`, `make_message`, validação estrutural |
| `ncap_p0/security.py` | HMAC-SHA256 + JSON canônico (legado P0.2) |
| `ncap_p0/runtime.py` | `NeuralCell`, transporte simulado, descoberta, rotação, ACK/retry, partições |
| `ncap_p0/main.py` | CLI `python -m ncap_p0` |
| `ncap_p0/adaptation/environment.py` | Máquina de estados de adaptação ambiental |
| `ncap_p0/organization/models.py` | `CellProfile`, `CompetenceVector`, `ResourceProfile`, `Group`, `Region` |
| `ncap_p0/organization/grouping.py` | Afinidade célula↔célula e formação de grupos |
| `ncap_p0/organization/regions.py` | Afinidade grupo↔grupo, regiões, `split_region`, `merge_regions` |
| `ncap_p0/organization/organism.py` | Registro replicado, snapshots, degradação, substituição, quorum, tranca estrutural (`PendingChange`) |
| `ncap_p0/organization/membership.py` | `MembershipPolicy` versionada/assinada, estados de confirmação, elegibilidade, quorum por evento |
| `ncap_p0/organization/persistence.py` | SQLite (WAL), `registry_state`, `registry_events`, `ncap_outbox`, `event_confirmations` |
| `ncap_p0/organization/identity.py` | `ReplicaIdentity` Ed25519, `key_id`, confiança explícita |
| `ncap_p0/organization/logical_clock.py` | Relógio de Lamport |
| `ncap_p0/organization/event_envelope.py` | Envelope de evento/assinatura e validação no receptor; envelope de evidência `EQUIVOCATION_PROOF` |
| `ncap_p0/organization/byzantine.py` | Comitê regional BFT (`f=⌊(n-1)/3⌋`, quorum `2f+1`), propostas/votos assinados, certificados, mudança de visão, `EquivocationProof` |
| `ncap_p0/organization/dna.py` | `OrganismDNA`: log constitucional encadeado por digest, só aceita mutações com certificados regionais |
| `ncap_p0/organization/evidence.py` | `PersistentEvidenceRegistry`: publica/ingere/confirm evidência com verificação criptográfica e persistência |
| `ncap_p0/organization/governance.py` | `GovernancePolicy` versionada **assinada** (D13), `MembershipLedger`, `GovernanceEngine`, quorum por evento, rotação com sobreposição (D14), `PartitionedVotingNetwork` |
| `ncap_p0/organization/governance_persistence.py` | Journal SQLite transacional da governança (6 tabelas): políticas, ações, votos, auditoria, reconfigurações conjuntas e **votos assinados** |
| `ncap_p0/organization/joint_consensus.py` | Reconfiguração conjunta: quorums independentes das configurações antiga e candidata; `vote()` **desativado** (só voto assinado) |
| `ncap_p0/organization/joint_vote.py` | Envelope `JOINT_CONFIG_VOTE` **assinado em Ed25519** + validação no receptor (fecha a pendência nº 3 no caminho de reconfiguração) |
| `ncap_p0/organization/anti_entropy.py` | Sincronização explícita entre réplicas: comparação por `message_id`, transferência mínima, divergência detectada **antes** do commit, idempotência |
| `ncap_p0/organization/anti_entropy_ncap.py` | Transporte da sincronização pelo protocolo NCAP: `JOINT_SYNC_SUMMARY`/`REQUEST`/`RESPONSE`, todos assinados; sessão de alto nível |
| `ncap_p0/channels/authorization.py` | `ChannelAuthorization` (operador, propósito, alcance, auditoria) — portão dos canais experimentais |
| `ncap_p0/channels/steganography.py` | Embute/extrai envelope NCAP nos LSB de um PNG |
| `ncap_p0/channels/png_lsb.py` | Codec PNG mínimo (biblioteca padrão) + leitura/escrita de LSB |
| `ncap_p0/channels/icmp_channel.py` | Ping (heartbeat) e envio de envelope NCAP em eco ICMP, só com peers declarados |
| `ncap_p0/channels/network_discovery.py` | Prova TCP nos alvos declarados na autorização |

> `ncap_p0/channels/` está **fora do caminho de execução**: nada no runtime, na
> organização ou nos experimentos de referência importa esses módulos.

---

## 3. Três fluxos que você precisa conhecer

### 3.1 Mensagem operacional (runtime)

```text
make_message(TASK) → assina → fila do transporte → latência/perda/partição
  → receptor valida (estrutura, versão, TTL, tamanho, assinatura, chave)
  → deduplicação por message_id → processa → ACK → retransmissão cancelada
```

Invariantes: `hop_count < max_hops`, `expires_at` no futuro, cache de
deduplicação, `message_id` preservado em retransmissão.

### 3.2 Evento do organismo (organização)

```text
mutação do registro
  → BEGIN IMMEDIATE
      · atualiza registry_state  (snapshot + versão)
      · insere registry_events   (auditoria)
      · insere ncap_outbox       (envelope assinado Ed25519)
  → COMMIT          ── falha em qualquer parte ⇒ ROLLBACK total
```

### 3.3 Evento crítico + quorum

```text
réplica A cria evento crítico (REGION_DEGRADED, REGION_SPLIT, SUBSTITUTION_*, …)
  → assina e publica
  → réplicas B e C validam (assinatura, confiança, organismo, digest, criticidade)
  → emitem REGISTRY_CONFIRMATION assinado
  → A conta identidades distintas até confirmation_quorum
```

Eventos **não críticos** (`REGION_OBSERVED`, `REGION_PUBLISHED`, `SNAPSHOT_MERGED`)
não pedem quorum — evita tempestade de mensagens para operações rotineiras.

---

## 4. Convenções

### Código
- Python 3.10+; **sem** framework web, sem ORM, sem async.
- Dependência obrigatória única: `cryptography`. Opcional: `jsonschema` (extra `validation`).
- Padronização: nomes `snake_case`, tipos nas assinaturas públicas, docstring curta
  explicando *por que*, não *o quê*.
- **Nada de tempo real implícito**: quem precisa de hora passa `now=` explícito.
  Isso mantém os testes determinísticos.
- Números normalizados em `[0.0, 1.0]`; pesos e limiares sempre em config
  (`*Config` dataclass), nunca "mágicos" dentro da função.

### Testes
- `unittest` (não pytest) para manter zero dependências de teste.
- Um teste = uma afirmação de comportamento. Nome no formato
  `test_<o_que_deve_acontecer>`.
- Testes de **rejeição** são obrigatórios para toda função que valida algo:
  adulterado, duplicado, desconhecido, fora de ordem, expirado.
- Suíte inteira deve continuar verde antes de qualquer commit.

```bash
python -m unittest discover -s tests -v     # 41 testes
```

### Determinismo e evidências
- Todo experimento usa semente fixa e emite JSON.
- A saída de cada rodada vai para `historico/demonstracoes/` junto do pacote `.zip`.
- Suíte + experimento executados = **evidência** de que a rodada fechou.

### Documentação
- Toda rodada nova entrega **quatro** artefatos de doc: `CHANGELOG.md`,
  o documento específico em `docs/`, atualização do `README.md` e atualização
  de `ROADMAP.md`.
- Idioma: português. Código e identificadores: inglês.

---

## 5. Ciclo padrão de uma rodada (Definition of Done)

Cada rodada (`P0.8`, `E1`, …) segue o mesmo roteiro. Não pule etapas.

```text
1. ESPECIFICAR   → criar docs/<NOME_DA_RODADA>.md com objetivo, modelo de dados,
                   tipos de mensagem novos e limites explícitos
2. DESENHAR      → decidir invariante antes de código: o que NUNCA pode acontecer
3. IMPLEMENTAR   → código + tipos novos em protocol.py se houver mensagem nova
4. TESTAR        → testes de caminho feliz + testes de rejeição
                   (adulterado, duplicado, desconhecido, expirado, sem quorum)
5. EXPERIMENTAR  → experimento novo em experiments/ com saída JSON
6. DOCUMENTAR    → CHANGELOG + README + docs + ROADMAP
7. VERIFICAR     → suíte completa verde + experimento executado
8. FECHAR        → snapshot .zip + saída JSON em historico/ + tag git P0.x
```

**Uma rodada só existe quando os 8 passos estão concluídos.** Código sem teste, ou
teste sem experimento, ou experimento sem doc, é rodada aberta.

---

## 6. Versionamento e compatibilidade

- Tags do formato `P0.7` (rodada) — o `pyproject.toml` segue `MAIOR.MENOR.PATCH`
  independente (`0.1.0` hoje) e só avança quando houver mudança de API pública.
- O campo `version` do envelope NCAP (`"0.1"`) é **contrato de rede**: mudá-lo
  invalida mensagens entre versões. Se mudar, atualize o schema e os dois lados.
- Schemas JSON (`schemas/*.schema.json`) são contrato: alteração de schema exige
  teste que valida `examples/` contra ele.
- Renomear/remover função pública exige atualizar `organization/__init__.py` e os
  experimentos que a usam.

### Tipos de mensagem hoje

```text
HELLO  DESCRIBE  HEARTBEAT  TASK  RESULT  ACK  ERROR  GOODBYE
REGISTRY_EVENT  REGISTRY_CONFIRMATION  EQUIVOCATION_PROOF
JOINT_CONFIG_VOTE  JOINT_SYNC_SUMMARY  JOINT_SYNC_REQUEST  JOINT_SYNC_RESPONSE
```

15 tipos. Os quatro últimos vieram do ramo paralelo (P0.8c): voto de
reconfiguração assinado e as três mensagens de sincronização NCAP. Todos são
**validados e assinados** no receptor, como os demais envelopes.

Adicionar tipo exige: constante em `MESSAGE_TYPES` → teste de rejeição de tipo
desconhecido → documentação → schema.

---

## 7. Decisões técnicas registradas

| # | Decisão | Motivo | Consequência |
|---|---|---|---|
| D1 | Simulador em processo único primeiro | Depurar cooperação sem variável de rede | Rede real só no E1 |
| D2 | MLP própria em Python puro | Comportamento observável, portável para C++/Rust | Sem GPU, sem LLM |
| D3 | JSON primeiro, CBOR depois | Legibilidade nas evidências | Overhead; CBOR fica para embarcado |
| D4 | HMAC no P0.2, Ed25519 no P0.7 | Evoluir confiança sem reescrever o resto | HMAC permanece só para mensagens operacionais |
| D5 | Relógio de Lamport, não relógio de parede | Estabelecer causalidade real | `at` continua existindo mas não ordena |
| D6 | Quorum só em eventos críticos | Evitar tempestade de votos | Rotina (`OBSERVED`, `PUBLISHED`) é best-effort |
| D7 | Estado/evento/outbox numa transação | Eliminar estados inconsistentes | Exige SQLite; sem modo "memória" para o registro |
| D8 | Evento não altera estado | Evitar que mensagem fora de ordem reescreva o mapa | Convergência só por snapshot versionado |
| D9 | `unittest` e dependência única | Reproduzibilidade em máquina limpa | Menos conforto que pytest |
| D10 | Nada de ocultação/auto-replicação **no núcleo** | Manter o projeto auditável e legítimo | Núcleo segue limpo; os canais experimentais são um pacote separado (D12) |
| D11 | Mudança estrutural só com quorum (tranca) | Uma célula não decide sozinha dividir/fundir/substituir | Substituição nasce `PENDING`; `default_quorum=1` restaura o efeito imediato |
| D12 | Esteganografia/ICMP/varredura como **ferramentas de laboratório** atrás de autorização explícita | Revisão de D10 pedida pelo autor em 14/10/2026 | `ncap_p0/channels/` com `ChannelAuthorization` auditável; nunca usado pelo núcleo nem como evidência da hipótese |
| D13 | **Toda versão de política de governança é assinada com Ed25519** | O journal autentica *sequência* (encadeamento por digest), mas sem assinatura não autentica *autor* — qualquer código capaz de construir o objeto reencadeava a cadeia | `sign_policy` / `verify_policy_signature`; `MembershipLedger(trusted_keys=...)` recusa versão inválida em `apply()`. A exigência é **opt-in** para não quebrar quem só quer a cadeia |
| D14 | **Rotação de chave com janela de sobreposição** (fecha a T4 da P0.8) | Trocar a chave de corta faz perder mensagens assinadas com a chave anterior ainda em trânsito | `rotate_key(overlap_seconds=...)` mantém as duas chaves válidas durante a graça e descarta a antiga quando ela fecha; `revoke()` limpa a sobreposição |
| D15 | **`MembershipPolicy` e `GovernancePolicy` são conceitos distintos** | O ramo paralelo (P0.8b) trouxe um segundo `MembershipPolicy`, colidindo com o do registro | A do ramo foi renomeada para `GovernancePolicy` (era a nova); nenhum teste antigo foi tocado. Renomear a antiga teria quebrado `organism.py` e ~35 referências |
| D16 | **Merge do ramo paralelo foi 100 % aditivo** | Os dois ramos partiram do mesmo base P0.7 | Medido antes de copiar: zero linhas removidas em `organism.py`, `byzantine.py`, `dna.py`. Onde divergiram (`registry_confirmation_envelope`, `persistence.py`, `__init__.py`) prevaleceu a versão do repositório |
| D17 | **Anti-entropia é explícita, nunca periódica** | O autor proíbe replicação automática; a sincronização só pode existir como ato deliberado | `synchronize()` vive só em `anti_entropy*.py` e só roda quando chamado. Nenhum timer, nenhuma rotina em fundo, nenhum `NCAPAntiEntropySession` fora das entradas explícitas. Verificado por grep na P0.8c e registrado no §D do roadmap |
| D18 | **Duas séries de rótulos no roadmap (`P0.x` concluído, `E1…E4` a executar)** | O ramo paralelo numerou suas próprias rodadas `P0.9`, `P1.0` … `P1.8`, criando duas colisões ativas (`P0.9`, `P1.0`, `P1.1`) entre documentos dentro da mesma pasta `docs/` | 53 rótulos renumerados em 7 documentos; a série concluída ficou intacta por ser imutável. Convencão: `P0.x`/`P1.x` sem qualificador é do repositório, os do ramo são citados como *"ramo P1.8"* |

---

## 8. Limites de segurança

Válidos para **todas** as rodadas futuras:

- sem auto-instalação, sem persistência não autorizada;
- sem replicação automática entre máquinas;
- sem ocultação nem ICMP como **canal do sistema**: desde a P0.8 existem
  esteganografia, ICMP e varredura apenas como ferramentas de laboratório em
  `ncap_p0/channels/`, atrás de `ChannelAuthorization` nomeada (operador +
  propósito), com alcance host a host, sem CIDR/curinga, e auditoria
  obrigatória em cada operação — inclusive as recusadas. Ver
  `docs/CANAIS_EXPERIMENTAIS.md`;
- nenhum experimento da hipótese pode usar canal experimental como evidência;
- lista explícita de dispositivos permitidos;
- limites de CPU, memória, largura de banda e saltos;
- logs estruturados e desligamento global.

"Autônomo" neste projeto significa: **capaz de operar localmente depois que um
administrador o inicia**. Não significa instalar-se, esconder-se ou propagar-se.

---

## 9. Dívida técnica conhecida

Registrar aqui toda dívida identificada; zerar ou justificar a cada rodada.

| Item | Impacto | Rodada-alvo |
|---|---|---|
| Mensagens organizacionais (`GROUP_PROPOSE`, `TASK_OFFER`, `TASK_BID`, …) foram desenhadas mas **não implementadas** | O mercado de tarefas por competência ainda é local, não distribuído | E1 |
| Não havia CI — agora existe (`.github/workflows/ci.yml`, 13/10/2026) | — | P0.8 (ampliar) |
| Não há benchmark de desempenho | Não sabemos custo por inferência nem por evento | E2 |
| Persistência sem modo em memória | Testes de organização dependem de arquivos temporários | E1 |
| Sem cobertura de código medida | Não sabemos o que não está testado | P0.8 |
| Identidade e chaves sem rotação/revogação | ~~resolvido~~ — revogação (P0.8) e rotação com sobreposição (P0.8b) entregues | — |
| Envelope sempre JSON | Pesado para ESP32 | E2/E4 |
| README e docs dividem parte do conteúdo | Risco de divergência | contínuo |
| Votos de `GovernedAction` são `member_id` em **string**, sem prova criptográfica | Um chamador malicioso vota por qualquer membro local — ~~fechado no caminho de reconfiguração~~ (`vote()` lança `unsigned vote disabled`, P0.8c); **resta** `GovernanceEngine.confirm()` das ações comuns | E1 |
| `commit()` do `JointConsensusManager` grava o SQLite **antes** de validar no ledger em memória | Os dois stores podem divergir numa falha no meio | E1 |
| `OrganismDNA.append()` confia nos certificados regionais **por valor**, sem rever as assinaturas | Certificado forjado seria aceito pelo log | E1 |
| Experimentos de BFT usam `uuid4()` no `proposal_id` | `proof_digest`/`dna_head` mudam a cada execução — evidência não reproduzível byte a byte | E1 |
| Consenso em **processo único** (um processo assina por todos os validadores) | Nada foi validado com latência, perda ou falha real | E1 |
| `NewViewCertificate` não carrega assinaturas (só `voters`) | Terceiro não consegue verificar a troca de visão | E1 |
| ~~Roadmap com **4 colisões de numeração** contra o ramo paralelo~~ | **Resolvido na P0.8c**: série `E1…E4` criada; 53 rótulos renumerados. Sobra a sobreposição histórica `P0.8`, tratada por convenção de escrita (D18) | — |
| ~~Cursor de paginação **não é vinculado ao solicitante** (P0.8c)~~ | **Resolvido (E1-T0, 15/10/2026)**: cursor embute `requester_replica_id`; `_decode_cursor` valida contra o `sender_id` autenticado | — |
| Cursor de paginação embute a lista **inteira** de `message_id` | Token cresce linearmente com o inventário | E2 |
| `LlamaCppClient` do `ncap_brain` nunca testado contra servidor real | Só o stub determinístico foi exercitado | E1 |
| ~~Aprovação humana no `PolicyGate` é stub (auto-resposta)~~ | **Resolvido (E1-HW/Fase 6, 15/10/2026)**: `HumanApprovalStore` persistente (one-shot por fingerprint, TTL, `NCAP_APPROVAL_DB`); servidor sempre ativa; E2E real com LED físico via `POST /v1/brain/approve` | — |
| ~~Integração hardware do `ncap_brain` nunca executada em máquina real~~ | **Resolvido (E1-HW, 15/10/2026)**: firmware `ncap_cell` na placa COM4 + modo ADB direto no `PhoneBridge`; 5 defeitos do `ToolGateway` corrigidos (dict, `await` em síncrono, connect lazy, `ok:false` honesto, status real); E2E com evidência medida | — |
| `vcc_mv` via bandgap interno (1,1 V) **sem calibração individual** | Leitura real mas com tolerância do bandgap (±10%): mediu 5209 mV numa placa USB de 5 V | contínuo |
| Tocha/lights do Motorola **indisponível** via shell (`cmd lights` inexistente) | Atuação do telefone limitada a tela on/off | E1 |
| `SensorAdapter` e `ArduinoInterface` podem disputar a mesma porta serial | Hoje o adapter é passivo (só cache); com listener ativo, definir prioridade/posse da porta | E1 |

---

## 10. Comandos de trabalho

```bash
# ambiente
python -m pip install -r requirements.txt
python -m pip install -e '.[validation]'      # opcional

# verificação obrigatória
python -m unittest discover -s tests -v

# cérebro central (ncap_brain) — pacote separado, instalável com pip install -e ncap_brain
cd ncap_brain
python -m pytest tests -v                       # 114 testes (domínio, planner, política, governança, API, hardware, memória, aprovações)
python -m ncap_brain.main                       # sobe a API em http://127.0.0.1:8090
# NCAP_MODEL_TYPE=stub (padrão) ou NCAP_MODEL_TYPE=llama_cpp + NCAP_MODEL_PATH p/ GGUF real

# demonstrações
python -m ncap_p0 --cells 16 --seed 42 --latency-ms 5 --loss-rate 0
python -m ncap_p0 --cells 16 --seed 42 --latency-ms 20 --loss-rate 0.10
python -m experiments.group_formation
python -m experiments.region_formation
python -m experiments.organism_registry
python -m experiments.persistent_registry
python -m experiments.distributed_confirmation
python -m experiments.governance_lifecycle
python -m experiments.regional_bft_dna
python -m experiments.view_change
python -m experiments.equivocation_proof
python -m experiments.persistent_evidence
python -m experiments.governance_partition
python -m experiments.joint_reconfiguration
python -m experiments.anti_entropy_joint
python -m experiments.anti_entropy_ncap
```
