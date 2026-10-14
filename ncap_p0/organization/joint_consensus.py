from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
import json
from typing import Dict, Set
from uuid import uuid4

from .governance import GovernedAction, MembershipLedger, GovernancePolicy, iso, parse
from .governance_persistence import SQLiteGovernanceStore, action_to_dict, policy_to_dict
from .identity import ReplicaIdentity
from .joint_vote import joint_vote_envelope, validate_joint_vote_envelope


@dataclass
class JointReconfiguration:
    action: GovernedAction
    old_policy: GovernancePolicy
    new_policy: GovernancePolicy
    old_quorum: int
    new_quorum: int
    old_votes: Set[str] = field(default_factory=set)
    new_votes: Set[str] = field(default_factory=set)
    signed_envelopes: Dict[tuple[str, str], dict] = field(default_factory=dict)

    def recompute(self, now: datetime) -> str:
        if self.action.state == "PENDING" and now >= parse(self.action.expires_at):
            self.action.state = "EXPIRED"
        if (self.action.state == "PENDING"
                and len(self.old_votes) >= self.old_quorum
                and len(self.new_votes) >= self.new_quorum):
            self.action.state = "CONFIRMED"
        return self.action.state


class JointConsensusManager:
    """Restorable joint consensus with individually signed OLD and NEW votes."""

    def __init__(self, ledger: MembershipLedger, store: SQLiteGovernanceStore,
                 organism_id: str = "organism-default",
                 trusted_identities: Dict[str, bytes] | None = None) -> None:
        self.ledger = ledger
        self.store = store
        self.organism_id = organism_id
        self.trusted_identities = dict(trusted_identities or {})
        self.pending: dict[str, JointReconfiguration] = {}
        self._restore_pending()

    def _restore_pending(self) -> None:
        for raw in self.store.load_pending_joint_reconfigurations():
            old_policy = next((p for p in self.ledger.versions if p.version == raw["old_version"]), None)
            if old_policy is None:
                raise ValueError("cannot restore joint action without old membership policy")
            joint = JointReconfiguration(raw["action"], old_policy, raw["new_policy"],
                                         raw["old_quorum"], raw["new_quorum"],
                                         raw["old_votes"], raw["new_votes"])
            for envelope in self.store.load_signed_joint_votes(joint.action.action_id):
                payload = envelope["payload"]
                joint.signed_envelopes[(payload["electorate"], payload["member_id"])] = envelope
            self.pending[joint.action.action_id] = joint

    def trust_policy_members(self, policy: GovernancePolicy) -> None:
        for member in policy.members.values():
            if member.status == "ACTIVE":
                self.trusted_identities[member.member_id] = member.public_key

    def propose(self, new_policy: GovernancePolicy, proposer_id: str,
                now: datetime, proposer_identity: ReplicaIdentity | None = None,
                ttl_seconds: int = 120) -> JointReconfiguration:
        old = self.ledger.current
        if new_policy.version != old.version + 1 or new_policy.previous_digest != old.digest:
            raise ValueError("new membership does not extend current configuration")
        if proposer_id not in old.active_members() or proposer_id not in new_policy.active_members():
            raise ValueError("joint proposer must exist in old and new configurations")
        old_quorum = old.quorum_for("MEMBERSHIP_CHANGE")
        new_quorum = new_policy.quorum_for("MEMBERSHIP_CHANGE")
        action = GovernedAction(
            f"action-{uuid4()}", "MEMBERSHIP_CHANGE",
            {"old_version": old.version, "new_version": new_policy.version,
             "new_policy_digest": new_policy.digest}, old.version,
            max(old_quorum, new_quorum), iso(now),
            iso(now + timedelta(seconds=ttl_seconds)), proposer_id,
        )
        joint = JointReconfiguration(action, old, new_policy, old_quorum, new_quorum)
        self.pending[action.action_id] = joint
        def persist(db):
            db.execute("INSERT INTO governance_actions VALUES(?, ?, ?, 'PENDING', ?, ?)",
                       (action.action_id, action.event_type, action.policy_version,
                        json.dumps(action_to_dict(action), sort_keys=True), iso(now)))
            db.execute("INSERT INTO joint_reconfigurations VALUES(?, ?, ?, ?, ?, '[]', '[]', 'PENDING')",
                       (action.action_id, old.version, json.dumps(policy_to_dict(new_policy), sort_keys=True),
                        old_quorum, new_quorum))
        self.store.transactional(persist)
        if proposer_identity is not None:
            self.submit_local_vote(action.action_id, "OLD", proposer_identity, now)
            self.submit_local_vote(action.action_id, "NEW", proposer_identity, now)
        return joint

    def create_vote_envelope(self, action_id: str, electorate: str,
                             identity: ReplicaIdentity, now: datetime,
                             destination: str = "*") -> dict:
        joint = self.pending[action_id]
        return joint_vote_envelope(
            source=identity.replica_id, destination=destination, organism_id=self.organism_id,
            action_id=action_id, electorate=electorate,
            old_version=joint.old_policy.version, new_version=joint.new_policy.version,
            new_policy_digest=joint.new_policy.digest, identity=identity, now=now,
        )

    def submit_local_vote(self, action_id: str, electorate: str,
                          identity: ReplicaIdentity, now: datetime) -> JointReconfiguration:
        self.trusted_identities.setdefault(identity.replica_id, identity.public_key_bytes)
        envelope = self.create_vote_envelope(action_id, electorate, identity, now)
        return self.ingest_vote_envelope(envelope, now)

    def ingest_vote_envelope(self, envelope: dict, now: datetime) -> JointReconfiguration:
        payload = validate_joint_vote_envelope(envelope, self.trusted_identities, now)
        if payload["organism_id"] != self.organism_id:
            raise ValueError("joint vote belongs to another organism")
        action_id = payload["action_id"]
        if action_id not in self.pending:
            raise KeyError(action_id)
        joint = self.pending[action_id]
        if (payload["old_version"] != joint.old_policy.version
                or payload["new_version"] != joint.new_policy.version
                or payload["new_policy_digest"] != joint.new_policy.digest):
            raise ValueError("joint vote references another configuration transition")
        if joint.action.state != "PENDING":
            return joint
        member_id, electorate = payload["member_id"], payload["electorate"]
        electorate_members = (joint.old_policy.active_members() if electorate == "OLD"
                              else joint.new_policy.active_members())
        if member_id not in electorate_members:
            raise ValueError("signer is not in selected electorate")
        target = joint.old_votes if electorate == "OLD" else joint.new_votes
        target.add(member_id)
        joint.signed_envelopes[(electorate, member_id)] = envelope
        joint.recompute(now)
        inserted = self.store.save_signed_joint_vote(joint.action, envelope, electorate, member_id, now)
        def update(db):
            db.execute("UPDATE joint_reconfigurations SET old_votes_json=?, new_votes_json=?, state=? WHERE action_id=?",
                       (json.dumps(sorted(joint.old_votes)), json.dumps(sorted(joint.new_votes)),
                        joint.action.state, action_id))
        self.store.transactional(update)
        return joint

    def vote(self, action_id: str, member_id: str, electorate: str, now: datetime) -> JointReconfiguration:
        raise RuntimeError("unsigned vote disabled; use submit_local_vote or ingest_vote_envelope")

    def commit(self, action_id: str, now: datetime) -> GovernancePolicy:
        joint = self.pending[action_id]
        joint.recompute(now)
        if joint.action.state != "CONFIRMED":
            raise ValueError("both old and new signed quorums are required")
        self.store.commit_joint_policy(joint.action, joint.new_policy,
                                       joint.old_votes, joint.new_votes, now)
        self.ledger.apply(joint.new_policy)
        joint.action.applied = True
        self.pending.pop(action_id, None)
        return joint.new_policy
