# Changelog

Formato inspirado em [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/).
Todas as versões são experimentos de pesquisa (prefixo `P0.x`) e seguem a hipótese do projeto.

## [P0.8b] — camada BFT, evidência e governança persistente (versão atual)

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
- Consenso ainda em processo único; a validação em rede real é a P0.9.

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
- Rotação de chave com sobreposição de duas chaves válidas: adiada para a P0.9
  (a sobreposição só é mensurável com mensagens em trânsito entre processos). A
  revogação está entregue. **→ Resolvido na P0.8b** (`rotate_key(overlap_seconds=...)`).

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
