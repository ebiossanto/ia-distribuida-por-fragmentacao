# Changelog

Formato inspirado em [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/).
Todas as versões são experimentos de pesquisa (prefixo `P0.x`) e seguem a hipótese do projeto.

## [P0.7] — identidade, causalidade e confirmação distribuída (versão atual)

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

Esteganografia, ICMP como canal de dados, auto-instalação, replicação automática
entre máquinas e persistência não autorizada **não fazem parte** deste projeto.
Ver `docs/DESENVOLVIMENTO.md` → "Limites de segurança".
