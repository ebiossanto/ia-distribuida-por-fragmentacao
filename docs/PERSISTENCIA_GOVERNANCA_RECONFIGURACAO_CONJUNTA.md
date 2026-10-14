# NCAP P1.3 - Persistência da governança e reconfiguração conjunta
> **Nota de numeração.** Os rótulos `P0.x`/`P1.x` citados neste documento
> são da série do **ramo paralelo** do autor, desenvolvida fora deste
> repositório. No roadmap daqui, as rodadas **concluídas** são `P0`…`P0.8c` e
> as **a executar** são `E1`…`E4` — ver `docs/ROADMAP.md` → "Sobre a
> numeração".

A governança agora possui journal SQLite transacional para políticas, ações, votos, auditoria e transições de estado. Em cada voto, a atualização da ação, a inserção idempotente do voto e o registro de auditoria são confirmados na mesma transação. Falhas revertem todas as partes.

Mudanças de membros usam consenso conjunto. A configuração antiga e a candidata mantêm eleitorados e quoruns independentes. A ação só chega a `CONFIRMED` quando ambas atingem quorum. A ativação da política candidata, a passagem da política anterior para `SUPERSEDED`, a atualização da ação e a auditoria são atômicas.

Uma política candidata não pode substituir a atual se apenas o conjunto antigo ou apenas o novo aprová-la. As ações expiram normalmente, e uma falha durante o commit preserva a política anterior como `ACTIVE`.
