# NCAP P0.3 - Modelo de dados das regiões

Uma região é um agregado versionado de grupos. Ela publica especialidade primária, competências secundárias, recursos, contexto ambiental, plasticidade, saúde e topologia. Coordenadores são temporários e replicados; não constituem um controlador central.

## Entidades

- `CellProfile`: identidade, localização lógica, competências, recursos, entradas e vizinhos.
- `Group`: membros, domínio primário, competências agregadas, redundância, coesão e recursos.
- `Region`: grupos, domínio, contexto, saúde, plasticidade, topologia e estado.
- `EnvironmentObservation`: janela de estímulos, recursos, confiabilidade e amostras.
- `AdaptationProposal`: mudanças candidatas com validação e reversão.

## Estados da região

`CANDIDATE`, `ACTIVE`, `DEGRADED`, `ADAPTING`, `SPLITTING`, `MERGING`, `RETIRED`.

## Regras

- Uma região possui ao menos um grupo; três são recomendados para ativação.
- Toda pontuação é normalizada no intervalo [0,1].
- A especialidade primária deve existir no vetor de competências.
- Estado e versão mudam apenas por proposta autenticada.
- Saúde não é competência: descreve disponibilidade, erro, redundância e estabilidade.

## Formação automática de regiões

Grupos são agregados por afinidade regional, composta por similaridade de competência, proximidade de localização, compatibilidade de recursos e coesão interna. Uma região só se torna `ACTIVE` quando alcança o número mínimo de grupos e o limiar de saúde. Agregados menores permanecem `CANDIDATE`.

## Divisão

Uma região pode ser dividida quando possui pelo menos quatro grupos e apresenta dois domínios persistentes, cada um sustentado por pelo menos dois grupos. A divisão exige força mínima nos dois domínios e separação média suficiente. O estado anterior não é removido silenciosamente: a operação produz um evento `REGION_SPLIT`, duas novas regiões versionadas e métricas da decisão.

## Fusão

Duas regiões podem ser fundidas quando a afinidade funcional supera o limiar, o total de grupos não excede o limite e os organismos são compatíveis. A operação produz `REGION_MERGE`, preserva todos os grupos, incrementa a versão e recalcula competências, saúde, recursos e topologia.

## Restrições

- Divisão e fusão são operações explícitas e auditáveis.
- Nenhum grupo pode desaparecer durante a transformação.
- Regiões funcionalmente distintas não devem ser fundidas apenas por proximidade.
- Uma divisão não é permitida quando qualquer região resultante ficaria com menos de dois grupos.
- Coordenadores são recalculados depois de cada transformação.
