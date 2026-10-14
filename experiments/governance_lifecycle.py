"""Experimento P0.8 — ciclo de vida da governança.

Demonstra, em processo único e com relógio determinístico:

1. adoção de uma política de membros assinada e encadeada;
2. mudança retida por quorum (a tranca estrutural segura um ``REGION_SPLIT``);
3. liberação da tranca quando o segundo membro confirma;
4. revogação de um membro no meio do jogo: o voto revogado deixa de contar e a
   chave revogada não vota mais.

Nenhuma rede é usada: o transporte é apenas a troca direta de envelopes entre
réplicas do mesmo processo.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json

from ncap_p0.organization import (
    Group, MembershipPolicy, OrganismRegistryReplica, RegistryPolicy,
    RegionFormationConfig, ReplicaIdentity, build_region, registry_event_envelope,
    sign_membership_policy,
)

NOW = datetime(2026, 1, 1, tzinfo=timezone.utc)


def region(region_id: str, primary: str, competence: dict) -> object:
    group = Group(f"group-{region_id}", [f"{region_id}-c{i}" for i in range(3)],
                  primary, competence, {primary: 3}, ["node-lab"], .82, .78, "ACTIVE")
    return build_region(region_id, "organism-gov", [group], RegionFormationConfig(min_groups=1))


def confirm(author: OrganismRegistryReplica, voter: OrganismRegistryReplica,
            event, when: datetime) -> bool:
    envelope = registry_event_envelope(source=author.replica_id,
                                       organism_id=author.organism_id,
                                       event=event, identity=author.identity, now=when)
    voter.ingest_event_envelope(envelope, when)
    vote = voter.create_confirmation(event, author.replica_id, when)
    return author.ingest_confirmation(vote, when)


def main() -> None:
    identities = [ReplicaIdentity.generate(f"registry-{name}") for name in "abc"]
    v1 = MembershipPolicy.declare(
        "organism-gov", identities, version=1, default_quorum=2,
        quorum_by_event={"REGION_SPLIT": 2}, confirmation_ttl_seconds=300)
    policy = RegistryPolicy(substitution_ttl_seconds=20)
    replicas = [OrganismRegistryReplica(identity.replica_id, "organism-gov", policy,
                                        identity=identity,
                                        membership=MembershipPolicy.from_dict(v1.to_dict()))
                for identity in identities]
    for replica in replicas:
        for other in replicas:
            replica.trust_replica(other.replica_id, other.identity.public_key_bytes)

    host, voter = replicas[0], replicas[1]
    host.publish_region(region("region-vision", "vision", {"vision": .9, "spatial": .5}), NOW)

    # 2. A proposta de cisão fica retida: nada é publicado sem o quorum.
    split = host.propose_split(
        "region-vision",
        [region("region-vision-a", "vision", {"vision": .95, "logic": .2}),
         region("region-vision-b", "spatial", {"vision": .4, "spatial": .9})],
        now=NOW + timedelta(seconds=1))
    before = {
        "state": host.confirmation_status(split.event_id, NOW + timedelta(seconds=1))["state"],
        "published": sorted(host.records),
        "source_state": host.records["region-vision"].region.state,
    }

    # 3. Com o segundo voto o quorum fecha e a tranca libera.
    confirmed = confirm(host, voter, split, NOW + timedelta(seconds=2))
    after = {
        "state": host.confirmation_status(split.event_id, NOW + timedelta(seconds=2))["state"],
        "published": sorted(host.records),
        "source_state": host.records["region-vision"].region.state,
    }

    # 4. Revogação em jogo: replica-c perde elegibilidade e não vota mais.
    v2 = MembershipPolicy.declare(
        "organism-gov", [identities[0], identities[1]], version=2, default_quorum=2,
        quorum_by_event={"REGION_SPLIT": 2},
        previous_digest=host.membership.digest())
    adopted = host.set_membership(
        sign_membership_policy(v2, identity=identities[0], now=NOW + timedelta(seconds=3)),
        NOW + timedelta(seconds=3))
    revoked_vote = None
    revoked_error = None
    try:
        revoked = host.propose_split(
            "region-vision-a",
            [region("region-vision-a1", "vision", {"vision": .99})],
            now=NOW + timedelta(seconds=4))
        # replica-c ainda acredita estar na política; a anfitriã já sabe que não está.
        replicas[2].ingest_event_envelope(
            registry_event_envelope(source=host.replica_id, organism_id=host.organism_id,
                                    event=revoked, identity=host.identity,
                                    now=NOW + timedelta(seconds=4)),
            NOW + timedelta(seconds=4))
        revoked_vote = replicas[2].create_confirmation(revoked, host.replica_id,
                                                       NOW + timedelta(seconds=4))
        host.ingest_confirmation(revoked_vote, NOW + timedelta(seconds=4))
    except ValueError as exc:
        revoked_error = str(exc)

    print(json.dumps({
        "policy": {"version": adopted.version, "members": adopted.active_member_ids(),
                   "digest": adopted.digest()[:16]},
        "antes_do_quorum": before,
        "quorum_fechado": confirmed,
        "depois_do_quorum": after,
        "voto_da_replica_revogada": {"envelope_gerado": revoked_vote is not None,
                                     "erro": revoked_error},
        "auditoria_eventos": [e.event_type for e in host.events],
    }, indent=2))


if __name__ == "__main__":
    main()
