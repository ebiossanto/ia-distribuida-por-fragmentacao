# Governança de eventos, membros e chaves (P0.8)

> Estado: **concluída em 14/10/2026** · 94 testes verdes · experimento
> `python -m experiments.governance_lifecycle`

O P0.7 provou que réplicas **distintas** reconhecem o mesmo evento. Este
documento descreve o que foi adicionado para responder às perguntas que
faltavam: **quem pode participar**, **qual o estado de cada votação**, **quanto
vale cada tipo de evento** e **o que acontece quando a configuração muda no
meio do jogo**.

---

## 1. Três peças novas

| Peça | Arquivo | Papel |
|---|---|---|
| `MembershipPolicy` | `ncap_p0/organization/membership.py` | Quem é membro, com qual chave, com qual quorum |
| Estados de confirmação | `ncap_p0/organization/organism.py` | `PENDING → CONFIRMED \| REJECTED \| EXPIRED` |
| `PendingChange` (tranca) | `ncap_p0/organization/organism.py` | Retém o efeito de mudanças estruturais |

---

## 2. Política de membros

```python
from ncap_p0.organization import MembershipPolicy, sign_membership_policy

v1 = MembershipPolicy.declare(
    "organism-gov", identities,            # lista de ReplicaIdentity
    version=1, default_quorum=2,
    quorum_by_event={"REGION_SPLIT": 2, "SUBSTITUTION_CREATED": 3},
    confirmation_ttl_seconds=300)
```

Propriedades:

- **Versionada e encadeada.** Cada política carrega `previous_digest`; adotar uma
  versão exige que ela aponte para a vigente. A cadeia quebrada é recusada.
- **Assinada.** `sign_membership_policy` produz um envelope Ed25519. Só uma
  política assinada por **membro ativo** é aceita (`set_membership`).
- **Quorum por tipo de evento.** `quorum_by_event` cobre os tipos críticos;
  `default_quorum` cobre o resto. O quorum é limitado ao número de membros ativos.
- **Revogação.** `policy.with_revoked("replica-b")` devolve uma cópia com
  `status = REVOKED`; o membro deixa de ser **elegível** imediatamente.

### Dois modos

| Modo | Como entra | Elegibilidade | Quorum |
|---|---|---|---|
| **Não declarado** (compatível com P0.7) | Política sem membros | Qualquer identidade confiável | `confirmation_quorum` do construtor |
| **Declarado** | Após `set_membership` | Só membros ativos | `quorum_by_event` / `default_quorum` |

A primeira política pode ser adotada por qualquer identidade já confiável
(é o bootstrap); a partir daí, somente membros ativos.

> A política declarada também é a **raiz de confiança**: suas chaves são
> adicionadas a `trusted_identities`. Uma chave revogada continua *verificável*
> — mas seus votos são descartados pela elegibilidade, com erro explícito.

---

## 3. Estados de confirmação

```
                       +-- quorum de CONFIRM --> CONFIRMED  (efeito aplicado)
PENDING -- voto a voto +-- quorum de REJECT  --> REJECTED   (efeito nunca aplicado)
                       +-- prazo vencido     --> EXPIRED    (efeito nunca aplicado)
```

- `confirmation_status(event_id, now)` devolve
  `confirmers`, `rejections`, `count`, `quorum`, `confirmed`, `state`,
  `deadline` e `decided_at`.
- **Sem `now`** a consulta é leitura pura (não avalia expiração). Com `now`
  explícito ela também *varre* as pendências — a governança é sempre
  determinística e testável.
- Estados tomados são **pegajosos**: depois de decidido, a janela fecha
  (`confirmation window closed: CONFIRMED`).
- `REJECTED` e `EXPIRED` são alcançáveis por voto explícito
  (`create_confirmation(..., decision="REJECT")`) e por prazo
  (`confirmation_ttl_seconds`).
- Persistência: tabelas `confirmation_states` e `event_rejections`, gravadas na
  **mesma transação** que snapshot + evento + outbox.

---

## 4. Tranca estrutural

`SUBSTITUTION_CREATED`, `REGION_SPLIT` e `REGION_MERGE` **criam o evento e retêm
o efeito**:

```python
lease = replica.create_substitution("region-vision", now)   # lease.status == "PENDING"
assert replica.route_for("region-vision", now) == []         # não rota sem quorum

replica.propose_split("region-vision", [a, b], now=now)      # nada é publicado
```

O efeito só é aplicado quando `ingest_confirmation` fecha o quorum — ou em
qualquer varredura posterior (`refresh_governance(now)`, `route_for(now)`).

| Resultado | `PendingChange.state` | Efeito |
|---|---|---|
| `CONFIRMED` | `CONFIRMED` + `applied=True` | Lease vira `ACTIVE`; regiões são publicadas e as fontes viram `RETIRED` |
| `REJECTED` | `REJECTED` | Lease vira `REJECTED`; nada é publicado |
| `EXPIRED` | `EXPIRED` | Lease vira `EXPIRED`; nada é publicado |

**Mudança de comportamento em relação ao P0.7:** a concessão de substituição
*nasce* `PENDING`. Quem quiser o comportamento antigo (efeito imediato) define
`default_quorum=1`, o que faz a autora satisfazer o quorum sozinha.

Pendências são **locais** (persistidas em SQLite, não propagadas por gossip):
cada réplica decide com sua própria contagem de votos. Os *votos*, porém, são
propagados — e são filtrados pela elegibilidade vigente.

---

## 5. Adversidade coberta

| Cenário | Comportamento |
|---|---|
| Partição durante a votação | A mudança vira `EXPIRED` e nunca é aplicada |
| Voto duplicado | `ValueError: duplicate confirmer` |
| Mesmo membro votando CONF e depois REJECT | `ValueError: confirmer already voted differently` |
| Chave revogada votando | `ValueError: confirmation from non-member or revoked key` |
| Evento assinado por não-membro | `ValueError: event signed by non-member or revoked key` |
| Política alterada no meio da votação | Votos de quem saiu deixam de contar; decisão sem apoio volta a `PENDING` |
| Voto vindo por snapshot/gossip de membro revogado | Filtrado no `_restore_snapshot` |
| Votação encerrada | Votos tardios: `ValueError: confirmation window closed` |

---

## 6. Como auditar um evento

```python
status = replica.confirmation_status(event.event_id, now)
status["state"]      # PENDING | CONFIRMED | REJECTED | EXPIRED
status["deadline"]   # prazo ISO-8601 (Z)
status["decided_at"] # quando a decisão foi tomada
```

Eventos de auditoria emitidos pela governança:
`MEMBERSHIP_CHANGED`, `STRUCTURE_APPLIED`, `STRUCTURE_SKIPPED`,
`CONFIRMATION_REJECTED`, `CONFIRMATION_EXPIRED`.

---

## 7. O que ficou de fora

- ~~**Rotação de chave com sobreposição de duas chaves válidas** (T4 do roadmap)~~
  — **entregue na P0.8b** com `rotate_key(overlap_seconds=...)`: a chave anterior
  fica aceita durante a janela de graça e sai quando ela fecha. A revogação já
  tinha saído aqui, na P0.8.
- ~~**Consenso bizantino**~~ — **entregue na P0.8b** (`byzantine.py`, comitê
  regional `2f+1`) e reforçado na P0.8c. O quorum por tipo de evento desta
  rodada continua sendo o caminho usado pelas ações de governança comuns.
