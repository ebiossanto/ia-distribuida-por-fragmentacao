from __future__ import annotations

from contextlib import contextmanager
import json
from pathlib import Path
import sqlite3
from typing import Iterator


class SQLiteOrganismStore:
    """Transactional local persistence for one registry replica."""

    def __init__(self, path: str | Path) -> None:
        self.path = str(path)
        self.connection = sqlite3.connect(self.path)
        self.connection.row_factory = sqlite3.Row
        self.connection.execute("PRAGMA journal_mode=WAL")
        self.connection.execute("PRAGMA synchronous=FULL")
        self.connection.execute("PRAGMA foreign_keys=ON")
        self._migrate()

    def _migrate(self) -> None:
        with self.transaction() as db:
            db.executescript("""
            CREATE TABLE IF NOT EXISTS registry_state (
                singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
                organism_id TEXT NOT NULL,
                replica_id TEXT NOT NULL,
                map_version TEXT NOT NULL,
                snapshot_json TEXT NOT NULL,
                committed_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS registry_events (
                event_index INTEGER PRIMARY KEY AUTOINCREMENT,
                event_type TEXT NOT NULL,
                occurred_at TEXT NOT NULL,
                event_json TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS replica_identity (
                singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
                replica_id TEXT NOT NULL,
                private_key BLOB NOT NULL,
                public_key BLOB NOT NULL,
                key_id TEXT NOT NULL UNIQUE
            );
            CREATE TABLE IF NOT EXISTS event_confirmations (
                event_id TEXT NOT NULL,
                confirmer_id TEXT NOT NULL,
                logical_clock INTEGER NOT NULL,
                envelope_json TEXT NOT NULL,
                PRIMARY KEY(event_id, confirmer_id)
            );
            CREATE TABLE IF NOT EXISTS event_rejections (
                event_id TEXT NOT NULL,
                confirmer_id TEXT NOT NULL,
                logical_clock INTEGER NOT NULL,
                envelope_json TEXT NOT NULL,
                PRIMARY KEY(event_id, confirmer_id)
            );
            CREATE TABLE IF NOT EXISTS ncap_outbox (
                message_id TEXT PRIMARY KEY,
                created_at TEXT NOT NULL,
                envelope_json TEXT NOT NULL,
                delivered INTEGER NOT NULL DEFAULT 0 CHECK (delivered IN (0, 1))
            );
            CREATE INDEX IF NOT EXISTS idx_outbox_pending ON ncap_outbox(delivered, created_at);
            CREATE TABLE IF NOT EXISTS confirmation_states (
                event_id TEXT PRIMARY KEY,
                state TEXT NOT NULL CHECK (state IN ('PENDING', 'CONFIRMED', 'REJECTED', 'EXPIRED')),
                quorum INTEGER NOT NULL,
                deadline TEXT NOT NULL,
                decided_at TEXT
            );
            CREATE TABLE IF NOT EXISTS pending_changes (
                event_id TEXT PRIMARY KEY,
                change_kind TEXT NOT NULL,
                payload_json TEXT NOT NULL,
                deadline TEXT NOT NULL,
                state TEXT NOT NULL,
                created_at TEXT NOT NULL,
                applied INTEGER NOT NULL DEFAULT 0 CHECK (applied IN (0, 1)),
                decided_at TEXT
            );
            CREATE TABLE IF NOT EXISTS byzantine_evidence (
                proof_digest TEXT PRIMARY KEY,
                organism_id TEXT NOT NULL,
                scope_id TEXT NOT NULL,
                height INTEGER NOT NULL,
                round INTEGER NOT NULL,
                accused_id TEXT NOT NULL,
                reporter_id TEXT NOT NULL,
                status TEXT NOT NULL CHECK(status IN ('OBSERVED','VERIFIED','REJECTED','CONFIRMED','ARCHIVED')),
                first_seen_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                proof_json TEXT NOT NULL,
                envelope_json TEXT NOT NULL,
                verification_error TEXT
            );
            CREATE INDEX IF NOT EXISTS idx_evidence_accused ON byzantine_evidence(accused_id, status);
            CREATE INDEX IF NOT EXISTS idx_evidence_slot ON byzantine_evidence(scope_id, height, round);
            CREATE TABLE IF NOT EXISTS evidence_confirmations (
                proof_digest TEXT NOT NULL,
                confirmer_id TEXT NOT NULL,
                confirmed_at TEXT NOT NULL,
                PRIMARY KEY(proof_digest, confirmer_id),
                FOREIGN KEY(proof_digest) REFERENCES byzantine_evidence(proof_digest) ON DELETE CASCADE
            );
            """)

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        try:
            self.connection.execute("BEGIN IMMEDIATE")
            yield self.connection
            self.connection.commit()
        except Exception:
            self.connection.rollback()
            raise

    @staticmethod
    def _insert_confirmation_state(db: sqlite3.Connection, state_row: dict) -> None:
        db.execute(
            """INSERT INTO confirmation_states(event_id, state, quorum, deadline, decided_at)
               VALUES(?, ?, ?, ?, ?)
               ON CONFLICT(event_id) DO UPDATE SET state=excluded.state, quorum=excluded.quorum,
               deadline=excluded.deadline, decided_at=excluded.decided_at""",
            (state_row["event_id"], state_row["state"], state_row["quorum"],
             state_row["deadline"], state_row.get("decided_at")),
        )

    @staticmethod
    def _insert_pending_change(db: sqlite3.Connection, change_row: dict) -> None:
        db.execute(
            """INSERT INTO pending_changes(event_id, change_kind, payload_json, deadline, state,
                                           created_at, applied, decided_at)
               VALUES(?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(event_id) DO UPDATE SET payload_json=excluded.payload_json,
               deadline=excluded.deadline, state=excluded.state, applied=excluded.applied,
               decided_at=excluded.decided_at""",
            (change_row["event_id"], change_row["change_kind"],
             json.dumps(change_row["payload"], sort_keys=True), change_row["deadline"],
             change_row["state"], change_row["created_at"],
             1 if change_row.get("applied") else 0, change_row.get("decided_at")),
        )

    def commit_registry_change(self, *, snapshot: dict, map_version: str,
                               event: dict, envelope: dict,
                               confirmation_state: dict | None = None,
                               pending_change: dict | None = None) -> None:
        """Atomically commit state, audit event, signed NCAP outbox item and governance rows."""
        if not envelope.get("message_id") or not envelope.get("created_at"):
            raise ValueError("outbox envelope requires message_id and created_at")
        with self.transaction() as db:
            db.execute(
                """INSERT INTO registry_state(singleton, organism_id, replica_id, map_version, snapshot_json, committed_at)
                   VALUES(1, ?, ?, ?, ?, ?)
                   ON CONFLICT(singleton) DO UPDATE SET organism_id=excluded.organism_id,
                   replica_id=excluded.replica_id, map_version=excluded.map_version,
                   snapshot_json=excluded.snapshot_json, committed_at=excluded.committed_at""",
                (snapshot["organism_id"], snapshot["replica_id"], map_version,
                 json.dumps(snapshot, sort_keys=True), event["at"]),
            )
            db.execute(
                "INSERT INTO registry_events(event_type, occurred_at, event_json) VALUES(?, ?, ?)",
                (event["event_type"], event["at"], json.dumps(event, sort_keys=True)),
            )
            db.execute(
                "INSERT OR IGNORE INTO ncap_outbox(message_id, created_at, envelope_json) VALUES(?, ?, ?)",
                (envelope["message_id"], envelope["created_at"], json.dumps(envelope, sort_keys=True)),
            )
            if confirmation_state is not None:
                self._insert_confirmation_state(db, confirmation_state)
            if pending_change is not None:
                self._insert_pending_change(db, pending_change)

    def load_snapshot(self) -> dict | None:
        row = self.connection.execute("SELECT snapshot_json FROM registry_state WHERE singleton=1").fetchone()
        return json.loads(row[0]) if row else None

    def load_events(self) -> list[dict]:
        rows = self.connection.execute("SELECT event_json FROM registry_events ORDER BY event_index").fetchall()
        return [json.loads(row[0]) for row in rows]

    def pending_envelopes(self, limit: int = 100) -> list[dict]:
        rows = self.connection.execute(
            "SELECT envelope_json FROM ncap_outbox WHERE delivered=0 ORDER BY created_at, message_id LIMIT ?", (limit,)
        ).fetchall()
        return [json.loads(row[0]) for row in rows]

    def mark_delivered(self, message_id: str) -> None:
        with self.transaction() as db:
            db.execute("UPDATE ncap_outbox SET delivered=1 WHERE message_id=?", (message_id,))

    def counts(self) -> dict[str, int]:
        return {
            "events": self.connection.execute("SELECT COUNT(*) FROM registry_events").fetchone()[0],
            "outbox_pending": self.connection.execute("SELECT COUNT(*) FROM ncap_outbox WHERE delivered=0").fetchone()[0],
        }


    def load_or_create_identity(self, replica_id: str):
        from .identity import ReplicaIdentity
        row = self.connection.execute(
            "SELECT replica_id, private_key FROM replica_identity WHERE singleton=1"
        ).fetchone()
        if row:
            if row["replica_id"] != replica_id:
                raise ValueError("persistent identity belongs to another replica")
            return ReplicaIdentity.from_private_bytes(replica_id, bytes(row["private_key"]))
        identity = ReplicaIdentity.generate(replica_id)
        with self.transaction() as db:
            db.execute(
                "INSERT INTO replica_identity(singleton, replica_id, private_key, public_key, key_id) VALUES(1, ?, ?, ?, ?)",
                (replica_id, identity.private_key_bytes, identity.public_key_bytes, identity.key_id),
            )
        return identity

    def save_confirmation(self, event_id: str, confirmer_id: str, logical_clock: int, envelope: dict) -> bool:
        with self.transaction() as db:
            cursor = db.execute(
                "INSERT OR IGNORE INTO event_confirmations(event_id, confirmer_id, logical_clock, envelope_json) VALUES(?, ?, ?, ?)",
                (event_id, confirmer_id, logical_clock, json.dumps(envelope, sort_keys=True)),
            )
        return cursor.rowcount == 1

    def load_confirmations(self) -> list[dict]:
        rows = self.connection.execute(
            "SELECT event_id, confirmer_id, logical_clock, envelope_json FROM event_confirmations ORDER BY event_id, confirmer_id"
        ).fetchall()
        return [{"event_id": r[0], "confirmer_id": r[1], "logical_clock": r[2], "envelope": json.loads(r[3])} for r in rows]

    def load_rejections(self) -> list[dict]:
        rows = self.connection.execute(
            "SELECT event_id, confirmer_id, logical_clock, envelope_json FROM event_rejections ORDER BY event_id, confirmer_id"
        ).fetchall()
        return [{"event_id": r[0], "confirmer_id": r[1], "logical_clock": r[2], "envelope": json.loads(r[3])} for r in rows]

    def save_confirmation_with_state(self, event_id: str, confirmer_id: str, logical_clock: int,
                                     envelope: dict, state_row: dict, *,
                                     rejection: bool = False) -> bool:
        """Grava o voto e a transição de estado na mesma transação."""
        with self.transaction() as db:
            table = "event_rejections" if rejection else "event_confirmations"
            cursor = db.execute(
                f"INSERT OR IGNORE INTO {table}(event_id, confirmer_id, logical_clock, envelope_json) VALUES(?, ?, ?, ?)",
                (event_id, confirmer_id, logical_clock, json.dumps(envelope, sort_keys=True)),
            )
            self._insert_confirmation_state(db, state_row)
        return cursor.rowcount == 1

    def save_confirmation_state(self, state_row: dict) -> None:
        with self.transaction() as db:
            self._insert_confirmation_state(db, state_row)

    def load_confirmation_states(self) -> dict[str, dict]:
        rows = self.connection.execute(
            "SELECT event_id, state, quorum, deadline, decided_at FROM confirmation_states"
        ).fetchall()
        return {r[0]: {"state": r[1], "quorum": r[2], "deadline": r[3], "decided_at": r[4]} for r in rows}

    def save_pending_change(self, change_row: dict) -> None:
        with self.transaction() as db:
            self._insert_pending_change(db, change_row)

    def load_pending_changes(self) -> list[dict]:
        rows = self.connection.execute(
            "SELECT event_id, change_kind, payload_json, deadline, state, created_at, applied, decided_at "
            "FROM pending_changes"
        ).fetchall()
        return [{"event_id": r[0], "change_kind": r[1], "payload": json.loads(r[2]), "deadline": r[3],
                 "state": r[4], "created_at": r[5], "applied": bool(r[6]), "decided_at": r[7]} for r in rows]

    def save_evidence(self, *, organism_id: str, proof: dict, reporter_id: str,
                      status: str, seen_at: str, envelope: dict,
                      verification_error: str | None = None) -> bool:
        digest_value = proof["proof_digest"]
        with self.transaction() as db:
            cursor = db.execute(
                """INSERT OR IGNORE INTO byzantine_evidence(
                    proof_digest, organism_id, scope_id, height, round, accused_id,
                    reporter_id, status, first_seen_at, updated_at, proof_json,
                    envelope_json, verification_error
                ) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (digest_value, organism_id, proof["scope_id"], proof["height"], proof["round"],
                 proof["accused_id"], reporter_id, status, seen_at, seen_at,
                 json.dumps(proof, sort_keys=True), json.dumps(envelope, sort_keys=True),
                 verification_error),
            )
        return cursor.rowcount == 1

    def update_evidence_status(self, proof_digest: str, status: str, updated_at: str,
                               verification_error: str | None = None) -> None:
        with self.transaction() as db:
            cursor = db.execute(
                "UPDATE byzantine_evidence SET status=?, updated_at=?, verification_error=? WHERE proof_digest=?",
                (status, updated_at, verification_error, proof_digest),
            )
            if cursor.rowcount != 1:
                raise KeyError(proof_digest)

    def confirm_evidence(self, proof_digest: str, confirmer_id: str, confirmed_at: str) -> bool:
        with self.transaction() as db:
            cursor = db.execute(
                "INSERT OR IGNORE INTO evidence_confirmations(proof_digest, confirmer_id, confirmed_at) VALUES(?, ?, ?)",
                (proof_digest, confirmer_id, confirmed_at),
            )
        return cursor.rowcount == 1

    def get_evidence(self, proof_digest: str) -> dict | None:
        row = self.connection.execute(
            "SELECT * FROM byzantine_evidence WHERE proof_digest=?", (proof_digest,)
        ).fetchone()
        if not row:
            return None
        result = dict(row)
        result["proof"] = json.loads(result.pop("proof_json"))
        result["envelope"] = json.loads(result.pop("envelope_json"))
        result["confirmers"] = [r[0] for r in self.connection.execute(
            "SELECT confirmer_id FROM evidence_confirmations WHERE proof_digest=? ORDER BY confirmer_id",
            (proof_digest,),
        ).fetchall()]
        return result

    def list_evidence(self, *, status: str | None = None, accused_id: str | None = None) -> list[dict]:
        query = "SELECT proof_digest FROM byzantine_evidence WHERE 1=1"
        args = []
        if status is not None:
            query += " AND status=?"; args.append(status)
        if accused_id is not None:
            query += " AND accused_id=?"; args.append(accused_id)
        query += " ORDER BY first_seen_at, proof_digest"
        return [self.get_evidence(row[0]) for row in self.connection.execute(query, args).fetchall()]

    def close(self) -> None:
        self.connection.close()
