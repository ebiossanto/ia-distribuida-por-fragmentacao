# Documento de continuidade

> Objetivo: qualquer pessoa (incluindo um eu futuro sem memória do projeto)
> **retomar o trabalho em menos de 15 minutos**, sem perguntas.

**Última verificação:** 15/10/2026 — suítes verdes (**186 testes core + 114
testes brain**) e **hardware físico real em operação**: placa Arduino no COM4
(LED pin 13 + telemetria) e smartphone Motorola via ADB (bateria/uptime/tela),
com evidência real produzida pela API `/v1/brain/chat` e **aprovação humana
governando o LED físico** via `POST /v1/brain/approve` (ver §8).

---

## 1. Onde paramos

A rodada **P0.8c está concluída e validada**. O projeto saiu da fase de desenho e
entrou na fase de infraestrutura consolidada **com governança, consenso e
sincronização entre réplicas**:

```text
✔ Célula neural mínima funcionando e testada
✔ Protocolo de mensagens com autenticação, TTL, saltos e deduplicação
✔ Entrega confiável com ACK, retransmissão e recuperação de partição
✔ Auto-organização: perfis → grupos → regiões → divisão/fusão
✔ Registro replicado sem controlador central (gossip + quorum de degradação)
✔ Persistência transacional com rollback e outbox
✔ Identidade criptográfica individual e relógio lógico
✔ Confirmação distribuída de eventos críticos
✔ Governança: política de membros versionada/assinada, estados
  PENDING/CONFIRMED/REJECTED/EXPIRED, quorum por evento e tranca estrutural
✔ Comitê regional BFT (2f+1), DNA constitucional e mudança de visão
✔ Prova de equivocação persistente e verificável por terceiros
✔ Governança com journal SQLite transacional + reconfiguração conjunta
✔ Cada versão da política é assinada com Ed25519
✔ Rotação de chave com janela de sobreposição entre chaves
✔ Votos de reconfiguração assinados (o caminho sem assinatura foi removido)
✔ Reconfiguração pendente restaurada após reinício
✔ Sincronização NCAP explícita entre réplicas (anti-entropia + paginação
  com cursor opaco assinado)
✔ Canais experimentais (estego, ICMP, varredura explícita) auditados

✘ Nenhum modelo treinado          ✘ Nenhuma rede real (tudo em processo único)
✘ Nenhum aprendizado conjunto     ✘ Nenhum hardware
```

**A infraestrutura para experimentar a hipótese existe. O que falta é colocar
aprendizado real dentro dela.** Essa é a mudança de fase que o ROADMAP descreve.

---

## 2. Ambiente verificado

| Item | Valor observado |
|---|---|
| Sistema | Windows (PowerShell) |
| Python | 3.12.10 |
| git | 2.55.0 |
| Dependência | `cryptography` 50.0.2 (`pip install -r requirements.txt`) |
| Testes | `Ran 186 tests … OK` |
| Experimentos | 14 de 14 executando e emitindo JSON |
| Demo principal | `python -m ncap_p0 --cells 16 --seed 42` OK |

Nenhum serviço externo é necessário: **sem banco de servidor, sem broker, sem
internet** para rodar tudo o que está pronto.

---

## 3. Como retomar (primeiros 15 minutos)

```bash
# 1. clonar
git clone <url-do-repositorio>.git
cd ia-distribuida-por-fragmentacao

# 2. dependências (uma só)
python -m pip install -r requirements.txt

# 3. provar que o ambiente está íntegro
python -m unittest discover -s tests -v
#   esperado: Ran 186 tests ... OK

# 4. ver o sistema de pé
python -m ncap_p0 --cells 16 --seed 42
python -m experiments.governance_lifecycle
python -m experiments.joint_reconfiguration
#   esperado: ... "quorum_fechado": true   e   "both_quorums": "CONFIRMED"
#   (em joint_reconfiguration: "old_quorum_only": "PENDING" e
#    "old_votes": ["a","b","c"] — voto não assinado é rejeitado)
```

Se os passos 3 e 4 passarem, o repositório está saudável e você pode ir direto
para `ROADMAP.md` e começar a rodada **E1**.

### Checagem de sanidade adicional

```bash
python -m experiments.group_formation
python -m experiments.region_formation
python -m experiments.organism_registry
python -m experiments.persistent_registry
python -m experiments.distributed_confirmation
python -m experiments.regional_bft_dna
python -m experiments.view_change
python -m experiments.equivocation_proof
python -m experiments.persistent_evidence
python -m experiments.governance_partition
python -m experiments.anti_entropy_joint
python -m experiments.anti_entropy_ncap
```

Todos devem terminar com JSON válido (último caractere `}`).

---

## 4. Fonte da verdade

| Pergunta | Onde olhar |
|---|---|
| O que o projeto é? | `README.md` |
| O que fazer agora? | `docs/ROADMAP.md` |
| Como o código é organizado? | `docs/DESENVOLVIMENTO.md` |
| O que já foi entregue? | `CHANGELOG.md` |
| Como uma rodada se fecha? | `docs/DESENVOLVIMENTO.md` → "Ciclo padrão" |
| Especificação de uma rodada antiga | `docs/<NOME>.md` |
| Ideia original e diário de pesquisa | `historico/ideia/` |
| Pacotes entregues por rodada | `historico/pacotes/ncap-p0*.zip` |
| Evidências de execução | `historico/demonstracoes/*.json` |

Se um documento e o código divergirem, **o código manda** e o documento é corrigido
na mesma rodada.

---

## 5. Checklist de continuidade

Antes de escrever a primeira linha da próxima rodada:

- [ ] Repositório clonado e dependência instalada
- [ ] 186 testes verdes
- [ ] Demonstração principal executa
- [ ] `CHANGELOG.md` lido até o fim (entender o que existe)
- [ ] `ROADMAP.md` — rodada atual identificada e tarefas copiadas
- [ ] Branch da rodada criada: `git checkout -b rodada/e1`
- [ ] Data e ambiente anotados no topo de `CONTINUIDADE.md`

Ao **fechar** a rodada:

- [ ] Os 8 passos do ciclo padrão concluídos
- [ ] Suíte verde (novo número de testes registrado no `CHANGELOG.md`)
- [ ] Experimento novo executado e JSON salvo em `historico/demonstracoes/`
- [ ] Pacote `.zip` salvo em `historico/pacotes/`
- [ ] `README.md`, `CHANGELOG.md`, `ROADMAP.md` e doc da rodada atualizados
- [ ] Tag da rodada criada (`P0.x` para séries concluídas, `E n` para as novas)
- [ ] Este documento atualizado (data, números, ambiente)

---

## 6. Pendências que bloqueiam o próximo passo

Nenhuma pendência **bloqueia** o início da E1. As que existem estão listadas em
`CHANGELOG.md` → "Dívida técnica aberta" e em `DESENVOLVIMENTO.md`. As mais
relevantes para quem retoma:

1. ~~**Rotação de chave com sobreposição**~~ — **entregue na P0.8b**
   (`rotate_key(overlap_seconds=...)`).
2. ~~**Transportar votos assinados pelo NCAP** (pendência nº 3)~~ —
   **fecha em partes na P0.8b/P0.8c.** O caminho de **reconfiguração conjunta**
   já exige voto assinado (`vote()` lança `unsigned vote disabled`) e a
   sincronização NCAP é assinada. **Resta aberto**: `GovernanceEngine.confirm()`
   de ações comuns (`REGION_SPLIT`, …) continua aceitando `member_id` em string.
3. **O consenso continua em processo único** — um processo assina em nome de
   todos os validadores. A validação com latência, perda e falhas reais é a
   E1.
4. **As mensagens organizacionais desenhadas (`TASK_OFFER`, `TASK_BID`,
   `GROUP_PROPOSE`, …) não foram implementadas.** O planejamento está no diário
   original (`historico/ideia/`); a implementação é tarefa da E1.
5. ~~**Renumerar o roadmap**~~ — **feito na própria P0.8c**: 53 rótulos
   renumerados; as próximas rodadas agora são **E1…E4** (ver `ROADMAP.md` →
   "Sobre a numeração"). Sobra a sobreposição histórica `P0.8`, resolvida por
   convenção de escrita (rótulos do ramo sempre citados como *"ramo P0.8"*).

---

## 7. Riscos e decisões que não podem ser esquecidas

- **Chave HMAC compartilhada** ainda autentica mensagens operacionais do runtime;
  os eventos organizacionais já usam Ed25519. Antes de qualquer ambiente real,
  unificar. Revogação (P0.8) e rotação com sobreposição (P0.8b) já existem na
  política de membros.
- **Existem duas políticas de membros com nomes diferentes, de propósito.**
  `MembershipPolicy` (`membership.py`) é a declaração assinada de réplicas do
  registro do organismo; `GovernancePolicy` (`governance.py`) é a política
  versionada com quorum por evento do motor de governança. A colisão de nome
  original foi resolvida renomeando a segunda, para não quebrar nenhum teste.
- **Canais experimentais são ferramentas, não recursos do sistema.**
  Esteganografia, ICMP e varredura explícita existem desde a P0.8 em
  `ncap_p0/channels/`, atrás de `ChannelAuthorization` nomeada e auditável. Elas
  **não** podem ser usadas como evidência da hipótese central, e nada no núcleo
  as importa. Auto-instalação e replicação automática seguem fora de escopo.
- **A hipótese não foi provada nem refutada.** Hoje temos infraestrutura testada,
  não evidência de inteligência emergente. Qualquer afirmação pública do projeto
  deve refletir isso.
- **`now=` explícito e semente fixa** não são detalhes: são o que torna as
  evidências comparáveis entre rodadas.
- **O cursor de paginação já é vinculado ao solicitante** (T0 da E1,
  concluído em 15/10/2026). Antes qualquer token capturado era reproduzível
  durante 5 minutos; agora o cursor assinado embute `requester_replica_id` e
  `_decode_cursor` valida contra o `sender_id` autenticado da requisição.
- **Anti-entropia é explícita, nunca periódica.** `synchronize()` só existe em
  `anti_entropy*.py` e só roda quando chamado; nenhuma rotina em fundo, nenhum
  timer, nenhuma replicação automática. Isso é decisão de projeto (§D do
  roadmap), não pendência de implementação.

---

## 8. Histórico de continuidade

| Data | Rodada | Sitação | Verificação |
|---|---|---|---|
| 15/10/2026 | E1-HW + Brain Fase 6 | Aprovação humana persistente: `HumanApprovalStore` (estados PENDING/APPROVED/REJECTED/EXPIRED/CONSUMED, one-shot por fingerprint SHA-256, TTL, `NCAP_APPROVAL_DB`), orquestrador para em `awaiting_approval` e `POST /v1/brain/approve` decide; E2E real: LED físico ligado e desligado pela API com `pin_state` HIGH/LOW confirmado | 186 core OK, 114 brain OK |
| 15/10/2026 | E1-HW + Brain Fase 5 | Hardware físico real: firmware `ncap_cell` enviado à placa COM4 (LED pin 13 com leitura de volta do pino + telemetria uptime/RAM/Vcc, respostas honestas `ok:false`); `PhoneBridge` modo ADB direto (bateria/uptime/tela reais do Motorola); `ToolGateway` corrigido (dict do adapter, chamadas síncronas, connect lazy, `ok:false` honesto, status com fontes reais); memória operacional e **episódica SQLite** (`NCAP_EPISODIC_DB`) por sessão | 186 core OK, 88 brain OK, validação real E2E com evidência medida |
| 15/10/2026 | E1-T0 + Brain Fase 1-2 | Cursor de paginação vinculado ao solicitante (dívida P0.8c liquidada); pacote `ncap_brain` integrado ao repositório canônico com API `/v1/brain/chat` end-to-end (stub) e `PolicyGate` integrado ao `GovernanceEngine`; Desktop consolidado em uma única árvore | 186 testes core OK, 44 testes brain OK |
| 14/10/2026 | P0.8c | Votos de reconfiguração assinados, anti-entropia e sincronização NCAP integrados do ramo (P1.4–P1.8); roadmap renumerado para a série **E1…E4** | 186 testes OK, 14 experimentos OK |
| 14/10/2026 | P0.8b | Camada BFT, DNA, evidência e governança persistente integradas do ramo paralelo; assinatura de versões de política e rotação com sobreposição entregues | 163 testes OK, 12 experimentos OK |
| 14/10/2026 | P0.8 | Governança concluída; canais experimentais incluídos | 94 testes OK, 6 experimentos OK |
| 13/10/2026 | P0.7 | Concluída; repositório e docs criados | 41 testes OK, 5 experimentos OK |
| (anterior) | P0 – P0.6 | Concluídas | 6 → 31 testes (ver `CHANGELOG.md`) |

*Atualize esta tabela a cada fechamento de rodada.*
