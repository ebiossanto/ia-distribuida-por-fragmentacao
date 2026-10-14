# NCAP P0.5 - Registro distribuído do organismo

## Objetivo

Manter um mapa versionado das regiões sem eleger um controlador permanente. O registro é replicado: cada réplica conserva o mapa, recebe observações, troca snapshots por gossip e continua operando isoladamente durante partições.

## Convergência

Cada região é armazenada em um `RegionRecord` com revisão, data, autor, digest anterior e digest atual. Conflitos são resolvidos deterministicamente pela tupla `(revisão, data, digest, autor)`. O digest protege a integridade estrutural, enquanto o envelope NCAP autenticado deve proteger a origem durante o transporte real.

## Detecção de degradação

Uma região só é marcada como `DEGRADED` quando pelo menos duas réplicas observadoras registram três janelas consecutivas abaixo dos limites de disponibilidade, redundância ou estabilidade. Uma única réplica, uma única leitura ou um pico isolado não é suficiente.

## Substituição funcional

Quando a região está degradada, o registro procura regiões ativas com competência sobreposta, afinidade funcional e disponibilidade. A substituição é uma concessão temporária (`SubstitutionLease`) e nunca transfere identidade ou propriedade da região original.

A rota temporária expira automaticamente, pode ser revogada e é removida quando observações independentes confirmam a recuperação da região original. Se nenhuma região tiver capacidade mínima, o registro declara substituição indisponível em vez de simular competência inexistente.

## Ausência de controlador central

- Todas as réplicas possuem a mesma lógica.
- Nenhuma réplica tem autoridade permanente.
- Snapshots convergem deterministicamente.
- A degradação exige quorum de observadores.
- As concessões circulam como estado replicado.
- Uma partição não apaga o mapa local.
- A reconexão reconcilia versões e observações.

## Limites do protótipo

O gossip P0.5 é executado em memória e em laboratório. Persistência, assinaturas individuais, compactação de histórico, relógios lógicos e controle de admissão das réplicas ficam para a próxima versão.

## P0.6 - Persistência transacional e eventos NCAP

Cada réplica pode usar `SQLiteOrganismStore`. O banco ativa WAL, sincronização completa e chaves estrangeiras. Cada alteração é consolidada em uma única transação contendo: snapshot do registro, evento de auditoria e envelope NCAP assinado na outbox. Se qualquer gravação falhar, todas são revertidas.

A outbox evita a inconsistência entre salvar o estado e publicar o evento. O transporte lê envelopes pendentes, publica e marca `message_id` como entregue. Reiniciar o processo restaura regiões, observações, concessões e histórico de eventos.

Eventos usam o tipo `REGISTRY_EVENT`, o envelope NCAP comum e HMAC-SHA256. O receptor valida prazo, estrutura, assinatura, organismo e duplicidade antes de aceitar o evento. O evento não altera sozinho o mapa regional; snapshots versionados continuam sendo a fonte convergente de estado.
