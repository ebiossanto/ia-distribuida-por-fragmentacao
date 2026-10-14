from __future__ import annotations

from dataclasses import dataclass, field
import json
from datetime import datetime, timedelta
from typing import Set
from uuid import uuid4

from .governance import GovernedAction, MembershipLedger, GovernancePolicy, iso, parse
from .governance_persistence import SQLiteGovernanceStore, policy_to_dict


@dataclass
class JointReconfiguration:
    action: GovernedAction
    old_policy: GovernancePolicy
    new_policy: GovernancePolicy
    old_quorum: int
    new_quorum: int
    old_votes: Set[str] = field(default_factory=set)
    new_votes: Set[str] = field(default_factory=set)

    def recompute(self, now: datetime) -> str:
        if self.action.state == "PENDING" and now >= parse(self.action.expires_at):
            self.action.state = "EXPIRED"
        if (self.action.state == "PENDING"
                and len(self.old_votes) >= self.old_quorum
                and len(self.new_votes) >= self.new_quorum):
            self.action.state = "CONFIRMED"
        return self.action.state


class JointConsensusManager:
    """Joint consensus: old and new configurations independently reach quorum."""

    def __init__(self, ledger: MembershipLedger, store: SQLiteGovernanceStore) -> None:
        self.ledger = ledger
        self.store = store
        self.pending: dict[str, JointReconfiguration] = {}

    def propose(self, new_policy: GovernancePolicy, proposer_id: str,
                now: datetime, ttl_seconds: int = 120) -> JointReconfiguration:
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
        joint.old_votes.add(proposer_id); joint.new_votes.add(proposer_id)
        self.pending[action.action_id] = joint
        def persist(db):
            db.execute(
                "INSERT INTO governance_actions VALUES(?, ?, ?, 'PENDING', ?, ?)",
                (action.action_id, action.event_type, action.policy_version,
                 json.dumps({**action.__dict__, "confirmations": []}, sort_keys=True), iso(now)),
            )
            db.execute(
                "INSERT INTO joint_reconfigurations VALUES(?, ?, ?, ?, ?, ?, ?, 'PENDING')",
                (action.action_id, old.version,
                 json.dumps(policy_to_dict(new_policy), sort_keys=True),
                 old_quorum, new_quorum,
                 json.dumps(sorted(joint.old_votes)),
                 json.dumps(sorted(joint.new_votes))),
            )
        self.store.transactional(persist)
        return joint

    def vote(self, action_id: str, member_id: str, electorate: str,
             now: datetime) -> JointReconfiguration:
        joint = self.pending[action_id]
        if joint.action.state != "PENDING":
            return joint
        if electorate == "OLD":
            if member_id not in joint.old_policy.active_members():
                raise ValueError("member is not in old configuration")
            joint.old_votes.add(member_id)
        elif electorate == "NEW":
            if member_id not in joint.new_policy.active_members():
                raise ValueError("member is not in new configuration")
            joint.new_votes.add(member_id)
        else:
            raise ValueError("electorate must be OLD or NEW")
        joint.recompute(now)
        self.store.save_action_and_vote(joint.action, member_id, electorate, now)
        def update(db):
            db.execute(
                "UPDATE joint_reconfigurations SET old_votes_json=?, new_votes_json=?, state=? WHERE action_id=?",
                (json.dumps(sorted(joint.old_votes)),
                 json.dumps(sorted(joint.new_votes)), joint.action.state, action_id),
            )
        self.store.transactional(update)
        return joint

    def commit(self, action_id: str, now: datetime) -> GovernancePolicy:
        joint = self.pending[action_id]
        joint.recompute(now)
        if joint.action.state != "CONFIRMED":
            raise ValueError("both old and new quorums are required")
        self.store.commit_joint_policy(joint.action, joint.new_policy,
                                       joint.old_votes, joint.new_votes, now)
        self.ledger.apply(joint.new_policy)
        joint.action.applied = True
        return joint.new_policy
