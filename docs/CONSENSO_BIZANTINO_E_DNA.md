# NCAP P0.8 - Consenso regional e DNA do organismo
> **Nota de numeração.** Os rótulos `P0.x`/`P1.x` citados neste documento
> são da série do **ramo paralelo** do autor, desenvolvida fora deste
> repositório. No roadmap daqui, as rodadas **concluídas** são `P0`…`P0.8c` e
> as **a executar** são `E1`…`E4` — ver `docs/ROADMAP.md` → "Sobre a
> numeração".

## Decisão

O protótipo usa consenso hierárquico permissionado. Células identificadas por Ed25519 formam comitês regionais pequenos. Cada região aprova uma proposta nas fases PREPARE e COMMIT e produz um certificado de quorum. Mudanças constitucionais do organismo são inseridas no DNA somente quando chegam acompanhadas dos certificados regionais exigidos.

Para `n` validadores regionais, o protótipo calcula `f=floor((n-1)/3)` e quorum `2f+1`. Assim, quatro validadores toleram no modelo um participante bizantino e exigem três votos distintos. A literatura de PBFT estabelece segurança e vivacidade sob no máximo `floor((n-1)/3)` réplicas simultaneamente defeituosas; no modelo parcialmente síncrono, a condição usual é `n >= 3f+1`.

## Escala

O consenso ocorre primeiro dentro das regiões. Somente certificados compactos sobem ao nível do organismo. O timeout cresce linearmente com o tamanho do comitê, e o timeout global cresce mais rapidamente. Isso traduz a decisão de que alterações maiores e mais abrangentes devem deliberadamente levar mais tempo.

## DNA

O DNA é um log constitucional append-only encadeado por SHA-256. Cada entrada contém mutação, digest anterior, certificados regionais, regiões votantes e quorum global. Modificar uma entrada antiga quebra a verificação da cadeia. O DNA não contém pesos neurais ou dados sensoriais; guarda regras, limites, versões de protocolo, política de membros e invariantes do organismo.

## Limite

O código P0.8 é um simulador educacional inspirado em BFT, não uma implementação comprovada de PBFT, HotStuff ou Tendermint. Ele não oferece mudança de visão completa, sincronização de estado, prova formal, defesa contra DoS ou consenso bizantino de produção. Para implantação real, a recomendação é integrar uma biblioteca/protocolo BFT auditado em vez de promover este simulador a infraestrutura crítica.

## P0.9 - Mudança de visão e líder bizantino

Cada altura possui uma rodada e um líder determinístico. Silêncio, proposta inválida ou equivociação impedem o commit e iniciam `ViewChangeVote` para a rodada seguinte. A nova visão só é instalada com `2f+1` votos Ed25519 distintos. O líder é rotacionado e o timeout já cresce com o tamanho do comitê.

Votos de mudança de visão carregam o digest travado. O certificado `NewViewCertificate` preserva esse lock, impedindo o novo líder de propor valor conflitante na mesma altura. Um líder que envia duas propostas distintas não obtém certificado automaticamente; o simulador detecta o conflito, muda a visão e repete a proposta com o novo líder.

O P0.9 ainda é um modelo de laboratório. Não implementa pacemaker distribuído completo, armazenamento persistente dos votos BFT, coleta assíncrona real, prova formal de segurança ou sincronização de réplicas atrasadas.

## P1.0 - Provas criptográficas de equivocação

Uma prova de equivocação contém duas propostas diferentes, assinadas pela mesma identidade, para a mesma região, altura e rodada. Cada proposta inclui `proposal_id`, pai, digest do comando, proponente e assinatura Ed25519. A prova só é válida quando ambas as assinaturas são verificadas, o slot é idêntico e os digests divergem.

Propostas iguais, propostas de rodadas diferentes, assinaturas de identidades diferentes ou conteúdo alterado não constituem prova. Ao simular um líder equivocador, o gerenciador registra a prova antes de iniciar a mudança de visão. Nenhum dos valores conflitantes é automaticamente confirmado.

A prova identifica uma violação verificável, mas o P1.0 não aplica punição automática nem remove o validador. Exclusão e alteração de membros devem passar por política constitucional e consenso regional/global para evitar expulsões abusivas.

## P1.1 - Evento NCAP e registro persistente de evidências

Provas válidas circulam no novo tipo NCAP `EQUIVOCATION_PROOF`. O envelope é assinado pela réplica relatora e contém a prova completa, seu digest, identidade acusada e slot de consenso. O receptor valida primeiro a identidade do relator e depois verifica independentemente as duas assinaturas do acusado.

O SQLite mantém `byzantine_evidence` e `evidence_confirmations`. O digest da prova é chave primária, garantindo deduplicação após retransmissões e reinícios. Estados: `OBSERVED`, `VERIFIED`, `REJECTED`, `CONFIRMED` e `ARCHIVED`. Evidência só chega a `CONFIRMED` após confirmações distintas atingirem o quorum configurado.

O registro não aplica punição automática. Ele preserva evidência verificável para quarentena ou alteração de membros decidida por consenso separado.
