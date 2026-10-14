# NCAP P0.7 - Identidade, causalidade e confirmação distribuída

## Identidade por réplica

Cada réplica possui um par Ed25519 exclusivo. A chave privada é persistida apenas no SQLite local; a chave pública e seu fingerprint formam a identidade verificável. O `key_id` segue `ed25519:<replica_id>:<fingerprint>`. Réplicas aceitam eventos e confirmações somente de identidades explicitamente registradas como confiáveis.

A assinatura cobre o envelope NCAP canônico, sem o campo `auth`. O bloco de autenticação contém algoritmo, réplica, fingerprint e assinatura Base64. Alterações no payload, relógio, evento ou destino invalidam a assinatura.

## Relógio lógico

Cada réplica mantém um relógio de Lamport. Eventos locais incrementam o contador. Ao receber um evento ou confirmação com relógio remoto `r`, a réplica atualiza seu contador para `max(local, r) + 1`. O relógio estabelece precedência causal, mas não representa horário físico.

Cada `RegistryEvent` contém `event_id`, `logical_clock`, `digest` e `critical`. O digest inclui conteúdo, origem, relógio e criticidade.

## Confirmação distribuída

Eventos críticos requerem confirmações assinadas de réplicas distintas. São críticos: degradação, recuperação, criação e revogação de substituição, divisão e fusão regional.

A réplica autora conta como primeiro participante. As demais recebem o evento, verificam sua identidade, avançam o relógio e emitem `REGISTRY_CONFIRMATION`. A confirmação referencia exatamente `event_id` e `event_digest`. Uma réplica só declara quorum quando o conjunto de identidades distintas alcança `confirmation_quorum`.

Confirmações duplicadas, adulteradas, emitidas por identidade desconhecida, dirigidas ao evento errado ou referentes a evento não crítico são rejeitadas. Quando há SQLite, confirmações aceitas são persistidas com chave composta `(event_id, confirmer_id)`.

## Limite arquitetural

Confirmação indica que réplicas independentes reconheceram o mesmo evento crítico. Ela não implementa consenso bizantino nem votação sobre a veracidade científica do evento. Para produção seriam necessários política de membros, rotação e revogação de chaves, armazenamento protegido e protocolo formal de mudança de configuração.
