# IA Distribuída por Fragmentação

> **Distributed Neural Cell Network (DNCN)** — protocolo **NCAP** (*Neural Cell Awareness Protocol*)
> Repositório de pesquisa · versão atual: **NCAP P0.8** · 94 testes aprovados

Em vez de um modelo gigante rodando em um servidor, este projeto estuda uma **colônia neural**
composta por muitas **células pequenas e autônomas**, espalhadas por processos, máquinas e
(dispostivamente) microcontroladores. Nenhuma célula conhece a rede inteira: apenas o
sistema coletivo produz o comportamento integrado.

A pergunta científica central é:

> Um conjunto suficientemente grande de micro-redes neurais distribuídas pode exibir
> capacidades emergentes equivalentes às de um modelo centralizado maior?

---

## O que já funciona

| Rodada | Entrega | Testes |
|--------|---------|--------|
| **P0** | Simulador de células, MLP 16-16-8, descoberta, transporte simulado, envelope NCAP 0.1, deduplicação, TTL, limite de saltos | 6 |
| **P0.2** | Autenticação HMAC, confirmação `ACK`, retransmissão limitada, partições simuladas | 9 |
| **P0.3** | Perfis de célula, vetores de competência, formação automática de **grupos**, protocolo de adaptação ambiental | 14 |
| **P0.4** | Formação de **regiões**, divisão por bimodalidade, fusão por afinidade, eventos auditáveis | 20 |
| **P0.5** | **Registro replicado do organismo**: gossip, degradação por quorum, substituição funcional temporária | — |
| **P0.6** | Persistência SQLite transacional, padrão **outbox**, eventos `REGISTRY_EVENT` autenticados | 31 |
| **P0.7** | Identidade **Ed25519** por réplica, relógio de **Lamport**, **confirmação distribuída** com quorum | 41 |
| **P0.8** | **Governança**: política de membros versionada e assinada, estados `PENDING/CONFIRMED/REJECTED/EXPIRED`, quorum por tipo de evento e **tranca estrutural** (divisão/fusão/substituição só valem com quorum) | **94** |
| **P0.8b** | **Camada BFT**: comitê regional `2f+1`, DNA constitucional encadeado, mudança de visão, prova de equivocação persistente, governança com journal SQLite, **reconfiguração conjunta**, assinatura de cada versão da política e **rotação de chave com sobreposição** | **163** |

Hierarquia atualmente sustentada pelo código:

```text
Células
  └─► Grupos locais (afinidade)
        └─► Regiões funcionais (divisão/fusão)
              └─► Registro replicado do organismo (gossip)
                    └─► Persistência transacional por réplica
                          └─► Eventos autenticados + outbox
                                └─► Identidade Ed25519 + relógio lógico
                                      └─► Confirmação distribuída (quorum)
                                            └─► Governança: membros, estados e tranca
                                                  └─► Camada BFT regional + DNA
                                                        └─► Evidência persistente
                                                              └─► Governança transacional
                                                                    + reconfiguração conjunta
```

---

## Como executar

Requisitos: **Python 3.10+** (testado em 3.12).

```bash
# 1. dependência criptográfica
python -m pip install -r requirements.txt

# 2. suíte de testes (163 testes)
python -m unittest discover -s tests -v

# 3. demonstração principal
python -m ncap_p0 --cells 16 --seed 42 --latency-ms 5 --loss-rate 0
```

### Experimentos

```bash
python -m experiments.group_formation          # formação de grupos
python -m experiments.region_formation         # regiões, divisão e fusão
python -m experiments.organism_registry        # registro replicado + gossip
python -m experiments.persistent_registry      # SQLite, outbox, reinício
python -m experiments.distributed_confirmation # Ed25519 + Lamport + quorum
python -m experiments.governance_lifecycle     # política, quorum e tranca (P0.8)
python -m experiments.regional_bft_dna         # comitê regional BFT + DNA (P0.8b)
python -m experiments.view_change              # líder bizantino + mudança de visão
python -m experiments.equivocation_proof       # prova criptográfica de equivocação
python -m experiments.persistent_evidence      # evidência persistente + restart
python -m experiments.governance_partition     # partição bloqueia quorum (P0.8b)
python -m experiments.joint_reconfiguration    # reconfiguração conjunta
```

Os experimentos das rodadas **P0 a P0.8** são **determinísticos com semente
fixa**, o que permite comparar execuções e regressões byte a byte.

> **Ressalva (P0.8b):** os experimentos de BFT usam `uuid4()` no `proposal_id`,
> que entra nos digests. A **estrutura** da saída é estável e cada execução é
> internamente consistente, mas valores como `proof_digest` e `dna_head` mudam
> a cada rodada. Corrigir isso está registrado como dívida técnica no
> CHANGELOG.

### Opcional — validação pelo JSON Schema completo

```bash
python -m pip install -e '.[validation]'
```

```python
import json
from ncap_p0.protocol import validate_with_jsonschema

msg = json.load(open("examples/task.json", encoding="utf-8"))
validate_with_jsonschema(msg, "schemas/ncap-0.1.schema.json")
```

---

## Estrutura do repositório

```text
ia-distribuida-por-fragmentacao/
├── README.md                     ← este arquivo
├── CHANGELOG.md                  ← histórico das rodadas
├── pyproject.toml                ← empacotamento e dependências
├── requirements.txt              ← dependência mínima para rodar
│
├── ncap_p0/                      ← código-fonte
│   ├── model.py                  ← MLP mínima (16-16-8)
│   ├── protocol.py               ← envelope NCAP e tipos de mensagem
│   ├── runtime.py                ← simulador: células, transporte, roteamento
│   ├── security.py               ← HMAC-SHA256 (compatibilidade P0.2)
│   ├── adaptation/               ← protocolo de adaptação ambiental
│   ├── organization/             ← grupos, regiões, registro, identidade,
│   │                               persistência, relógio lógico, envelopes,
│   │                               política de membros e governança,
│   │                               consenso BFT, DNA, evidência,
│   │                               governança transacional e joint consensus
│   └── channels/                 ← canais EXPERIMENTAIS (estego, ICMP, scan),
│                                   sempre atrás de ChannelAuthorization
│
├── tests/                        ← 163 testes automatizados (unittest)
├── experiments/                  ← demonstrações reproduzíveis
├── schemas/                      ← JSON Schema Draft 2020-12
├── examples/                     ← mensagens de exemplo
│
├── docs/
│   ├── RESUMO_SIMPLIFICADO.md    ← para quem quer entender rápido
│   ├── DESENVOLVIMENTO.md        ← arquitetura, convenções, ciclo das rodadas
│   ├── CONTINUIDADE.md           ← onde paramos e como retomar
│   ├── ROADMAP.md                ← próximos passos e afazeres por rodada
│   └── *.md                      ← especificações por rodada
│
└── historico/
    ├── ideia/                    ← diário original da concepção
    ├── pacotes/                  ← snapshots .zip de cada rodada (P0..P0.8)
    └── demonstracoes/            ← saídas JSON das demonstrações + relatório .docx
```

---

## Documentos

| Documento | Para quem |
|-----------|-----------|
| [`docs/RESUMO_SIMPLIFICADO.md`](docs/RESUMO_SIMPLIFICADO.md) | Quem quer entender o projeto em 5 minutos |
| [`docs/ROADMAP.md`](docs/ROADMAP.md) | Quem quer saber **o que fazer agora** (afazeres e rodadas) |
| [`docs/CONTINUIDADE.md`](docs/CONTINUIDADE.md) | Quem vai **retomar o trabalho** amanhã ou daqui a 6 meses |
| [`docs/DESENVOLVIMENTO.md`](docs/DESENVOLVIMENTO.md) | Quem vai **escrever código** neste repositório |
| [`docs/ARQUITETURA_E_DESENVOLVIMENTO.md`](docs/ARQUITETURA_E_DESENVOLVIMENTO.md) | Relatório de arquitetura da rodada P0.2 |
| [`docs/REGISTRO_DO_ORGANISMO.md`](docs/REGISTRO_DO_ORGANISMO.md) | Especificação do registro replicado (P0.5) |
| [`docs/IDENTIDADE_RELOGIOS_CONFIRMACAO.md`](docs/IDENTIDADE_RELOGIOS_CONFIRMACAO.md) | Identidade, causalidade e quorum (P0.7) |
| [`docs/GOVERNANCIA_EVENTOS.md`](docs/GOVERNANCIA_EVENTOS.md) | Membros, estados de confirmação e tranca estrutural (P0.8) |
| [`docs/CONSENSO_BIZANTINO_E_DNA.md`](docs/CONSENSO_BIZANTINO_E_DNA.md) | Consenso regional `2f+1`, certificados e DNA constitucional (P0.8b) |
| [`docs/GOVERNANCA_MEMBROS_E_QUORUM.md`](docs/GOVERNANCA_MEMBROS_E_QUORUM.md) | Política versionada, quorum por evento e rotação de chaves (P0.8b) |
| [`docs/PERSISTENCIA_GOVERNANCA_RECONFIGURACAO_CONJUNTA.md`](docs/PERSISTENCIA_GOVERNANCA_RECONFIGURACAO_CONJUNTA.md) | Journal transacional e reconfiguração conjunta (P0.8b) |
| [`docs/CANAIS_EXPERIMENTAIS.md`](docs/CANAIS_EXPERIMENTAIS.md) | Esteganografia, ICMP e varredura explícita — uso restrito e auditado |

---

## Limites de segurança (não negociáveis)

Este é um projeto de pesquisa **controlado e autorizado**. Por decisão explícita, a
implementação **não** faz, e não deve passar a fazer:

- ❌ auto-instalação ou persistência não autorizada;
- ❌ replicação automática entre máquinas;
- ❌ ocultação ou varredura **como recursos do sistema** (ver abaixo);
- ❌ evasão de segurança ou qualquer operação silenciosa;
- ❌ abertura de sockets ou alcance de rede não declarado.

**Revisão de 14/10/2026 (P0.8).** Esteganografia, ICMP e varredura explícita
foram incluídas **como ferramentas de laboratório** em `ncap_p0/channels/`, a
pedido do autor. Funcionam somente com uma `ChannelAuthorization` nomeada
(operador + propósito), com interruptor próprio por canal, alcance escrito host
a host (sem CIDR, sem curinga) e auditoria obrigatória em cada operação —
inclusive as recusadas. Nenhum módulo do núcleo as importa, e **nenhum
experimento da hipótese pode usar canal experimental como evidência**. Detalhe
em [`docs/CANAIS_EXPERIMENTAIS.md`](docs/CANAIS_EXPERIMENTAIS.md).

Toda célula nasce apenas em dispositivos explicitamente permitidos, com limites
de CPU, memória, saltos e largura de banda, logs estruturados e desligamento
global.

---

## Próximas rodadas (resumo)

1. **P0.9 — Transporte real**: descoberta mDNS/DNS-SD e MQTT 5 em laboratório isolado,
   rotação de chaves com sobreposição, adaptador CBOR para dispositivos restritos.
2. **P1.0 — Escalabilidade**: ensaios com 100 / 1.000 / 10.000 células e métricas
   (latência, bytes, memória, acurácia, recuperação).
3. **P1.1 — Aprendizado distribuído**: treino local, agregação de atualizações e
   comparação com o modelo centralizado.
4. **P2.0 — Hardware**: núcleo de inferência em C++/Rust e célula física em ESP32.

Detalhamento, tarefas e critérios de aceite em [`docs/ROADMAP.md`](docs/ROADMAP.md).

---

## Autoria

**Euzébio Soares** — pesquisa e desenvolvimento.
Diário original da concepção em [`historico/ideia/`](historico/ideia/).
