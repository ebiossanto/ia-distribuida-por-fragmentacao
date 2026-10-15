"""Episodic (long-term) memory for the Central Brain.

Persiste em SQLite cada plano já executado ("episódio"): objetivo, resultado,
contagens e os digests SHA-256 das evidências. Diferente da memória
operacional (em memória e volátil), a episódica sobrevive a reinícios e
serve ao planejador como experiência acumulada: o que já foi tentado, com
qual resultado e sob qual prova.

Sem replicação automática: o banco é local e só muda por chamadas explícitas.
"""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Dict, List, Optional, Sequence

from .operational import DEFAULT_SESSION

_SCHEMA = """
CREATE TABLE IF NOT EXISTS episodes (
    episode_id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL,
    goal TEXT NOT NULL,
    success INTEGER NOT NULL,
    summary TEXT NOT NULL,
    task_count INTEGER NOT NULL,
    evidence_count INTEGER NOT NULL,
    evidence_digests TEXT NOT NULL,
    timestamp TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_episodes_session ON episodes(session_id);
"""


@dataclass(frozen=True)
class Episode:
    """One completed plan execution, persisted."""

    episode_id: int
    session_id: str
    goal: str
    success: bool
    summary: str
    task_count: int
    evidence_count: int
    evidence_digests: tuple
    timestamp: str

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> "Episode":
        return cls(
            episode_id=row["episode_id"],
            session_id=row["session_id"],
            goal=row["goal"],
            success=bool(row["success"]),
            summary=row["summary"],
            task_count=row["task_count"],
            evidence_count=row["evidence_count"],
            evidence_digests=tuple(json.loads(row["evidence_digests"])),
            timestamp=row["timestamp"],
        )


class EpisodicMemory:
    """SQLite-backed store of completed plan executions.

    ``db_path`` ``":memory:"`` (padrão) mantém tudo em RAM — útil em testes;
    um caminho de arquivo persiste entre reinícios.
    """

    def __init__(self, db_path: str = ":memory:"):
        self.db_path = db_path
        self._conn = sqlite3.connect(db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(_SCHEMA)
        self._conn.commit()

    def record(
        self,
        session_id: str,
        goal: str,
        success: bool,
        summary: str = "",
        task_count: int = 0,
        evidence: Optional[Sequence[Dict]] = None,
    ) -> Episode:
        """Persist one executed plan; returns the stored episode.

        ``evidence`` e a lista de registros de evidencia (dicts com chave
        ``digest``); apenas os digests sao guardados — o valor completo ja
        vive no resultado do plano e no log da tarefa.
        """
        digests = [
            str(ev["digest"]) for ev in (evidence or [])
            if isinstance(ev, dict) and ev.get("digest")
        ]
        cur = self._conn.execute(
            "INSERT INTO episodes (session_id, goal, success, summary,"
            " task_count, evidence_count, evidence_digests, timestamp)"
            " VALUES (?,?,?,?,?,?,?,?)",
            (
                session_id or DEFAULT_SESSION,
                goal,
                1 if success else 0,
                summary[:500],
                max(0, int(task_count)),
                len(evidence or []),
                json.dumps(digests),
                datetime.now(timezone.utc).isoformat(),
            ),
        )
        self._conn.commit()
        episode = self.get(int(cur.lastrowid))
        assert episode is not None  # acabou de ser gravado
        return episode

    def get(self, episode_id: int) -> Optional[Episode]:
        row = self._conn.execute(
            "SELECT * FROM episodes WHERE episode_id = ?", (episode_id,)
        ).fetchone()
        return Episode.from_row(row) if row else None

    def recall(self, session_id: str = DEFAULT_SESSION, last_n: int = 5) -> List[Episode]:
        """Last ``last_n`` episodes of a session, oldest first."""
        if last_n < 1:
            raise ValueError("last_n must be >= 1")
        rows = self._conn.execute(
            "SELECT * FROM episodes WHERE session_id = ?"
            " ORDER BY episode_id DESC LIMIT ?",
            (session_id, last_n),
        ).fetchall()
        return [Episode.from_row(r) for r in reversed(rows)]

    def search_goals(self, text: str, limit: int = 10) -> List[Episode]:
        """Episodes whose goal contains ``text`` (case-insensitive), newest first."""
        rows = self._conn.execute(
            "SELECT * FROM episodes WHERE goal LIKE ?"
            " ORDER BY episode_id DESC LIMIT ?",
            (f"%{text}%", max(1, limit)),
        ).fetchall()
        return [Episode.from_row(r) for r in rows]

    def stats(self) -> Dict:
        row = self._conn.execute(
            "SELECT COUNT(*) AS total,"
            " COALESCE(SUM(success), 0) AS successes,"
            " COUNT(DISTINCT session_id) AS sessions"
            " FROM episodes"
        ).fetchone()
        total = row["total"]
        successes = row["successes"]
        return {
            "total": total,
            "successes": successes,
            "failures": total - successes,
            "sessions": row["sessions"],
            "db_path": self.db_path,
        }

    def close(self) -> None:
        self._conn.close()
