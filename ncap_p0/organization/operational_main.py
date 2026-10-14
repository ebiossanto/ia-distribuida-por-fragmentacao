"""Ponto de entrada da API operacional (métricas, saúde e prontidão).

Nada aqui é iniciado por importação: só `main()` sobe servidor, e somente
quando o operador executa o módulo explicitamente.

Regras de segurança desta entrada:

* **não há caminho de banco por default** — `NCAP_DB_PATH` é obrigatório,
  porque criar arquivo de persistência sem o operador pedir seria
  persistência não autorizada (§D do roadmap);
* **o bind fica em loopback por default** — expor em todas as interfaces
  exige `NCAP_OPERATIONAL_EXPOSE=yes`, que é um opt-in deliberado;
* o acesso ao SQLite é serializado pelo trinco do handler
  (`ncap_p0.organization.operational_api`), pois `ThreadingHTTPServer`
  atende requisições em várias threads.
"""
from __future__ import annotations

import os
import sqlite3

from .governance_persistence import SQLiteGovernanceStore
from .operational_api import HealthThresholds, serve_operational_api
from .snapshot_limits import SnapshotStorageLimits

LOOPBACK_HOST = "127.0.0.1"


def database_path(environ: dict | None = None) -> str:
    """Caminho do banco. Obrigatório: nenhum arquivo é criado por conta própria."""
    env = os.environ if environ is None else environ
    path = env.get("NCAP_DB_PATH", "").strip()
    if not path:
        raise SystemExit(
            "NCAP_DB_PATH is not set. Refusing to create or open a governance "
            "database implicitly; set NCAP_DB_PATH explicitly to a path you "
            "own."
        )
    return path


def bind_host(environ: dict | None = None) -> tuple[str, bool]:
    """`(host, explicitly_allowed)` — loopback por default, exposição com opt-in."""
    env = os.environ if environ is None else environ
    host = env.get("NCAP_OPERATIONAL_HOST", "").strip() or LOOPBACK_HOST
    expose = env.get("NCAP_OPERATIONAL_EXPOSE", "").strip().lower()
    if expose in ("1", "true", "yes", "on"):
        return host, True
    if host in (LOOPBACK_HOST, "::1", "localhost"):
        return host, False
    raise SystemExit(
        f"NCAP_OPERATIONAL_HOST={host!r} is outside loopback and "
        "NCAP_OPERATIONAL_EXPOSE is not set. Exposure must be opted into "
        "explicitly."
    )


def main() -> None:
    connection = sqlite3.connect(database_path(), check_same_thread=False)
    connection.execute("PRAGMA foreign_keys=ON")
    connection.execute("PRAGMA journal_mode=WAL")
    store = SQLiteGovernanceStore(connection)
    limits = SnapshotStorageLimits(
        max_active_snapshots=int(os.environ.get("NCAP_MAX_ACTIVE_SNAPSHOTS", 128)),
        max_items_per_snapshot=int(os.environ.get("NCAP_MAX_ITEMS_PER_SNAPSHOT", 10000)),
        max_total_items=int(os.environ.get("NCAP_MAX_TOTAL_ITEMS", 100000)),
        max_total_estimated_bytes=int(os.environ.get("NCAP_MAX_TOTAL_BYTES", 67108864)),
    )
    thresholds = HealthThresholds(
        float(os.environ.get("NCAP_DEGRADED_RATIO", 0.70)),
        float(os.environ.get("NCAP_CRITICAL_RATIO", 0.90)),
    )
    host, exposed = bind_host()
    serve_operational_api(
        store, limits, host,
        int(os.environ.get("NCAP_OPERATIONAL_PORT", 9108)),
        thresholds, explicitly_allowed=exposed,
    )


if __name__ == "__main__":
    main()
