# NCAP P1.5 - Anti-entropia de reconfigurações pendentes
> **Nota de numeração.** Os rótulos `P0.x`/`P1.x` citados neste documento
> são da série do **ramo paralelo** do autor, desenvolvida fora deste
> repositório. No roadmap daqui, as rodadas **concluídas** são `P0`…`P0.8c` e
> as **a executar** são `E1`…`E4` — ver `docs/ROADMAP.md` → "Sobre a
> numeração".

Cada réplica produz um resumo por ação contendo organismo, versões antiga e nova, digest da política candidata, estado e conjunto de `message_id` dos votos assinados. Réplicas comparam conjuntos e transferem somente envelopes ausentes.

Antes de importar qualquer voto, ambas verificam a identidade da transição. Se versões ou digest da política candidata divergirem para o mesmo `action_id`, a sincronização registra conflito e transfere zero envelopes. Ação desconhecida não é criada implicitamente, evitando que anti-entropia substitua o protocolo de criação da reconfiguração.

A operação é idempotente. Depois da primeira convergência, nova rodada transfere zero mensagens. Votos recebidos continuam passando pela validação Ed25519, pertencimento ao eleitorado e persistência transacional existentes.
