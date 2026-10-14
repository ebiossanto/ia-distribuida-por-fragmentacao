# Documento de continuidade

> Objetivo: qualquer pessoa (incluindo um eu futuro sem memória do projeto)
> **retomar o trabalho em menos de 15 minutos**, sem perguntas.

**Última verificação:** 14/10/2026 — suíte completa verde (163 testes) e os 12
experimentos executando no ambiente descrito abaixo.

---

## 1. Onde paramos

A rodada **P0.8b está concluída e validada**. O projeto saiu da fase de desenho e
entrou na fase de infraestrutura consolidada **com governança e consenso**:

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
| Testes | `Ran 163 tests … OK` |
| Experimentos | 12 de 12 executando e emitindo JSON |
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
#   esperado: Ran 163 tests ... OK

# 4. ver o sistema de pé
python -m ncap_p0 --cells 16 --seed 42
python -m experiments.governance_lifecycle
python -m experiments.joint_reconfiguration
#   esperado: ... "quorum_fechado": true   e   "both_quorums": "CONFIRMED"
```

Se os passos 3 e 4 passarem, o repositório está saudável e você pode ir direto
para `ROADMAP.md` e começar a rodada **P0.9**.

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
- [ ] 163 testes verdes
- [ ] Demonstração principal executa
- [ ] `CHANGELOG.md` lido até o fim (entender o que existe)
- [ ] `ROADMAP.md` — rodada atual identificada e tarefas copiadas
- [ ] Branch da rodada criada: `git checkout -b rodada/p0.9`
- [ ] Data e ambiente anotados no topo de `CONTINUIDADE.md`

Ao **fechar** a rodada:

- [ ] Os 8 passos do ciclo padrão concluídos
- [ ] Suíte verde (novo número de testes registrado no `CHANGELOG.md`)
- [ ] Experimento novo executado e JSON salvo em `historico/demonstracoes/`
- [ ] Pacote `.zip` salvo em `historico/pacotes/`
- [ ] `README.md`, `CHANGELOG.md`, `ROADMAP.md` e doc da rodada atualizados
- [ ] Tag `P0.x` criada
- [ ] Este documento atualizado (data, números, ambiente)

---

## 6. Pendências que bloqueiam o próximo passo

Nenhuma pendência **bloqueia** o início da P0.9. As que existem estão listadas em
`CHANGELOG.md` → "Dívida técnica aberta" e em `DESENVOLVIMENTO.md`. As mais
relevantes para quem retoma:

1. ~~**Rotação de chave com sobreposição**~~ — **entregue na P0.8b**
   (`rotate_key(overlap_seconds=...)`).
2. **Os votos de `GovernedAction` ainda não são criptográficos.** `confirm()`
   aceita um `member_id` como string; falta transportar votos assinados pelo
   NCAP (pendência nº 3 do diário do autor).
3. **O consenso continua em processo único** — um processo assina em nome de
   todos os validadores. A validação com latência, perda e falhas reais é a
   P0.9.
4. **As mensagens organizacionais desenhadas (`TASK_OFFER`, `TASK_BID`,
   `GROUP_PROPOSE`, …) não foram implementadas.** O planejamento está no diário
   original (`historico/ideia/`); a implementação é tarefa da P0.9.
5. **Renumerar o roadmap.** O ramo paralelo do autor numerou P0.8…P1.3 e criou
   quatro colisões com este roadmap (P0.8, P0.9, P1.0, P1.1).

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

---

## 8. Histórico de continuidade

| Data | Rodada | Sitação | Verificação |
|---|---|---|---|
| 14/10/2026 | P0.8b | Camada BFT, DNA, evidência e governança persistente integradas do ramo paralelo; assinatura de versões de política e rotação com sobreposição entregues | 163 testes OK, 12 experimentos OK |
| 14/10/2026 | P0.8 | Governança concluída; canais experimentais incluídos | 94 testes OK, 6 experimentos OK |
| 13/10/2026 | P0.7 | Concluída; repositório e docs criados | 41 testes OK, 5 experimentos OK |
| (anterior) | P0 – P0.6 | Concluídas | 6 → 31 testes (ver `CHANGELOG.md`) |

*Atualize esta tabela a cada fechamento de rodada.*
