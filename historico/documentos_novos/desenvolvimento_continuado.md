# Desenvolvimento Continuado - Fase E1

## Status Atual
- **Merge P0.8d** (commit b3c6bc2): Concluído com 203 testes OK
- **T0 (Cursor vinculado ao solicitante)**: Implementação pronta no código
- **Próxima etapa**: Fase E1 - Transporte real e mercado de tarefas

## O Que Foi Concluído na T0

### Alterações no `anti_entropy_ncap.py`

1. **`_cursor_body`** - Agora aceita parâmetro `requester_replica_id: str` e inclui no dicionário do cursor:
   ```python
   "requester_replica_id": requester_replica_id,
   ```

2. **`_decode_cursor`** - Validação nova:
   ```python
   if body.get("requester_replica_id") != request_envelope.get("requester_replica_id"):
       raise ValueError("cursor requester mismatch")
   ```
   Isso impede que um cursor roubado seja usado contra um solicitante diferente.

3. **`create_response_from_request`** - Novo parâmetro opcional:
   ```python
   requester_replica_id: str | None = None
   ```
   Quando fornecido, é embutido no cursor gerado para paginação subsequente.

4. **`NCAPAntiEntropySession.synchronize()`** - Agora passa o `replica_id` do solicitante:
   ```python
   requester_replica_id=requester_identity.replica_id,
   ```

### Segurança Provida

- **Vinculação ao solicitante**: O cursor agora carrega o `replica_id` de quem solicitou a página. Se um atacante capturar o cursor, não consegue usá-lo contra um solicitante diferente.
- **Validação ao decodificar**: O `_decode_cursor` rejeita imediatamente se o `requester_replica_id` não conferir.
- **Validade temporária**: O cursor já expirava em `now + 5 min` — a vinculação ao solicitante é uma defesa em profundidade.
- **Zero custo de performance**: Apenas mais um campo string no JSON do cursor, assinado com Ed25519 como os demais campos.

## Arquivos Modificados

- `ia-distribuída-por-fragmentacia\ncap_p0\organization\anti_entropy_ncap.py`

## Próximos Passos da Fase E1

| Tarefa | Descrição | Status |
|--------|-----------|--------|
| **T0** | Cursor vinculado ao solicitante | ✅ Concluído |
| **Descoberta mDNS/DNS-SD** | Células se descobrem automaticamente na LAN | ⏳ Pendente |
| **MQTT 5 em laboratório** | Protocolo de mensagens sobre broker MQTT | ⏳ Pendente |
| **Mensagens organizacionais** | `TASK_OFFER`, `TASK_BID`, `REGION_PROPOSE` | ⏳ Pendente |
| **Roteamento por competência** | Células encontram quem tem a habilidade necessária | ⏳ Pendente |
| **CBOR** | Substituir JSON por CBOR em dispositivos restritos | ⏳ Pendente |
| **Persistência em memória** | Snapshots e estado sobrevivendo a reinícios | ⏳ Pendente |

## Arquitetura da Célula (Resumo Simplificado)

### O Que é uma Célula
Uma célula é um processo autônomo que executa uma **MLP mínima 16-16-8** (entrada → esconderijo → saída). Ela não conhece a rede inteira — só conhece seus vizinhos imediatos.

### Composição da Célula
- **Modelo MLP**: Rede neural simples para processamento de dados
- **Perfil de célula**: Identidade, competências (o que sabe fazer), perfil de recursos
- **Vetor de competência**: Representa habilidades ex: "processar imagem", "filtrar ruído", "otimizar rota"

### Tipos de Mensagem (15 no protocolo NCAP)
| Tipo | Significado |
|------|-------------|
| HELLO | Anúncio de presença ("Oi, eu existo") |
| DESCRIBE | Descrição de competências ("Aqui está o que faço") |
| HEARTBEAT | Sinalização de vida ("Estou vivo") |
| TASK | Tarefa para processamento ("Processe isto") |
| RESULT | Resultado do trabalho ("Aqui está o resultado") |
| ACK | Confirmação de recebimento |
| ERROR | Algo deu errado |
| GOODBYE | Desligamento ("Tchau") |

### Arquitetura em Camadas
```
Célula → Grupo local (afinidade) → Região funcional → Registro replicado → Persistência → Identidade Ed25519 → Confirmação quorum → Governança → Camada BFT regional + DNA → Evidência persistente → Votos assinados + sincronização explícita
```

### A "Organismo" Total
- **Registro replicado**: Todas as réplicas conhecem as regiões e seus estados via gossip (propagação)
- **Degradação por quorum**: Se muitas falham, o sistema detecta e permite substituições temporárias
- **Eventos auditáveis**: Tudo registrado (quem, o quê, quando) com assinaturas Ed25519
- **Políticas versionadas**: Estados PENDING/CONFIRMED/REJECTED/EXPIRED, com barreiras contra divisão/fusão/substituição sem quorum

### O Que o Sistema É Capaz de Fazer
- Simular células neurais distribuídas ✅
- Autenticação e entrega confirmada ✅
- Formação de grupos e regiões ✅
- Persistência local com SQLite e outbox ✅
- Identidade Ed25519 por réplica + quorum ✅
- Governança de membros com tranca estrutural ✅
- Votos assinados + anti-entropia sincronizada ✅
- Limites de armazenamento + métricas LRU ✅
- API operacional /metrics e /health ✅
- Deploy Docker/K8s com opt-in de exposição ✅

### Como "Aprende" (Ou Não)
**Importante: este projeto NÃO faz aprendizado distribuído** nem treina modelos.

O "aprendizado" acontece de forma diferente:
- **Semente fixa**: Os experimentos usam semente aleatória determinística, então resultados são comparáveis byte a byte
- **Regressão**: É possível comparar execuções e detectar mudanças (bugs, alterações de comportamento)
- **Evolução de políticas**: As regras de governança evoluem por voto quorum, não por ajuste de pesos de rede

### Perspectivas Futuras (E1 → E4)

| Etapa | O Que Vem Aí |
|------|-------------|
| **E1** - Transporte real | Descoberta mDNS/DNS-SD, MQTT 5 em laboratório isolado, vinculação de cursor ao solicitante (T0 já feito). **Pré-condição**: cursor carrega `replica_id` do solicitante para evitar replay. |
| **E2** - Escalabilidade | Ensaios com 100 → 1.000 → 10.000 células; métricas de latência, bytes, memória, acurácia, recuperação. |
| **E3** - Aprendizado distribuído | Treinamento local (chunks de dados), agregação de atualizações, comparação com modelo centralizado. **Atenção**: este é o estágio que introduz treinamento real de redes neurais. |
| **E4** - Hardware | Núcleo de inferência em C++/Rust; célula física em ESP32; testes com Arduino UNO conectado ao terminal. **Hardware real** saindo da simulação para dispositivos físicos. |

### Seguranças Incorporadas
- **Sem auto-instalação**: nenhuma célula nasce sozinha; cada uma nasce explicitamente pelo simulador.
- **Sem replicação automática**: não há processo em segundo plano espalhando células por aí.
- **Bind HTTP opt-in**: servidor de métricas só sobe em 127.0.0.1 por padrão; para expor em 0.0.0.0, o operador deve escrever `NCAP_OPERATIONAL_EXPOSE=yes`.
- **Caminho de DB obrigatório**: ninguém cria arquivo de banco de graça; `NCAP_DB_PATH` deve ser definido explicitamente.
- **Logs auditáveis**: cada requisição HTTP é logada (método, rota, origem, código de resposta).
- **Anti-entropia periódica proibida**: `synchronize()` só roda quando chamado explicitamente; não há timer em fundo.

### Em Um Parágrafo
É um simulador controlado de células neurais distribuídas que estudam como comportamentos emergentes surgem de interações locais limitadas, com governança criptográfica verificável, sem modelos treinados, sem auto-replicação e com portas de segurança explícitas — preparado para evoluir de simulação pura para integração com hardware real nas rodadas E1 a E4.

---

**Desenvolvimento em andamento**: Fase E1 iniciada com T0 concluído. Próximos itens: descoberta mDNS/DNS-SD e configuração do broker MQTT em laboratório isolado. Quando houver disponibilidade de ambiente de teste com hardware real (Arduino UNO + smartphone conectados ao terminal), poderei prosseguir com a integração física.