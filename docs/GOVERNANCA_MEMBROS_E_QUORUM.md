# NCAP P1.2 - Governança versionada

O conjunto de membros é uma política encadeada por versão e digest. Cada ação guarda a versão usada ao nascer, evitando que mudança de membros altere retroativamente seu eleitorado. Rotação substitui a chave ativa em nova versão; revogação marca o membro como `REVOKED` e o exclui das chaves confiáveis futuras.

Quoruns são configurados por tipo de evento. Divisão, fusão, substituição e mudanças de identidade são ações governadas. Elas percorrem `PENDING`, `CONFIRMED`, `REJECTED` ou `EXPIRED`. Operações protegidas não são aplicadas antes de `CONFIRMED` e só podem ser aplicadas uma vez.

Testes de partição confirmam que um fragmento sem quorum não efetiva a ação. Após a reconexão, votos distintos podem completar o quorum. Ações antigas usam o snapshot da política original; ações novas obedecem ao conjunto atualizado.
