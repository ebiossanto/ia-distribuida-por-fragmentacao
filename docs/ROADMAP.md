# Roadmap — próximos passos e afazeres

> Este é o documento de **orientação de evolução**. Diz o que fazer, em que ordem,
> com qual entrega e como saber que cada rodada terminou.
> Estado na entrada deste roadmap: **P0.8c concluída (186 testes verdes)**.

### Sobre a numeração

Este roadmap já teve **duas séries de rótulos**:

| Séries | Significado |
|---|---|
| **P0 … P0.8c** | Rodadas **concluídas** — série original do repositório, imutável (tags `P0.7`, `P0.8`, `P0.8b`, `P0.8c`). |
| **E1 … E4** | Rodadas **a executar** — série nova, criada em 14/10/2026 para não colidir com o ramo paralelo do autor. |

**Por que E:** o ramo paralelo (gerado fora deste repositório) numerou suas próprias
rodadas `P0.8`, `P0.9`, `P1.0` … `P1.8` — os mesmos rótulos que este roadmap usava
para os próximos passos. Dois documentos dentro de `docs/` passaram a dizer
`P0.9` para coisas diferentes. **Convenciona-se:** os rótulos `P0.x`/`P1.x` citados
sem qualificador referem-se **a este repositório**; os do ramo paralelo são sempre
citados como *"ramo P1.8"* (o doc `CONSENSO_BIZANTINO_E_DNA.md`, vindo do ramo,
conserva os rótulos originais dele).

---

## Como ler

- **§A — Afazeres imediatos:** o que fazer nas próximas horas/sessões, antes de
  qualquer código novo. É o "desaniversário" do projeto.
- **§B — Rodadas de evolução:** cada rodada tem objetivo, tarefas, entregáveis,
  critérios de aceite e esforço. Execute **uma por vez**, na ordem.
- **§C — Tarefas permanentes:** valem em toda rodada.
- **§D — Não fazer:** escopo explicitamente excluído.

Regra de ouro: **uma rodada só fecha com os 8 passos do ciclo padrão**
(`DESENVOLVIMENTO.md` → §5).

---

## §A — Afazeres imediatos (curto prazo)

Nenhum requer código novo. Todos exigem cerca de **1 sessão de trabalho**.

- [x] **A1. Confirmar o ambiente** — instalar `requirements.txt`, rodar
      `python -m unittest discover -s tests -v`, esperar `Ran 41 tests ... OK`.
      Registrar data/versões em `CONTINUIDADE.md` §2. *(concluído em 13/10/2026)*
- [x] **A2. Criar o repositório privado e publicar** — já feito neste ciclo de
      trabalho; verificar que `git log` mostra o commit inicial e que a tag `P0.7`
      existe. *(concluído em 13/10/2026)*
- [x] **A3. Ligar o CI mínimo** — workflow GitHub Actions que roda a suíte em
      Python 3.10, 3.11 e 3.12 a cada push (tarefa da P0.8, mas pode sair hoje).
      *(concluído em 13/10/2026 — `.github/workflows/ci.yml`)*
- [ ] **A4. Medir cobertura** — `coverage run -m unittest discover -s tests` e
      anotar o percentual em `DESENVOLVIMENTO.md` §9 (linha de dívida técnica).
- [ ] **A5. Padronizar as evidências** — mover as saídas JSON avulsas para
      `historico/demonstracoes/` com nome `"<rodada>_<experimento>.json"` e
      registrar no CHANGELOG.
- [ ] **A6. Inventário de mensagens desenhadas × implementadas** — extrair do
      diário original (`historico/ideia/`) todos os tipos de mensagem projetados
      (`GROUP_PROPOSE`, `TASK_OFFER`, `TASK_BID`, `REGION_PROPOSE`, `LOAD_UPDATE`, …)
      e criar a tabela "desenhado / implementado / rodada-alvo" em
      `docs/NCAP_0.2_ESPECIFICACAO.md`.
- [ ] **A7. Revisar hipótese e métricas** — reler a hipótese revisada e as
      sub-hipóteses 1–7, e escrever em um documento **como cada uma será medida**
      (é o pré-requisito científico da E2).
- [ ] **A8. Definir "célula física" mínima** — orçamento de RAM, flash, tempo de
      inferência e watts que a célula E4 deve respeitar.

---

## §B — Rodadas de evolução

### Quadro-resumo

| Ordem | Rodada | Tema | Esforço | Desbloqueia |
|---|---|---|---|---|
| ✔ | ~~**P0.8**~~ | ~~Governança de eventos e chaves~~ *(concluída 14/10/2026)* | 1 sessão | Mudanças estruturais seguras |
| ✔ | ~~**P0.8b**~~ | ~~Camada BFT, evidência e governança persistente~~ *(concluída 14/10/2026)* | 1 sessão | Consenso regional e prova verificável |
| ✔ | ~~**P0.8c**~~ | ~~Votos assinados, anti-entropia e sincronização NCAP~~ *(concluída 14/10/2026)* | 1 sessão | Replicação explícita e confirmação durável |
| 1 | **E1** | Transporte real (mDNS + MQTT) e mercado de tarefas | 2–3 sessões | Múltiplos processos / máquinas |
| 2 | **E2** | Escalabilidade e métricas | 2 sessões | Evidência quantitativa |
| 3 | **E3** | Aprendizado distribuído | 3 sessões | Resposta à hipótese |
| 4 | **E4** | Hardware: C++/Rust + ESP32 | ≥ 4 sessões | Célula no mundo real |

---

### P0.8 — Governança de eventos, membros e chaves

**Objetivo.** Transformar a confirmação distribuída num protocolo de decisão
**explícito e auditável**: quem pode participar, qual o estado de cada votação,
quanto vale cada tipo de evento e o que acontece quando a configuração muda.

**Por quê.** O P0.7 prova que réplicas distintas reconheceram um evento. Ele ainda
não diz quem *pode* reconhecer, nem o que fazer quando uma chave é comprometida ou
um membro sai. Sem isso, nenhuma mudança estrutural (divisão, fusão, substituição)
pode ser considerada confiável.

**Tarefas**

- [x] T1. **Política de membros versionada** — `MembershipPolicy` com versão,
      lista de réplicas autorizadas, quorum por tipo de evento, encadeamento por
      digest e assinatura Ed25519. *(concluído em 14/10/2026)*
- [x] T2. **Estados formais de confirmação** — `PENDING → CONFIRMED | REJECTED |
      EXPIRED`, persistidos em SQLite e expostos por `confirmation_status()`.
      *(concluído em 14/10/2026)*
- [x] T3. **Quorum configurável por tipo de evento** — mapa
      `event_type → required_quorum` na política, limitado ao nº de membros
      ativos. *(concluído em 14/10/2026)*
- [x] T4. **Rotação e revogação de chaves** — revogação **entregue** em 14/10
      (`with_revoked`, elegibilidade imediata); rotação **entregue na P0.8b**
      (`rotate_key(overlap_seconds=...)`), com janela durante a qual as duas
      chaves são aceitas e expiração automática da antiga. *(concluído em
      14/10/2026)*
- [x] T5. **Tranca estrutural** — `REGION_SPLIT`, `REGION_MERGE` e
      `SUBSTITUTION_CREATED` só são **efetivados** após `confirmed == True`;
      até lá ficam `PENDING` e reversíveis. *(concluído em 14/10/2026)*
- [x] T6. **Testes de adversidade** — partição durante a votação; voto
      duplicado; voto conflitante; chave revogada votando; política alterada no
      meio da votação; voto de membro revogado vindo por snapshot; quorum não
      atingido antes do `EXPIRED`. *(concluído em 14/10/2026)*
- [x] T7. **CI** — GitHub Actions com matriz Python 3.10/3.11/3.12.
      *(entregue fora de ordem em 13/10/2026 — resta ampliar com cobertura e lint)*
- [x] T8. **Canais experimentais** *(entregue fora de escopo, a pedido do autor,
      em 14/10/2026)* — esteganografia, ICMP e varredura explícita em
      `ncap_p0/channels/`, todos atrás de `ChannelAuthorization` auditável.
      Ver `docs/CANAIS_EXPERIMENTAIS.md`.

**Entregáveis**
`docs/GOVERNANCIA_EVENTOS.md` · `ncap_p0/organization/membership.py` ·
`tests/test_membership_and_governance.py` · `experiments/governance_lifecycle.py`
· CHANGELOG, README, ROADMAP atualizados · tag `P0.8`.

**Critérios de aceite — todos cumpridos em 14/10/2026**
1. Suíte verde com ≥ 55 testes → **94 testes**.
2. Nenhuma operação estrutural efetivada sem quorum confirmado → tranca
   `PendingChange` em `SUBSTITUTION_CREATED`, `REGION_SPLIT`, `REGION_MERGE`.
3. Chave revogada tem qualquer mensagem rejeitada em teste →
   `test_revoked_member_cannot_vote`, `test_non_member_event_is_rejected`.
4. Existe caminho de teste para `EXPIRED` e `REJECTED` →
   `test_expired_change_is_never_applied`, `test_rejected_change_never_takes_effect`.

**Riscos.** Escalar a matriz de testes; manter compatibilidade com o envelope 0.1.

---

### P0.8b — Camada BFT, evidência e governança persistente

**Objetivo.** Integrar no repositório o ramo de consenso bizantino que o autor
desenvolveu paralelamente (pacotes `ncap-p0.8` … `ncap-p1.3`) e fechar as duas
pendências de segurança que ele próprio listou no diário de desenvolvimento:
**assinar cada versão da política** e **rotação com sobreposição de chaves**.

**Por quê.** Até aqui o organismo sabia *quem* podia votar (P0.8), mas não
*como* votar de forma tolerante a falhas bizantinas, nem *provar* que um
comportamento má ocorreu. A camada BFT dá o comitê regional; a evidência dá a
prova; a governança persistente dá o journal transacional. Sem assinatura nas
versões da política, o journal autenticava *sequência* mas não *autor*.

**Origem do código.** Os módulos BFT/evidência/governança vieram do ramo
paralelo do autor e foram **mergeados como aditivos** — medição contra o base
P0.7: zero linhas removidas em `organism.py`, `byzantine.py`, `dna.py`,
`persistence.py`, `event_envelope.py` e `__init__.py`. Onde os dois ramos
conflitaram, prevaleceu a versão do repositório:

| Conflito | Resolução |
|---|---|
| `MembershipPolicy` existe nos dois ramos | Ramo paralelo renomeado para **`GovernancePolicy`**; `MembershipPolicy` continua sendo a declaração assinada de réplicas do registro |
| `registry_confirmation_envelope` | Mantida a versão do repo (aceita `CONFIRM` **e** `REJECT`) |
| `protocol.MESSAGE_TYPES` | Aditivo: `+ EQUIVOCATION_PROOF` |
| Tabelas SQLite | Disjuntas: repo (`confirmation_states`, `event_rejections`, `pending_changes`) + ramo (`byzantine_evidence`, `evidence_confirmations`) |

**Tarefas**

- [x] T1. **Comitê regional BFT** — `byzantine.py`: `f=⌊(n-1)/3⌋`,
      `quorum=2f+1`, mínimo 4 e máximo 31 validadores, votos PREPARE/COMMIT
      verificados um a um com Ed25519. *(concluído em 14/10/2026)*
- [x] T2. **DNA do organismo** — `dna.py`: log constitucional encadeado que só
      aceita mutações com certificados regionais de quorum. *(concluído em
      14/10/2026)*
- [x] T3. **Mudança de visão e equivocação** — `RegionalRoundManager` recupera
      líder silencioso/inválido/equivocador; `EquivocationProof` reconstruível
      e verificável por qualquer réplica. *(concluído em 14/10/2026)*
- [x] T4. **Registro persistente de evidência** — `evidence.py` + tabela
      `byzantine_evidence`: publica só prova válida, grava `REJECTED` com o
      erro quando inválida, deduplica por digest, sobrevive a restart.
      *(concluído em 14/10/2026)*
- [x] T5. **Governança versionada e persistente** — `governance.py` +
      `governance_persistence.py`: journal SQLite transacional, quorum por
      tipo de evento, ciclo `PENDING/CONFIRMED/REJECTED/EXPIRED`, barreiras em
      divisão/fusão/substituição. *(concluído em 14/10/2026)*
- [x] T6. **Reconfiguração conjunta** — `joint_consensus.py`: configuração
      antiga e candidata com eleitorados e quoruns **independentes**; só
      `CONFIRMED` quando **ambas** atingem quorum. *(concluído em 14/10/2026)*
- [x] T7. **Assinar cada versão da política** *(pendência nº 2 do diário)* —
      `sign_policy` / `verify_policy_signature` (Ed25519 sobre o conteúdo +
      digest da política); `MembershipLedger(trusted_keys=...)` recusa versão
      não assinada ou forjada em `apply()`. *(concluído em 14/10/2026)*
- [x] T8. **Rotação com sobreposição de duas chaves** *(pendência nº 7 do
      diário, encerra a T4 da P0.8)* — `rotate_key(overlap_seconds=...)`
      mantém a chave anterior aceita durante a janela de graça e a descarta
      quando ela fecha. *(concluído em 14/10/2026)*

**Entregáveis**
`docs/CONSENSO_BIZANTINO_E_DNA.md` · `docs/GOVERNANCA_MEMBROS_E_QUORUM.md` ·
`docs/PERSISTENCIA_GOVERNANCA_RECONFIGURACAO_CONJUNTA.md` ·
`ncap_p0/organization/{byzantine,dna,evidence,governance,governance_persistence,joint_consensus}.py`
· `tests/test_{byzantine_dna,view_change,equivocation_proof,evidence_registry,governance,governance_signing_and_rotation,joint_persistent_governance}.py`
· `experiments/{regional_bft_dna,view_change,equivocation_proof,persistent_evidence,governance_partition,joint_reconfiguration}.py`
· CHANGELOG, README, ROADMAP atualizados · tag `P0.8b`.

**Critérios de aceite — todos cumpridos em 14/10/2026**
1. Suíte verde com ≥ 140 testes → **163 testes** (94 → 163).
2. Nenhum teste antigo quebrado pelo merge → os 94 da P0.8 seguem verdes.
3. Versão de política sem assinatura é rejeitada em teste →
   `test_unsigned_genesis_is_refused_when_keys_are_configured`,
   `test_apply_rejects_unsigned_version`.
4. Assinatura adulterada é rejeitada → `test_tampered_member_breaks_signature`,
   `test_tampered_digest_breaks_signature`,
   `test_signature_cannot_be_reassigned_to_another_signer`.
5. Duas chaves válidas durante a janela e só a nova depois →
   `test_both_keys_are_accepted_during_the_grace_window`,
   `test_previous_key_expires_when_the_window_closes`.
6. Reconfiguração conjunta não efetiva com um único quorum →
   `test_old_quorum_alone_cannot_commit`,
   `test_new_quorum_alone_cannot_commit`.
7. Doze experimentos com exit 0; demo `python -m ncap_p0` com exit 0.

**Dívida técnica registrada nesta rodada**
- `GovernedAction.confirm()` aceita um `member_id` como **string**, sem prova
  criptográfica de que aquele membro votou (pendência nº 3 do diário:
  transportar propostas e votos pelo NCAP).
- `commit()` do `JointConsensusManager` grava o SQLite **antes** de validar no
  ledger em memória; os dois stores não compartilham transação.
- `OrganismDNA.append()` confia nos certificados regionais por valor, sem
  rever as assinaturas.
- Experimentos com `uuid4()` no `proposal_id` **não são reprodutíveis byte a
  byte** entre execuções (o `proof_digest` muda a cada rodada).
- Consenso ainda em **processo único**: um processo assina em nome de todos os
  validadores. A validação em rede real é a E1.

**Riscos.** ~~Renumerar o roadmap~~ — **resolvido na própria P0.8c**: as próximas
rodadas passaram a série `E1…E4` (ver "Sobre a numeração" no topo deste documento).
Resta uma única sobreposição histórica: `P0.8` significa governança aqui e camada
BFT no ramo; os rótulos do ramo são sempre citados como *"ramo P0.8"*.

---

### P0.8c — Votos assinados, anti-entropia e sincronização NCAP

**Objetivo.** Integrar o ramo `P1.4`…`P1.8` do autor e com isso **fechar a
pendência nº 3** do diário ("transportar propostas e votos pelo NCAP") no caminho
de reconfiguração, além de dar ao organismo **sincronização explícita entre
réplicas** que perdem estado.

**Por quê.** A P0.8b trouxe o consenso e a prova de má-fé, mas os votos ainda eram
`member_id` em string: qualquer chamador local votava por qualquer membro. E uma
réplica que reinicia perdia as ações pendentes. O ramo resolveu as duas coisas em
cinco rodadas.

**Origem do código.** Pacotes `ncap-p1.4` … `ncap-p1.8` do ramo paralelo,
mergeados sobre a P0.8b.

| Arquivo | Ação na integração |
|---|---|
| `joint_vote.py`, `anti_entropy.py`, `anti_entropy_ncap.py` | **Novos** — sem `MembershipPolicy`, sem conflito |
| `governance_persistence.py` | Substituído (tabela `joint_signed_votes`) + rename reaplicado (6×) + campos `signer_id`/`signature`/`previous_public_key` **reaplicados** |
| `joint_consensus.py` | Substituído (fluxo de voto assinado) + rename reaplicado (6×) |
| `protocol.py` | 4 tipos novos: `JOINT_CONFIG_VOTE`, `JOINT_SYNC_SUMMARY`, `JOINT_SYNC_REQUEST`, `JOINT_SYNC_RESPONSE` |
| `__init__.py` | Exportações somadas (mantidas as minhas) |
| `governance.py`, `persistence.py`, `organism.py`, `byzantine.py`, `dna.py` | **Mantidos os meus** — inalterados no ramo desde o P1.3 |
| `experiments/joint_reconfiguration.py` | Reescrito para a nova API (`vote()` foi desativado de propósito) |

**Tarefas**

- [x] T1. **Votos individuais assinados** *(fecha a pendência nº 3)* —
      `joint_vote.py`: envelope `JOINT_CONFIG_VOTE` assinado em Ed25519,
      validado por `verify_replica_envelope` + checagem de `signer mismatch`;
      `JointConsensusManager.vote()` **lança** `"unsigned vote disabled"`, ou
      seja, o caminho sem assinatura foi removido de fato. Tabela
      `joint_signed_votes` grava o envelope original. *(14/10/2026)*
- [x] T2. **Restauração de reconfiguração pendente** — ações e votos voltam
      após reinício; expiração respeitada na restauração. *(14/10/2026)*
- [x] T3. **Anti-entropia** — `anti_entropy.py`: comparação por `message_id`,
      transferência mínima, divergência da política candidata detectada **antes**
      do commit, ação desconhecida nunca criada implicitamente, idempotência.
      *(14/10/2026)*
- [x] T4. **Sincronização NCAP** — `anti_entropy_ncap.py`: três mensagens
      (`JOINT_SYNC_SUMMARY` → `REQUEST` → `RESPONSE`), correlação ponta a ponta,
      **todas assinadas e verificadas**, import idempotente, sessão de alto
      nível. *(14/10/2026)*
- [x] T5. **Paginação** — limites de lote, ordem determinística, proteção contra
      loop, vínculo ao pedido original, agrupamento por ação. *(14/10/2026)*
- [x] T6. **Cursor opaco assinado** — substitui o deslocamento numérico por
      token Ed25519 vinculado ao snapshot congelado, com digest, expiração de
      5 min, `batch_size` imutável e vínculo ao respondente. Resolve repetição/
      omissão de votos sob escrita concorrente. *(14/10/2026)*

**Entregáveis**
`ncap_p0/organization/{joint_vote,anti_entropy,anti_entropy_ncap}.py` ·
`tests/test_{joint_persistent_governance,anti_entropy_ncap,joint_anti_entropy}.py` ·
`experiments/{anti_entropy_joint,anti_entropy_ncap}.py` ·
`docs/{ANTI_ENTROPIA_RECONFIGURACAO,RESTAURACAO_VOTOS_CONJUNTOS_NCAP,RESUMOS_ANTI_ENTROPIA_NCAP}.md`
· CHANGELOG, README, ROADMAP, DESENVOLVIMENTO, CONTINUIDADE · renumeração do
roadmap · tag `P0.8c`.

**Critérios de aceite — todos cumpridos em 14/10/2026**
1. Suíte verde com ≥ 180 testes → **186 testes** (163 → 186).
2. Nenhum teste antigo quebrado → os 163 da P0.8b seguem verdes.
3. Caminho sem assinatura rejeitado em teste →
   `test_unsigned_votes_rejected` (lança `RuntimeError`).
4. Réplica reiniciada recupera a reconfiguração pendente com os envelopes
   → `test_pending_reconfiguration_survives_restart`.
5. Divergência de política detectada **antes** do commit
   → `test_divergence_detected_before_commit`.
6. Assinatura de cada mensagem de sincronismo conferida
   → `test_unsigned_sync_message_rejected`.
7. Cursor adulterado, expirado, trocado de pedido ou de respondente rejeitados
   → `test_tampered_cursor_rejected`, `test_expired_cursor_rejected`,
   `test_cursor_bound_to_request`, `test_cursor_signer_mismatch`.
8. 14 experimentos com exit 0; demo `python -m ncap_p0` com exit 0.
9. **Restrição do autor preservada**: nenhuma chamada a `synchronize()` dentro do
   núcleo — só nas entradas explícitas de `anti_entropy*.py`.

**Dívida técnica registrada nesta rodada**
- O cursor embute **a lista inteira** de `message_id` — cresce linearmente com o
  inventário. Próximo passo natural: persistir o snapshot no SQLite e emitir um
  `snapshot_id` curto.
- O cursor **não é vinculado ao solicitante**: só a `request_message_id`, a
  `correlation_id` e o `signer_id` do respondente. Hoje é inofensivo (processo
  único); **antes de ligar à rede em E1**, incluir o `replica_id` do solicitante,
  senão um token capturado é reproduzível durante 5 minutos.
- `GovernanceEngine.confirm()` **continua aceitando `member_id` em string** — a
  exigência de assinatura vale no caminho de reconfiguração conjunta, não nas
  ações de governança comuns (`REGION_SPLIT`, etc.).
- `OrganismDNA.append()` ainda não revalida as assinaturas dos certificados.
- Anti-entropia continua **explícita**; periodicidade/em fundo segue proibida (§D).

---

### E1 — Transporte real e mercado de tarefas

**Objetivo.** Sair do processo único: descoberta em rede local e mensageria real,
sem mudar o núcleo neural — provando que a camada de transporte é realmente
intercambiável.

**Por quê.** É o ponto em que o projeto deixa de ser simulador e passa a ser
**sistema distribuído de verdade**, com a mesma lógica de célula em cada processo.

**Tarefas**

- [ ] T0. **PRÉ-CONDIÇÃO DE SEGURANÇA — vincular o cursor ao solicitante**
      (dívida da P0.8c). O cursor opaco de paginação hoje embute
      `request_message_id`, `correlation_id` e `signer_id` do **respondente**,
      mas não o `replica_id` de **quem pediu**. Em processo único isso é
      inofensivo; com rede ligada, um token capturado é reproduzível durante
      5 minutos. Fazer isso **antes** de qualquer teste em rede real.
- [ ] T1. **Interface `Transport` concreta** — extrair a abstração já existente em
      `runtime.py` para `ncap_p0/transport/base.py` com `LoopbackTransport`,
      `UDPTransport`, `MQTTTransport`.
- [ ] T2. **Descoberta** — `_dncell._udp.local` via mDNS/DNS-SD (registro anuncia
      `id`, `proto`, `port`, `caps`, `model`; **nunca** pesos nem dados).
- [ ] T3. **MQTT 5 em laboratório isolado** — tópicos
      `dncn/v0/cells/{id}/inbox|events|heartbeat`, QoS 1, com broker próprio em
      contêiner; sem alcance fora da rede autorizada.
- [ ] T4. **Implementar mensagens organizacionais desenchadas** — `CAPABILITY_ADVERTISE`,
      `GROUP_PROPOSE/JOIN/LEAVE`, `TASK_OFFER/BID/ASSIGN`, `LOAD_UPDATE`
      (resolver a dívida da A6).
- [ ] T5. **Roteamento por competência com exploração controlada** — 85% melhor
      região / 10% alternativa / 5% exploração, restrito a tarefas de baixo risco.
- [ ] T6. **CBOR opcional** — formatador selecionável por config, para mensagens
      em dispositivo restrito.
- [ ] T7. **Persistência em memória opcional** (zerar dívida técnica).

**Entregáveis**
`docs/TRANSPORTE_E_DESCOBERTA.md` · pacote `ncap_p0/transport/` ·
`tests/test_transport_udp.py`, `tests/test_task_market.py` ·
`experiments/multi_process_pipeline.py` (≥ 3 processos na mesma máquina) · tag `E1`.

**Critérios de aceite**
1. Duas instâncias **de processos distintos** completam um pipeline de 3 estágios.
2. Descoberta automática e expiração funcionam sem registro em memória.
3. Teste de perda de broker não derruba as células (retentativa + dedup).
4. Suíte ≥ 200 testes.

**Riscos.** Broker fora do laboratório; portas abertas. Mitigação: lista de
dispositivos permitidos e bridge desabilitado.

---

### E2 — Escalabilidade e métricas

**Objetivo.** Responder: **com quantas células o modelo degrada, e a que custo?**

**Por quê.** Sem número não há ciência. É esta rodada que produz os dados que
decidem se o projeto segue ou não.

**Tarefas**

- [ ] T1. **Suíte de escala** — 100 / 1.000 / 10.000 células (processo único,
      transporte em memória), com tempo, pico de RAM e bytes por inferência.
- [ ] T2. **Plano de métricas formal** — acurácia, latência fim a fim, bytes por
      inferência, memória máxima, inferências/s, duplicações, tempo de recuperação,
      deriva por quantização, distância ao modelo centralizado.
- [ ] T3. **Experimentos 1–6 do plano original** — formação de grupos; surgimento
      de regiões; especialização ambiental; lesão e recuperação; plasticidade;
      organismo completo multimodal.
- [ ] T4. **Cenários de falha** — perda de 10%/30% das células, partição longa,
      latência assimétrica, mensagem corrompida em massa.
- [ ] T5. **Relatório de desempenho** — gráficos e tabela comparativa.

**Entregáveis**
`docs/METRICAS_E_ESCALABILIDADE.md` · `ncap_p0/benchmarks/` ·
`experiments/scale_suite.py` · `historico/demonstracoes/E2_scale_*.json` ·
relatório com números · tag `E2`.

**Critérios de aceite**
1. Curva de escalabilidade com ≥ 3 pontos por métrica.
2. Experimentos 1–6 executáveis com um comando cada.
3. Resultados reproduzíveis (mesma semente ⇒ mesmo JSON).

**Riscos.** Custo de CPU em 10.000 células; mitigar com execução em background e
limite de iterações.

---

### E3 — Aprendizado distribuído (o coração científico)

**Objetivo.** Pela primeira vez, as células **aprendem** e aprendem **juntas**.

**Por quê.** É o experimento que responde à hipótese central. Até aqui só
processávamos representações fixas.

**Tarefas**

- [ ] T1. **Treino local** — retropropagação na MLP 16-16-8 dentro da célula,
      com orçamento de gradiente por ciclo.
- [ ] T2. **Agregação entre vizinhos** — difusão de `ΔW`/resumo (FedAvg local),
      com versão de modelo, digest e aplicação idempotente.
- [ ] T3. **Consenso de modelo** — qual versão de pesos vale; rejeição de
      atualização de identidade não confiável (reaproveitar P0.7).
- [ ] T4. **Fragmentação real** — separar a rede em blocos/células por camada e
      medir a perda em relação ao modelo centralizado.
- [ ] T5. **Quantização** — pesos `int8`, medindo deriva de acurácia.
- [ ] T6. **Comparação controlada** — centralizado vs. distribuído vs.
      distribuído com perda/partição, sobre o mesmo conjunto de dados.

**Entregáveis**
`ncap_p0/learning/` · `docs/APRENDIZADO_DISTRIBUIDO.md` ·
`tests/test_learning_and_aggregation.py` · `experiments/learning_comparison.py`
· relatório respondendo à hipótese e às 7 sub-hipóteses · tag `E3`.

**Critérios de aceite**
1. Rede distribuída converge em pelo menos um problema real simples.
2. Diferença medida em relação ao centralizado documentada com número.
3. Atualização de identidade desconhecida é rejeitada.

**Riscos.** Não convergir. Mitigação: começar com problema linear separável e
ampliar gradualmente.

---

### E4 — Hardware: núcleo nativo e ESP32

**Objetivo.** A **primeira célula física**, dentro do orçamento definido na A8.

**Por quê.** A ideia original fala em microcontroladores; sem isto o projeto fica
sempre simulado.

**Tarefas**

- [ ] T1. **Núcleo de inferência em C++** (ou Rust) compatível com o formato de
      pesos do `model.py`, com teste de equivalência bit a bit contra Python.
- [ ] T2. **LiteRT/Micro ou MLP nativa** no ESP32; medir RAM, flash, latência e
      consumo.
- [ ] T3. **Pilha de transporte embarcada** — serial e UDP, mesmos tópicos/envelope.
- [ ] T4. **Formato binário de pesos** — `weights.bin` + `manifest.json` + hash,
      como previsto na anatomia da cápsula.
- [ ] T5. **Célula mista** — ESP32 + PC na mesma rede, pipeline atravessando o
      hardware.
- [ ] T6. **Limites rígidos** — CPU, memória, banda, saltos e desligamento
      global validados no dispositivo.

**Entregáveis**
`native/` · `docs/CAPSULA_EMBARCADA.md` · `experiments/hardware_pipeline.py`
· evidência de RAM/flash/latência · tag `E4`.

**Critérios de aceite**
1. Pipeline Python ↔ ESP32 completo e reproduzível.
2. Orçamento da A8 cumprido.
3. Nenhuma violação dos limites de segurança.

---

## §C — Tarefas permanentes (todas as rodadas)

- [ ] Suíte completa verde antes de qualquer commit.
- [ ] Teste de **rejeição** para toda nova validação.
- [ ] Experimento novo com saída JSON arquivada em `historico/demonstracoes/`.
- [ ] Pacote `.zip` da rodada em `historico/pacotes/`.
- [ ] Atualizar `CHANGELOG.md`, `README.md`, doc da rodada e este `ROADMAP.md`.
- [ ] Atualizar `CONTINUIDADE.md` (data, números, ambiente) e a tabela de histórico.
- [ ] Revisar `DESENVOLVIMENTO.md` §9 (dívida técnica: nova dívida registrada,
      dívida antiga resolvida ou justificada).
- [ ] Tag `P0.x`/`P1.x` no git.
- [ ] Confirmar que nada dos itens de §D entrou na rodada.

---

## §D — Fora de escopo (não fazer)

| Item | Motivo |
|---|---|
| Esteganografia / ICMP / varredura como **recursos do sistema** | Fora do protocolo. Desde 14/10/2026 existem apenas como **ferramentas de laboratório** em `ncap_p0/channels/`, atrás de `ChannelAuthorization` auditável — ver `docs/CANAIS_EXPERIMENTAIS.md`. Nenhum experimento da hipótese pode usar canal oculto como evidência |
| ICMP como **transporte principal** | Só descoberta/heartbeat entre peers declarados. O transporte principal continua TCP/UDP (E1) |
| Varredura ampla, CIDR, curinga ou descoberta automática da rede | O alcance é sempre uma lista escrita host a host pelo operador (teto de 32 hosts/16 portas) |
| Auto-instalação ou replicação automática | Fora da definição de "autônomo" |
| Persistência não autorizada | Somente com permissão do administrador |
| Qualquer operação silenciosa | Toda operação dos canais experimentais passa por `ChannelAuthorization.audit` |
| **Anti-entropia periódica, em fundo ou automática** | `synchronize()` **só roda quando é chamada** (D17). Não existe timer, rotina em fundo nem `NCAPAntiEntropySession` fora das entradas explícitas de `anti_entropy*.py`. A sincronização é um **ato deliberado** de uma réplica, auditável — não um serviço de manutenção |
| Consenso bizantino como pré-requisito | ~~Só se E2 mostrar necessidade real~~ — entregue de qualquer forma na P0.8b (`byzantine.py`), pois a reconfiguração de membros exige quorum robusto |
| LLMs no núcleo da célula | Viola o orçamento de tamanho |
| Fazer tudo ao mesmo tempo | **Uma rodada por vez, na ordem** |

---

## Critério de priorização

Se surgir uma nova ideia durante uma rodada, aplique esta árvore antes de desviar:

```text
1. Ela é necessária para o critério de aceite da rodada atual?
      SIM  → faz agora, dentro da rodada.
      NÃO  ↓
2. Ela desbloqueia a próxima rodada na ordem?
      SIM  → move para o topo de §A.
      NÃO  ↓
3. Ela responde diretamente à hipótese científica?
      SIM  → cria card para a rodada E3.
      NÃO  → registra em "ideias futuras" e segue a rodada atual.
```
