# IA Distribuída por Fragmentação

> **Distributed Neural Cell Network (DNCN)** — protocolo **NCAP** (*Neural Cell Awareness Protocol*)
> Repositório de pesquisa · versão atual: **NCAP P0.7** · 41 testes aprovados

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
| **P0.7** | Identidade **Ed25519** por réplica, relógio de **Lamport**, **confirmação distribuída** com quorum | **41** |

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
```

---

## Como executar

Requisitos: **Python 3.10+** (testado em 3.12).

```bash
# 1. dependência criptográfica
python -m pip install -r requirements.txt

# 2. suíte de testes (41 testes)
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
```

Todos os experimentos são **determinísticos com semente fixa** e emitem JSON na saída,
o que permite comparar execuções e regressões.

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
│   └── organization/             ← grupos, regiões, registro, identidade,
│                                   persistência, relógio lógico, envelopes
│
├── tests/                        ← 41 testes automatizados (unittest)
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
    ├── pacotes/                  ← snapshots .zip de cada rodada (P0..P0.7)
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

---

## Limites de segurança (não negociáveis)

Este é um projeto de pesquisa **controlado e autorizado**. Por decisão explícita, a
implementação **não** faz, e não deve passar a fazer:

- ❌ auto-instalação ou persistência não autorizada;
- ❌ replicação automática entre máquinas;
- ❌ ocultação em arquivos ou comunicação esteganográfica;
- ❌ uso de ICMP (ping) como canal de dados;
- ❌ varredura de rede ou abertura de sockets não declarados;
- ❌ qualquer forma de evasão de segurança.

Esteganografia e "empacotamento quântico" podem ser estudados como hipóteses
acadêmicas separadas — **depois** que a cooperação mensurável por canais
convencionais estiver demonstrada. Toda célula nasce apenas em dispositivos
explicitamente permitidos, com limites de CPU, memória, saltos e largura de banda,
logs estruturados e desligamento global.

---

## Próximas rodadas (resumo)

1. **P0.8 — Governança de eventos**: política de membros versionada, rotação/revogação
   de chaves, estados `PENDING/CONFIRMED/REJECTED/EXPIRED`, quorum por tipo de evento,
   confirmação **antes** de efetivar divisões/fusões/substituições.
2. **P0.9 — Transporte real**: descoberta mDNS/DNS-SD e MQTT 5 em laboratório isolado,
   adaptador CBOR para dispositivos restritos.
3. **P1.0 — Escalabilidade**: ensaios com 100 / 1.000 / 10.000 células e métricas
   (latência, bytes, memória, acurácia, recuperação).
4. **P1.1 — Aprendizado distribuído**: treino local, agregação de atualizações e
   comparação com o modelo centralizado.
5. **P2.0 — Hardware**: núcleo de inferência em C++/Rust e célula física em ESP32.

Detalhamento, tarefas e critérios de aceite em [`docs/ROADMAP.md`](docs/ROADMAP.md).

---

## Autoria

**Euzébio Soares** — pesquisa e desenvolvimento.
Diário original da concepção em [`historico/ideia/`](historico/ideia/).
