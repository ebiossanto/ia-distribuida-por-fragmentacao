from __future__ import annotations

from dataclasses import asdict
from datetime import datetime, timezone
import json
import sqlite3
from typing import Dict

from .governance import (
    GovernedAction, GovernanceEngine, MemberRecord, MembershipLedger,
    GovernancePolicy, iso,
)


def _member_to_dict(member: MemberRecord) -> dict:
    value = asdict(member)
    value["public_key"] = member.public_key.hex()
    value["previous_public_key"] = (
        member.previous_public_key.hex() if member.previous_public_key else None
    )
    return value


def _member_from_dict(value: dict) -> MemberRecord:
    raw = dict(value)
    raw["public_key"] = bytes.fromhex(raw["public_key"])
    previous = raw.get("previous_public_key")
    raw["previous_public_key"] = bytes.fromhex(previous) if previous else None
    return MemberRecord(**raw)


def policy_to_dict(policy: GovernancePolicy) -> dict:
    return {
        "policy_id": policy.policy_id,
        "version": policy.version,
        "previous_digest": policy.previous_digest,
        "members": {key: _member_to_dict(value) for key, value in policy.members.items()},
        "quorum_by_event": dict(policy.quorum_by_event),
        "effective_at": policy.effective_at,
        "digest": policy.digest,
        "signer_id": policy.signer_id,
        "signature": policy.signature,
    }


def policy_from_dict(value: dict) -> GovernancePolicy:
    return GovernancePolicy(
        policy_id=value["policy_id"], version=value["version"],
        previous_digest=value["previous_digest"],
        members={key: _member_from_dict(member) for key, member in value["members"].items()},
        quorum_by_event=value["quorum_by_event"], effective_at=value["effective_at"],
        digest=value["digest"],
        signer_id=value.get("signer_id", ""),
        signature=value.get("signature", ""),
    )


def action_to_dict(action: GovernedAction) -> dict:
    raw = asdict(action)
    raw["confirmations"] = sorted(action.confirmations)
    return raw


def action_from_dict(value: dict) -> GovernedAction:
    raw = dict(value)
    raw["confirmations"] = set(raw["confirmations"])
    return GovernedAction(**raw)


class SQLiteGovernanceStore:
    """Durable governance journal. Policy, action, votes and audit commit together."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        self.connection = connection
        self.connection.row_factory = sqlite3.Row
        self._migrate()

    def _migrate(self) -> None:
        self.connection.executescript("""
        CREATE TABLE IF NOT EXISTS membership_policies (
            version INTEGER PRIMARY KEY,
            policy_digest TEXT NOT NULL UNIQUE,
            previous_digest TEXT NOT NULL,
            policy_json TEXT NOT NULL,
            state TEXT NOT NULL CHECK(state IN ('ACTIVE','SUPERSEDED','CANDIDATE')),
            committed_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS governance_actions (
            action_id TEXT PRIMARY KEY,
            event_type TEXT NOT NULL,
            policy_version INTEGER NOT NULL,
            state TEXT NOT NULL CHECK(state IN ('PENDING','CONFIRMED','REJECTED','EXPIRED')),
            action_json TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            FOREIGN KEY(policy_version) REFERENCES membership_policies(version)
        );
        CREATE TABLE IF NOT EXISTS governance_votes (
            action_id TEXT NOT NULL,
            electorate TEXT NOT NULL CHECK(electorate IN ('SINGLE','OLD','NEW')),
            member_id TEXT NOT NULL,
            voted_at TEXT NOT NULL,
            PRIMARY KEY(action_id, electorate, member_id),
            FOREIGN KEY(action_id) REFERENCES governance_actions(action_id) ON DELETE CASCADE
        );
        CREATE TABLE IF NOT EXISTS governance_audit (
            sequence INTEGER PRIMARY KEY AUTOINCREMENT,
            event_type TEXT NOT NULL,
            aggregate_id TEXT NOT NULL,
            details_json TEXT NOT NULL,
            occurred_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS joint_signed_votes (
            action_id TEXT NOT NULL,
            electorate TEXT NOT NULL CHECK(electorate IN ('OLD','NEW')),
            member_id TEXT NOT NULL,
            message_id TEXT NOT NULL UNIQUE,
            envelope_json TEXT NOT NULL,
            received_at TEXT NOT NULL,
            PRIMARY KEY(action_id, electorate, member_id),
            FOREIGN KEY(action_id) REFERENCES governance_actions(action_id) ON DELETE CASCADE
        );
        CREATE TABLE IF NOT EXISTS anti_entropy_snapshots (
            snapshot_id TEXT PRIMARY KEY,
            request_message_id TEXT NOT NULL,
            correlation_id TEXT NOT NULL,
            signer_id TEXT NOT NULL,
            snapshot_digest TEXT NOT NULL,
            batch_size INTEGER NOT NULL CHECK(batch_size BETWEEN 1 AND 64),
            item_count INTEGER NOT NULL,
            created_at TEXT NOT NULL,
            expires_at TEXT NOT NULL,
            last_accessed_at TEXT NOT NULL,
            estimated_bytes INTEGER NOT NULL DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS anti_entropy_snapshot_items (
            snapshot_id TEXT NOT NULL,
            item_index INTEGER NOT NULL,
            action_id TEXT NOT NULL,
            message_id TEXT NOT NULL,
            PRIMARY KEY(snapshot_id, item_index),
            UNIQUE(snapshot_id, action_id, message_id),
            FOREIGN KEY(snapshot_id) REFERENCES anti_entropy_snapshots(snapshot_id) ON DELETE CASCADE
        );
        CREATE INDEX IF NOT EXISTS idx_anti_entropy_snapshot_expiry
            ON anti_entropy_snapshots(expires_at);
        CREATE INDEX IF NOT EXISTS idx_anti_entropy_snapshot_lru
            ON anti_entropy_snapshots(last_accessed_at, created_at);
        CREATE TABLE IF NOT EXISTS anti_entropy_snapshot_metrics (
            metric_name TEXT PRIMARY KEY,
            metric_value INTEGER NOT NULL DEFAULT 0
        );
        CREATE TABLE IF NOT EXISTS joint_reconfigurations (
            action_id TEXT PRIMARY KEY,
            old_version INTEGER NOT NULL,
            new_policy_json TEXT NOT NULL,
            old_quorum INTEGER NOT NULL,
            new_quorum INTEGER NOT NULL,
            old_votes_json TEXT NOT NULL,
            new_votes_json TEXT NOT NULL,
            state TEXT NOT NULL CHECK(state IN ('PENDING','CONFIRMED','REJECTED','EXPIRED')),
            FOREIGN KEY(action_id) REFERENCES governance_actions(action_id) ON DELETE CASCADE
        );
        """)
        self.connection.commit()

    def transactional(self, callback):
        try:
            self.connection.execute("BEGIN IMMEDIATE")
            result = callback(self.connection)
            self.connection.commit()
            return result
        except Exception:
            self.connection.rollback()
            raise

    def save_genesis(self, policy: GovernancePolicy, now: datetime) -> None:
        def operation(db):
            db.execute(
                "INSERT OR IGNORE INTO membership_policies VALUES(?, ?, ?, ?, 'ACTIVE', ?)",
                (policy.version, policy.digest, policy.previous_digest,
                 json.dumps(policy_to_dict(policy), sort_keys=True), iso(now)),
            )
        self.transactional(operation)

    def save_action_and_vote(self, action: GovernedAction, member_id: str,
                             electorate: str, now: datetime) -> None:
        def operation(db):
            db.execute(
                """INSERT INTO governance_actions VALUES(?, ?, ?, ?, ?, ?)
                   ON CONFLICT(action_id) DO UPDATE SET state=excluded.state,
                   action_json=excluded.action_json, updated_at=excluded.updated_at""",
                (action.action_id, action.event_type, action.policy_version, action.state,
                 json.dumps(action_to_dict(action), sort_keys=True), iso(now)),
            )
            db.execute(
                "INSERT INTO governance_votes VALUES(?, ?, ?, ?) ON CONFLICT(action_id, electorate, member_id) DO NOTHING",
                (action.action_id, electorate, member_id, iso(now)),
            )
            db.execute(
                "INSERT INTO governance_audit(event_type, aggregate_id, details_json, occurred_at) VALUES(?, ?, ?, ?)",
                ("GOVERNANCE_VOTE", action.action_id,
                 json.dumps({"member_id": member_id, "electorate": electorate,
                             "state": action.state}, sort_keys=True), iso(now)),
            )
        self.transactional(operation)

    def save_action_state(self, action: GovernedAction, now: datetime) -> None:
        def operation(db):
            cursor = db.execute(
                "UPDATE governance_actions SET state=?, action_json=?, updated_at=? WHERE action_id=?",
                (action.state, json.dumps(action_to_dict(action), sort_keys=True),
                 iso(now), action.action_id),
            )
            if cursor.rowcount != 1:
                raise KeyError(action.action_id)
            db.execute(
                "INSERT INTO governance_audit(event_type, aggregate_id, details_json, occurred_at) VALUES(?, ?, ?, ?)",
                (f"ACTION_{action.state}", action.action_id,
                 json.dumps({"applied": action.applied}, sort_keys=True), iso(now)),
            )
        self.transactional(operation)

    def commit_joint_policy(self, action: GovernedAction, policy: GovernancePolicy,
                            old_votes: set[str], new_votes: set[str], now: datetime) -> None:
        if action.state != "CONFIRMED":
            raise ValueError("joint action is not confirmed")
        def operation(db):
            db.execute("UPDATE membership_policies SET state='SUPERSEDED' WHERE state='ACTIVE'")
            db.execute(
                "INSERT INTO membership_policies VALUES(?, ?, ?, ?, 'ACTIVE', ?)",
                (policy.version, policy.digest, policy.previous_digest,
                 json.dumps(policy_to_dict(policy), sort_keys=True), iso(now)),
            )
            db.execute(
                "UPDATE governance_actions SET state='CONFIRMED', action_json=?, updated_at=? WHERE action_id=?",
                (json.dumps(action_to_dict(action), sort_keys=True), iso(now), action.action_id),
            )
            db.execute(
                "UPDATE joint_reconfigurations SET state='CONFIRMED', old_votes_json=?, new_votes_json=? WHERE action_id=?",
                (json.dumps(sorted(old_votes)), json.dumps(sorted(new_votes)), action.action_id),
            )
            db.execute(
                "INSERT INTO governance_audit(event_type, aggregate_id, details_json, occurred_at) VALUES('JOINT_RECONFIGURATION_COMMITTED', ?, ?, ?)",
                (action.action_id, json.dumps({"new_version": policy.version,
                                              "old_votes": sorted(old_votes),
                                              "new_votes": sorted(new_votes)}, sort_keys=True), iso(now)),
            )
        self.transactional(operation)


    def save_signed_joint_vote(self, action: GovernedAction, envelope: dict,
                               electorate: str, member_id: str, now: datetime) -> bool:
        def operation(db):
            db.execute(
                "UPDATE governance_actions SET state=?, action_json=?, updated_at=? WHERE action_id=?",
                (action.state, json.dumps(action_to_dict(action), sort_keys=True), iso(now), action.action_id),
            )
            cursor = db.execute(
                """INSERT INTO joint_signed_votes(action_id, electorate, member_id, message_id, envelope_json, received_at)
                   VALUES(?, ?, ?, ?, ?, ?)
                   ON CONFLICT(action_id, electorate, member_id) DO NOTHING""",
                (action.action_id, electorate, member_id, envelope["message_id"],
                 json.dumps(envelope, sort_keys=True), iso(now)),
            )
            db.execute(
                "INSERT INTO governance_votes VALUES(?, ?, ?, ?) ON CONFLICT(action_id, electorate, member_id) DO NOTHING",
                (action.action_id, electorate, member_id, iso(now)),
            )
            db.execute(
                "INSERT INTO governance_audit(event_type, aggregate_id, details_json, occurred_at) VALUES('SIGNED_JOINT_VOTE', ?, ?, ?)",
                (action.action_id, json.dumps({"electorate": electorate, "member_id": member_id,
                                              "message_id": envelope["message_id"], "state": action.state}, sort_keys=True), iso(now)),
            )
            return cursor.rowcount == 1
        return self.transactional(operation)

    def load_pending_joint_reconfigurations(self) -> list[dict]:
        rows = self.connection.execute(
            """SELECT j.*, a.action_json FROM joint_reconfigurations j
               JOIN governance_actions a ON a.action_id=j.action_id
               WHERE j.state='PENDING' ORDER BY j.action_id"""
        ).fetchall()
        result = []
        for row in rows:
            result.append({
                "action": action_from_dict(json.loads(row["action_json"])),
                "old_version": row["old_version"],
                "new_policy": policy_from_dict(json.loads(row["new_policy_json"])),
                "old_quorum": row["old_quorum"], "new_quorum": row["new_quorum"],
                "old_votes": set(json.loads(row["old_votes_json"])),
                "new_votes": set(json.loads(row["new_votes_json"])),
            })
        return result



    def create_anti_entropy_snapshot(self, *, snapshot_id: str, request_message_id: str,
                                     correlation_id: str, signer_id: str,
                                     snapshot_digest: str, batch_size: int,
                                     items: list[dict], created_at: str,
                                     expires_at: str, estimated_bytes: int = 0) -> None:
        def operation(db):
            db.execute(
                """INSERT INTO anti_entropy_snapshots(
                    snapshot_id, request_message_id, correlation_id, signer_id,
                    snapshot_digest, batch_size, item_count, created_at, expires_at,
                    last_accessed_at, estimated_bytes
                ) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (snapshot_id, request_message_id, correlation_id, signer_id,
                 snapshot_digest, batch_size, len(items), created_at, expires_at,
                 created_at, estimated_bytes),
            )
            db.executemany(
                """INSERT INTO anti_entropy_snapshot_items(
                    snapshot_id, item_index, action_id, message_id
                ) VALUES(?, ?, ?, ?)""",
                [(snapshot_id, index, item["action_id"], item["message_id"])
                 for index, item in enumerate(items)],
            )
            self._increment_metric_db(db, "created_total", 1)
            self._increment_metric_db(db, "items_created_total", len(items))
            self._increment_metric_db(db, "bytes_created_total", estimated_bytes)
        self.transactional(operation)

    def get_anti_entropy_snapshot(self, snapshot_id: str) -> dict | None:
        row = self.connection.execute(
            "SELECT * FROM anti_entropy_snapshots WHERE snapshot_id=?", (snapshot_id,)
        ).fetchone()
        return dict(row) if row else None

    def get_anti_entropy_snapshot_page(self, snapshot_id: str,
                                       offset: int, limit: int,
                                       accessed_at: str | None = None) -> list[dict]:
        if accessed_at is not None:
            with self.connection:
                self.connection.execute(
                    "UPDATE anti_entropy_snapshots SET last_accessed_at=? WHERE snapshot_id=?",
                    (accessed_at, snapshot_id),
                )
                self._increment_metric_db(self.connection, "pages_served_total", 1)
        return [dict(row) for row in self.connection.execute(
            """SELECT item_index, action_id, message_id
               FROM anti_entropy_snapshot_items
               WHERE snapshot_id=? AND item_index>=?
               ORDER BY item_index LIMIT ?""",
            (snapshot_id, offset, limit),
        ).fetchall()]

    @staticmethod
    def _increment_metric_db(db, name: str, amount: int = 1) -> None:
        db.execute(
            """INSERT INTO anti_entropy_snapshot_metrics(metric_name, metric_value)
               VALUES(?, ?) ON CONFLICT(metric_name)
               DO UPDATE SET metric_value=metric_value+excluded.metric_value""",
            (name, amount),
        )

    def increment_snapshot_metric(self, name: str, amount: int = 1) -> None:
        with self.connection:
            self._increment_metric_db(self.connection, name, amount)

    def delete_anti_entropy_snapshot(self, snapshot_id: str,
                                     reason: str = "manual") -> bool:
        def operation(db):
            row = db.execute(
                "SELECT item_count, estimated_bytes FROM anti_entropy_snapshots WHERE snapshot_id=?",
                (snapshot_id,),
            ).fetchone()
            if row is None:
                return False
            db.execute("DELETE FROM anti_entropy_snapshots WHERE snapshot_id=?", (snapshot_id,))
            self._increment_metric_db(db, f"deleted_{reason}_total", 1)
            self._increment_metric_db(db, "items_deleted_total", row["item_count"])
            self._increment_metric_db(db, "bytes_deleted_total", row["estimated_bytes"])
            return True
        return self.transactional(operation)

    def purge_expired_anti_entropy_snapshots(self, now_iso: str) -> int:
        rows = self.connection.execute(
            "SELECT snapshot_id FROM anti_entropy_snapshots WHERE expires_at<=? ORDER BY expires_at",
            (now_iso,),
        ).fetchall()
        for row in rows:
            self.delete_anti_entropy_snapshot(row["snapshot_id"], "expired")
        return len(rows)

    def snapshot_storage_usage(self) -> dict:
        row = self.connection.execute(
            """SELECT COUNT(*) AS snapshots, COALESCE(SUM(item_count),0) AS items,
                      COALESCE(SUM(estimated_bytes),0) AS bytes
               FROM anti_entropy_snapshots"""
        ).fetchone()
        return dict(row)

    def evict_lru_snapshots(self, *, snapshots_to_remove: int = 0,
                            items_to_free: int = 0,
                            bytes_to_free: int = 0) -> dict:
        removed = items = bytes_removed = 0
        rows = self.connection.execute(
            """SELECT snapshot_id, item_count, estimated_bytes
               FROM anti_entropy_snapshots
               ORDER BY last_accessed_at ASC, created_at ASC, snapshot_id ASC"""
        ).fetchall()
        for row in rows:
            if (removed >= snapshots_to_remove and items >= items_to_free
                    and bytes_removed >= bytes_to_free):
                break
            if self.delete_anti_entropy_snapshot(row["snapshot_id"], "pressure"):
                removed += 1
                items += row["item_count"]
                bytes_removed += row["estimated_bytes"]
        return {"snapshots": removed, "items": items, "bytes": bytes_removed}

    def snapshot_metrics(self) -> dict:
        counters = {row["metric_name"]: row["metric_value"] for row in
                    self.connection.execute("SELECT metric_name, metric_value FROM anti_entropy_snapshot_metrics")}
        usage = self.snapshot_storage_usage()
        return {
            "gauges": {
                "active_snapshots": usage["snapshots"],
                "active_items": usage["items"],
                "active_estimated_bytes": usage["bytes"],
            },
            "counters": counters,
        }

    def joint_vote_message_ids(self, action_id: str) -> set[str]:
        return {row[0] for row in self.connection.execute(
            "SELECT message_id FROM joint_signed_votes WHERE action_id=?", (action_id,)
        ).fetchall()}

    def joint_vote_envelopes_by_message_ids(self, action_id: str,
                                            message_ids: set[str]) -> list[dict]:
        if not message_ids:
            return []
        placeholders = ",".join("?" for _ in message_ids)
        rows = self.connection.execute(
            f"SELECT envelope_json FROM joint_signed_votes WHERE action_id=? AND message_id IN ({placeholders}) ORDER BY message_id",
            [action_id, *sorted(message_ids)],
        ).fetchall()
        return [json.loads(row[0]) for row in rows]

    def load_signed_joint_votes(self, action_id: str) -> list[dict]:
        return [json.loads(row[0]) for row in self.connection.execute(
            "SELECT envelope_json FROM joint_signed_votes WHERE action_id=? ORDER BY electorate, member_id",
            (action_id,),
        ).fetchall()]

    def load(self) -> tuple[MembershipLedger | None, Dict[str, GovernedAction]]:
        policies = [policy_from_dict(json.loads(row[0])) for row in self.connection.execute(
            "SELECT policy_json FROM membership_policies ORDER BY version"
        ).fetchall()]
        ledger = None
        if policies:
            ledger = MembershipLedger(policies[0])
            for policy in policies[1:]:
                ledger.apply(policy)
        actions = {
            row["action_id"]: action_from_dict(json.loads(row["action_json"]))
            for row in self.connection.execute("SELECT action_id, action_json FROM governance_actions")
        }
        return ledger, actions


class PersistentGovernanceEngine(GovernanceEngine):
    def __init__(self, membership: MembershipLedger, store: SQLiteGovernanceStore,
                 now: datetime) -> None:
        super().__init__(membership)
        self.store = store
        self.store.save_genesis(membership.current, now)
        restored_ledger, restored_actions = store.load()
        if restored_ledger is not None:
            self.membership = restored_ledger
        self.actions.update(restored_actions)

    def propose(self, event_type, payload, proposer_id, now, ttl_seconds=60):
        action = super().propose(event_type, payload, proposer_id, now, ttl_seconds)
        self.store.save_action_and_vote(action, proposer_id, "SINGLE", now)
        return action

    def confirm(self, action_id, member_id, now):
        action = super().confirm(action_id, member_id, now)
        self.store.save_action_and_vote(action, member_id, "SINGLE", now)
        return action

    def reject(self, action_id, reason, now):
        action = super().reject(action_id, reason, now)
        self.store.save_action_state(action, now)
        return action

    def apply_once(self, action_id, callback, now=None):
        result = super().apply_once(action_id, callback)
        self.store.save_action_state(self.actions[action_id], now or datetime.now(timezone.utc))
        return result
