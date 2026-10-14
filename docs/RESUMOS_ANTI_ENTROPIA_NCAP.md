# NCAP P1.6 - Transporte de resumos anti-entropia
> **Nota de numeração.** Os rótulos `P0.x`/`P1.x` citados neste documento
> são da série do **ramo paralelo** do autor, desenvolvida fora deste
> repositório. No roadmap daqui, as rodadas **concluídas** são `P0`…`P0.8c` e
> as **a executar** são `E1`…`E4` — ver `docs/ROADMAP.md` → "Sobre a
> numeração".

A sincronização usa três mensagens autenticadas: `JOINT_SYNC_SUMMARY`, `JOINT_SYNC_REQUEST` e `JOINT_SYNC_RESPONSE`. O resumo anuncia apenas identidade da transição e `message_id`; o pedido seleciona somente identificadores ausentes; a resposta transporta os envelopes `JOINT_CONFIG_VOTE` correspondentes.

Todas as mensagens são assinadas Ed25519, vinculadas ao organismo e à mesma `correlation_id`. Divergência de versão ou digest candidata produz conflito no pedido e impede a resposta. Envelopes recebidos são novamente verificados e persistidos pelo fluxo de votação existente.

## P1.7 - Paginação e limites de lote

`JOINT_SYNC_RESPONSE` agora inclui metadados `page`: cursor atual, tamanho do lote, quantidade da página, total, `has_more` e `next_cursor`. O respondente ordena deterministamente por `action_id` e `message_id`, aplica limite padrão de 16 envelopes e máximo de 64. Cursores negativos, lotes vazios ou acima do máximo são rejeitados.

`NCAPAntiEntropySession` percorre as páginas até `has_more=false`, verifica que o cursor avança e importa cada envelope de forma idempotente. Cada página conserva a mesma `correlation_id` e referencia o mesmo `request_message_id`.

## P1.8 - Cursor opaco assinado e snapshot estável

O cursor numérico foi removido. A continuação agora é um token opaco assinado com Ed25519 pelo respondente. O token vincula `request_message_id`, `correlation_id`, identidade do signatário, tamanho do lote, expiração, posição e a lista ordenada do snapshot, protegida por SHA-256.

A primeira página congela o inventário solicitado. Páginas seguintes são derivadas desse snapshot, não de uma nova consulta geral. Votos concorrentes adicionados depois da primeira página ficam para uma sessão futura, evitando deslocamento, repetição ou omissão. Cursores adulterados, expirados, usados com outro pedido ou com alteração de lote são rejeitados.

## P1.9 - Snapshot persistido e cursor curto

O snapshot completo deixou de ser incorporado ao cursor. A primeira página persiste cabeçalho e itens ordenados nas tabelas `anti_entropy_snapshots` e `anti_entropy_snapshot_items`. O cursor contém apenas versão, `snapshot_id`, digest, posição, expiração, signatário, pedido e correlação, todos assinados com Ed25519.

Como o snapshot reside no SQLite, a continuação funciona após reinício do respondente. Snapshots expirados são removidos automaticamente; cursor cujo snapshot foi apagado ou expirou é rejeitado. O tamanho do token torna-se aproximadamente constante, independentemente da quantidade de votos — encerrando a dívida técnica do cursor que crescia linearmente com o inventário.

## P2.0 - Limites de armazenamento e métricas

A política `SnapshotStorageLimits` define máximos de snapshots ativos, itens por snapshot, itens totais e bytes estimados. Antes de persistir, o sistema calcula o custo e executa descarte LRU quando necessário. Snapshots acima do limite individual são rejeitados; snapshots antigos são removidos por pressão, expiração ou exclusão manual.

As métricas SQLite incluem gauges de snapshots, itens e bytes ativos; contadores de criação, páginas servidas, itens/bytes criados e removidos, rejeições por limite e descartes por pressão ou expiração. As métricas sobrevivem a reinícios.

## P2.1 - API operacional: `/metrics` e `/health`

`ncap_p0/organization/operational_api.py` expõe métricas Prometheus e saúde JSON a partir do mesmo `SnapshotStorageLimits` e das mesmas métricas do snapshot. A saúde tem três níveis (`HEALTHY`, `DEGRADED`, `CRITICAL`) controlados por `HealthThresholds`, e o nível crítico devolve HTTP 503.

O servidor **só sobe por chamada explícita** de `serve_operational_api()`; nada é iniciado por importação ou em segundo plano.

## P2.2 - Observabilidade e implantação

O overlay acrescenta `/live` e `/ready` (e os aliases `/livez`/`/readyz`), sonda de prontidão que responde 503 quando a saúde está `CRITICAL`, e métricas *one-hot* de saúde, prontidão e vivacidade. Ao lado vêm os artefatos de implantação em `deploy/` (Kubernetes, Prometheus) mais `Dockerfile` e `docker-compose.yml`.

**Adaptações deste repositório (rodada P0.8d)** — o overlay original expunha `0.0.0.0` sem autenticação, silenciava o log do HTTP e assumia um caminho de banco por default. Aqui: o bind em todas as interfaces exige opt-in explícito, o acesso é registrado em log de auditoria e nenhum caminho de banco é criado sem definição do operador.
