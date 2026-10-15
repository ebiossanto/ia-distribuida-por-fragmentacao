"""Persistent human approval store for critical brain actions.

Fechando a divida da "aprovacao humana stub": acoes criticas (ACTUATE_*)
param quando um ser humano ainda nao decidiu, e a decisao fica registrada
(com identidade de quem decidiu e validade limitada) ate ser consumida por
exatamente a mesma acao (fingerprint SHA-256 de capability + argumentos).

Estados: PENDING -> APPROVED | REJECTED | EXPIRED ; APPROVED -> CONSUMED.
Uso e one-shot: cada aprovacao autoriza UMA execucao; proxima execucao da
mesma acao exige nova aprovacao.

Persistencia e opt-in: ``db_path`` ``":memory:"`` (padrao) vive só na RAM;
um caminho de arquivo sobrevive a reinicios. Nada e replicado.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional

_STATE = """
CREATE TABLE IF NOT EXISTS approvals (
    approval_id TEXT PRIMARY KEY,
    action_key TEXT NOT NULL,
    action TEXT NOT NULL,
    payload TEXT NOT NULL,
    state TEXT NOT NULL,
    requested_at TEXT NOT NULL,
    expires_at TEXT NOT NULL,
    decided_at TEXT,
    decided_by TEXT
);
CREATE INDEX IF NOT EXISTS idx_approvals_action_key ON approvals(action_key);
CREATE INDEX IF NOT EXISTS idx_approvals_state ON approvals(state);
"""


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(dt: datetime) -> str:
    return dt.isoformat()


@dataclass(frozen=True)
class Approval:
    """One approval request and its current state."""

    approval_id: str
    action_key: str
    action: str
    payload: Dict
    state: str
    requested_at: str
    expires_at: str
    decided_at: Optional[str] = None
    decided_by: Optional[str] = None

    def to_dict(self) -> Dict:
        return {
            "approval_id": self.approval_id,
            "action": self.action,
            "payload": self.payload,
            "state": self.state,
            "requested_at": self.requested_at,
            "expires_at": self.expires_at,
            "decided_at": self.decided_at,
            "decided_by": self.decided_by,
        }


class HumanApprovalStore:
    """SQLite-backed store of human approval decisions (opt-in persistence)."""

    def __init__(self, db_path: str = ":memory:", ttl_seconds: int = 900):
        if ttl_seconds < 1:
            raise ValueError("ttl_seconds must be >= 1")
        self.db_path = db_path
        self.ttl_seconds = ttl_seconds
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(_STATE)
        self._conn.commit()

    # ------------------------------------------------------------------
    # fingerprint
    # ------------------------------------------------------------------

    @staticmethod
    def action_key(action: str, payload: Optional[Dict] = None) -> str:
        """SHA-256 canonico da acao + argumentos; decide o que e 'a mesma acao'."""
        canonical = json.dumps(
            {"action": action, "payload": payload or {}},
            sort_keys=True,
            separators=(",", ":"),
            default=str,
        )
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    # ------------------------------------------------------------------
    # ciclo de vida
    # ------------------------------------------------------------------

    def request(self, action: str, payload: Optional[Dict] = None) -> Approval:
        """Request approval for an action (idempotent per action key).

        - existe APPROVED nao consumido/nao expirado para a mesma acao?
          devolve ele (a decisao humana vale para esta acao);
        - existe PENDING para a mesma acao? devolve o mesmo pedido;
        - caso contrario cria um novo PENDING.
        """
        self._expire_stale()
        key = self.action_key(action, payload)

        row = self._conn.execute(
            "SELECT * FROM approvals WHERE action_key = ? AND state = 'APPROVED'"
            " ORDER BY approval_id DESC LIMIT 1",
            (key,),
        ).fetchone()
        if row is not None and not self._is_expired(row):
            return self._to_approval(row)

        row = self._conn.execute(
            "SELECT * FROM approvals WHERE action_key = ? AND state = 'PENDING'"
            " ORDER BY approval_id DESC LIMIT 1",
            (key,),
        ).fetchone()
        if row is not None:
            return self._to_approval(row)

        now = _now()
        approval_id = uuid.uuid4().hex[:16]
        self._conn.execute(
            "INSERT INTO approvals (approval_id, action_key, action, payload,"
            " state, requested_at, expires_at) VALUES (?,?,?,?,?,?,?)",
            (
                approval_id,
                key,
                action,
                json.dumps(payload or {}, sort_keys=True, default=str),
                "PENDING",
                _iso(now),
                _iso(now + timedelta(seconds=self.ttl_seconds)),
            ),
        )
        self._conn.commit()
        return self.get(approval_id)  # type: ignore[return-value]

    def decide(
        self, approval_id: str, approved: bool, decided_by: str = "operator"
    ) -> Approval:
        """Record a human decision on a PENDING request."""
        self._expire_stale()
        row = self._conn.execute(
            "SELECT * FROM approvals WHERE approval_id = ?", (approval_id,)
        ).fetchone()
        if row is None:
            raise ValueError(f"approval not found: {approval_id}")
        if row["state"] != "PENDING":
            raise ValueError(
                f"approval {approval_id} not pending (state={row['state']})"
            )
        state = "APPROVED" if approved else "REJECTED"
        self._conn.execute(
            "UPDATE approvals SET state = ?, decided_at = ?, decided_by = ?"
            " WHERE approval_id = ?",
            (state, _iso(_now()), decided_by, approval_id),
        )
        self._conn.commit()
        return self.get(approval_id)  # type: ignore[return-value]

    def consume(self, approval_id: str) -> Approval:
        """Mark an APPROVED request as consumed (one-shot authorization)."""
        row = self._conn.execute(
            "SELECT * FROM approvals WHERE approval_id = ?", (approval_id,)
        ).fetchone()
        if row is None:
            raise ValueError(f"approval not found: {approval_id}")
        if row["state"] != "APPROVED" or self._is_expired(row):
            raise ValueError(
                f"approval {approval_id} not consumable (state={row['state']})"
            )
        self._conn.execute(
            "UPDATE approvals SET state = 'CONSUMED' WHERE approval_id = ?",
            (approval_id,),
        )
        self._conn.commit()
        return self.get(approval_id)  # type: ignore[return-value]

    # ------------------------------------------------------------------
    # consulta
    # ------------------------------------------------------------------

    def get(self, approval_id: str) -> Optional[Approval]:
        row = self._conn.execute(
            "SELECT * FROM approvals WHERE approval_id = ?", (approval_id,)
        ).fetchone()
        return self._to_approval(row) if row else None

    def pending(self) -> List[Approval]:
        """PENDING and unexpired requests, oldest first."""
        self._expire_stale()
        rows = self._conn.execute(
            "SELECT * FROM approvals WHERE state = 'PENDING'"
            " ORDER BY approval_id"
        ).fetchall()
        return [self._to_approval(r) for r in rows if not self._is_expired(r)]

    def stats(self) -> Dict:
        self._expire_stale()
        rows = self._conn.execute(
            "SELECT state, COUNT(*) AS n FROM approvals GROUP BY state"
        ).fetchall()
        counts = {r["state"]: r["n"] for r in rows}
        return {
            "total": sum(counts.values()),
            "pending": counts.get("PENDING", 0),
            "approved": counts.get("APPROVED", 0),
            "rejected": counts.get("REJECTED", 0),
            "consumed": counts.get("CONSUMED", 0),
            "expired": counts.get("EXPIRED", 0),
            "db_path": self.db_path,
            "ttl_seconds": self.ttl_seconds,
        }

    def close(self) -> None:
        self._conn.close()

    # ------------------------------------------------------------------
    # internos
    # ------------------------------------------------------------------

    @staticmethod
    def _is_expired(row: sqlite3.Row) -> bool:
        try:
            expires = datetime.fromisoformat(row["expires_at"])
        except ValueError:
            return True
        return _now() >= expires

    def _expire_stale(self) -> None:
        self._conn.execute(
            "UPDATE approvals SET state = 'EXPIRED'"
            " WHERE state = 'PENDING' AND expires_at < ?",
            (_iso(_now()),),
        )
        self._conn.commit()

    @staticmethod
    def _to_approval(row: sqlite3.Row) -> Approval:
        return Approval(
            approval_id=row["approval_id"],
            action_key=row["action_key"],
            action=row["action"],
            payload=json.loads(row["payload"]),
            state=row["state"],
            requested_at=row["requested_at"],
            expires_at=row["expires_at"],
            decided_at=row["decided_at"],
            decided_by=row["decided_by"],
        )
