# NCAP P2.3 - Organism Membership Chain

## Decisao arquitetural

Integrar conceitos de blockchain como uma cadeia permissionada de configuracoes do organismo. A cadeia registra o resultado do consenso conjunto existente; nao cria mineracao, token, mempool ou um segundo consenso.

## Objetivo

Uma celula e reconhecida como parte do organismo quando apresenta uma credencial verificavel contra a ponta canonica da cadeia:

`Recognized(cell, organism, tip) = ValidChain(tip) AND ValidCertificate(tip) AND VerifyMerkleProof(cell, tip.membership_root) AND Active(cell, tip.version) AND OwnsKey(cell)`

## Novo agregado: OrganismBlock

- organism_id
- height
- previous_digest
- configuration_version
- membership_root
- policy_digest
- event_root
- committed_at
- quorum_certificate
- block_digest

O digest do bloco cobre o corpo canonico. O certificado de quorum preserva as assinaturas da reconfiguracao conjunta que ja chegou a CONFIRMED.

## Credencial de pertencimento

`CellMembershipCredential` inclui organism_id, altura, digest do bloco, versao da configuracao, registro da celula e caminho Merkle. A validacao exige correspondencia com a ponta canonica e com a chave publica apresentada.

## Regras de integracao

1. Nunca criar bloco para acao PENDING.
2. Somente uma reconfiguracao CONFIRMED pode produzir um bloco.
3. O bloco materializa a decisao do consenso; nao decide a reconfiguracao.
4. Forks na mesma altura sao conflitos de seguranca.
5. Canonicalidade e determinada por certificado valido e continuidade, nunca por cadeia mais longa.
6. Revogacao ou remocao entra em uma configuracao posterior e invalida credenciais antigas para uso corrente.

## Persistencia SQLite

Criar tabelas:

- organism_blocks(organism_id, height, block_digest, previous_digest, configuration_version, membership_root, policy_digest, event_root, committed_at, block_json)
- organism_membership_records(organism_id, configuration_version, cell_id, record_json)
- organism_chain_conflicts(conflict_id, organism_id, height, local_digest, remote_digest, detected_at)

## Integracao com o NCAP existente

- JointConsensusManager: apos CONFIRMED, chama `commit_joint_reconfiguration_to_chain`.
- Anti-entropia: acrescenta resumos de `height`, `block_digest`, `membership_root` e `certificate_digest`.
- Equivocacao: dois digests na mesma altura geram evidencia.
- Operational API: expor altura, divergencias e falhas de certificado em /metrics e /health.

## Metricas propostas

- ncap_organism_chain_height
- ncap_organism_chain_conflicts_total
- ncap_organism_membership_proofs_issued_total
- ncap_organism_membership_proofs_rejected_total
- ncap_organism_certificate_verification_failures_total

## Fases

P2.3a: Merkle root, prova de inclusao e credencial.
P2.3b: cadeia de configuracoes e persistencia.
P2.3c: certificado de quorum derivado dos votos OLD/NEW.
P2.3d: anti-entropia de cabecalhos e deteccao de fork.
P2.3e: formalizacao dos invariantes de reconhecimento.

## Criterios de aceitacao

- Uma celula ativa da configuracao corrente e reconhecida.
- Uma prova adulterada e rejeitada.
- Uma celula removida nao e reconhecida na ponta corrente.
- Dois blocos diferentes na mesma altura produzem conflito.
- Reinicio preserva a ponta canonica.
- O mecanismo nao altera o resultado do consenso conjunto.
