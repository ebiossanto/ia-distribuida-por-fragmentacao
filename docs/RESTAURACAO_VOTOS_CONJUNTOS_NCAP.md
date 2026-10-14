# NCAP P1.4 - Restauração de reconfiguração e votos assinados
> **Nota de numeração.** Os rótulos `P0.x`/`P1.x` citados neste documento
> são da série do **ramo paralelo** do autor, desenvolvida fora deste
> repositório. No roadmap daqui, as rodadas **concluídas** são `P0`…`P0.8c` e
> as **a executar** são `E1`…`E4` — ver `docs/ROADMAP.md` → "Sobre a
> numeração".

`JointConsensusManager` restaura automaticamente reconfigurações `PENDING`, incluindo política antiga, política candidata, quoruns, votos `OLD`, votos `NEW` e envelopes assinados já recebidos. A votação pode continuar após reinício sem perder progresso nem recontar votos.

O novo evento NCAP `JOINT_CONFIG_VOTE` contém ação, eleitorado, versões antiga e nova, digest da política candidata, organismo e decisão. Cada voto é assinado com Ed25519. O receptor autentica o membro, verifica sua presença no eleitorado indicado e rejeita adulteração, transição diferente ou política candidata divergente.

Votos sem assinatura foram desabilitados. A persistência utiliza chave composta por ação, eleitorado e membro, tornando retransmissões idempotentes. O envelope original permanece armazenado para auditoria e verificação independente.
