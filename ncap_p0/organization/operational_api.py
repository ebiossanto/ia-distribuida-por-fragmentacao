from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import logging
import re
import threading

from .snapshot_limits import SnapshotStorageLimits

# Log de auditoria da API operacional. Nenhuma requisição é atendida em silêncio:
# todo acesso (inclusive os 404) passa por aqui e pode ser encaminhado para o
# coletor de logs do operador.
audit_log = logging.getLogger("ncap.operational")
_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "::1", "localhost"})

_METRIC_NAME = re.compile(r"[^a-zA-Z0-9_:]")


@dataclass(frozen=True)
class HealthThresholds:
    degraded_ratio: float = 0.70
    critical_ratio: float = 0.90

    def __post_init__(self) -> None:
        if not (0.0 < self.degraded_ratio < self.critical_ratio <= 1.0):
            raise ValueError("health ratios must satisfy 0 < degraded < critical <= 1")


def _prom_name(value: str) -> str:
    return _METRIC_NAME.sub("_", value)


def snapshot_utilization(store, limits: SnapshotStorageLimits) -> dict[str, float]:
    usage = store.snapshot_storage_usage()
    return {
        "snapshots": usage["snapshots"] / limits.max_active_snapshots,
        "items": usage["items"] / limits.max_total_items,
        "estimated_bytes": usage["bytes"] / limits.max_total_estimated_bytes,
    }


def snapshot_health(store, limits: SnapshotStorageLimits,
                    thresholds: HealthThresholds | None = None,
                    now: datetime | None = None) -> dict:
    thresholds = thresholds or HealthThresholds()
    current = now or datetime.now(timezone.utc)
    metrics = store.snapshot_metrics()
    utilization = snapshot_utilization(store, limits)
    maximum = max(utilization.values(), default=0.0)
    reasons = []
    if maximum >= thresholds.critical_ratio:
        level = "CRITICAL"
        reasons.append("snapshot storage utilization reached the critical threshold")
    elif maximum >= thresholds.degraded_ratio:
        level = "DEGRADED"
        reasons.append("snapshot storage utilization reached the degraded threshold")
    else:
        level = "HEALTHY"
    counters = metrics["counters"]
    rejected = sum(value for name, value in counters.items() if name.startswith("rejected_"))
    pressure = counters.get("deleted_pressure_total", 0)
    if level == "HEALTHY" and (rejected > 0 or pressure > 0):
        level = "DEGRADED"
        reasons.append("snapshot pressure or limit rejection has occurred")
    return {
        "status": level,
        "component": "anti_entropy_snapshot_store",
        "checked_at": current.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"),
        "utilization": utilization,
        "usage": metrics["gauges"],
        "limits": asdict(limits),
        "thresholds": asdict(thresholds),
        "signals": {"rejected_total": rejected, "pressure_evictions_total": pressure},
        "reasons": reasons,
    }


def liveness(now: datetime | None = None) -> dict:
    current = now or datetime.now(timezone.utc)
    return {
        "status": "LIVE",
        "component": "ncap_operational_api",
        "checked_at": current.astimezone(timezone.utc).isoformat().replace("+00:00", "Z"),
    }


def readiness(store, limits: SnapshotStorageLimits,
              thresholds: HealthThresholds | None = None,
              now: datetime | None = None) -> dict:
    health = snapshot_health(store, limits, thresholds, now)
    ready = health["status"] != "CRITICAL"
    return {
        "status": "READY" if ready else "NOT_READY",
        "ready": ready,
        "health_status": health["status"],
        "component": health["component"],
        "checked_at": health["checked_at"],
        "reasons": health["reasons"],
    }


def prometheus_snapshot_metrics(store, limits: SnapshotStorageLimits,
                                namespace: str = "ncap",
                                thresholds: HealthThresholds | None = None) -> str:
    metrics = store.snapshot_metrics()
    lines = []
    descriptions = {
        "active_snapshots": "Current number of active anti-entropy snapshots.",
        "active_items": "Current number of items held by anti-entropy snapshots.",
        "active_estimated_bytes": "Estimated bytes held by active anti-entropy snapshots.",
    }
    for name, value in sorted(metrics["gauges"].items()):
        metric = _prom_name(f"{namespace}_snapshot_{name}")
        lines.extend([f"# HELP {metric} {descriptions.get(name, name)}",
                      f"# TYPE {metric} gauge", f"{metric} {value}"])
    for name, value in sorted(metrics["counters"].items()):
        base = name[:-6] if name.endswith("_total") else name
        metric = _prom_name(f"{namespace}_snapshot_{base}_total")
        lines.extend([f"# HELP {metric} Accumulated snapshot event count for {base}.",
                      f"# TYPE {metric} counter", f"{metric} {value}"])
    values = {
        "max_active_snapshots": limits.max_active_snapshots,
        "max_items_per_snapshot": limits.max_items_per_snapshot,
        "max_total_items": limits.max_total_items,
        "max_total_estimated_bytes": limits.max_total_estimated_bytes,
    }
    for name, value in sorted(values.items()):
        metric = _prom_name(f"{namespace}_snapshot_limit_{name}")
        lines.extend([f"# HELP {metric} Configured snapshot storage limit {name}.",
                      f"# TYPE {metric} gauge", f"{metric} {value}"])
    for name, value in sorted(snapshot_utilization(store, limits).items()):
        metric = _prom_name(f"{namespace}_snapshot_utilization_{name}_ratio")
        lines.extend([f"# HELP {metric} Snapshot capacity utilization ratio for {name}.",
                      f"# TYPE {metric} gauge", f"{metric} {value:.6f}"])
    health = snapshot_health(store, limits, thresholds)
    health_metric = _prom_name(f"{namespace}_operational_health_status")
    lines.extend([f"# HELP {health_metric} One-hot operational health status.",
                  f"# TYPE {health_metric} gauge"])
    for status in ("HEALTHY", "DEGRADED", "CRITICAL"):
        lines.append(f'{health_metric}{{status="{status}"}} {1 if health["status"] == status else 0}')
    ready_metric = _prom_name(f"{namespace}_operational_ready")
    lines.extend([f"# HELP {ready_metric} Whether the node is ready to serve traffic.",
                  f"# TYPE {ready_metric} gauge",
                  f"{ready_metric} {0 if health['status'] == 'CRITICAL' else 1}"])
    live_metric = _prom_name(f"{namespace}_operational_live")
    lines.extend([f"# HELP {live_metric} Whether the operational process is live.",
                  f"# TYPE {live_metric} gauge", f"{live_metric} 1"])
    return "\n".join(lines) + "\n"


def make_operational_handler(store, limits: SnapshotStorageLimits,
                             thresholds: HealthThresholds | None = None,
                             namespace: str = "ncap",
                             store_lock: threading.Lock | None = None):
    lock = store_lock or threading.Lock()

    class OperationalHandler(BaseHTTPRequestHandler):
        server_version = "NCAPOperational/1.2"

        def log_message(self, format, *args):
            # Auditoria: registra método, rota, origem e código de resposta.
            audit_log.info("%s - %s", self.address_string(), format % args)

        def _send(self, status: int, content_type: str, body: bytes) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def do_HEAD(self):
            self.do_GET()

        def do_GET(self):
            path = self.path.split("?", 1)[0]
            if path == "/metrics":
                # O SQLite é compartilhado entre as threads do servidor: todo
                # acesso ao store é serializado por um trinco exclusivo.
                with lock:
                    body = prometheus_snapshot_metrics(
                        store, limits, namespace, thresholds
                    ).encode("utf-8")
                self._send(200, "text/plain; version=0.0.4; charset=utf-8", body)
                return
            if path in ("/live", "/livez"):
                self._send(200, "application/json; charset=utf-8",
                           json.dumps(liveness(), sort_keys=True).encode("utf-8"))
                return
            if path in ("/ready", "/readyz"):
                with lock:
                    state = readiness(store, limits, thresholds)
                self._send(200 if state["ready"] else 503,
                           "application/json; charset=utf-8",
                           json.dumps(state, sort_keys=True).encode("utf-8"))
                return
            if path == "/health":
                with lock:
                    health = snapshot_health(store, limits, thresholds)
                self._send(503 if health["status"] == "CRITICAL" else 200,
                           "application/json; charset=utf-8",
                           json.dumps(health, sort_keys=True).encode("utf-8"))
                return
            self._send(404, "application/json; charset=utf-8",
                       json.dumps({"error": "not_found"}).encode("utf-8"))

    return OperationalHandler


def require_loopback_opt_in(host: str, *, explicitly_allowed: bool = False) -> None:
    """Bloqueia exposição fora do loopback sem opt-in explícito do operador.

    Servir métricas e saúde em todas as interfaces divulga limites, utilização
    e contadores operacionais a qualquer um que alcance a porta. Só acontece
    quando o operador pede, e nunca por default.
    """
    if explicitly_allowed or host in _LOOPBACK_HOSTS:
        return
    raise ValueError(
        f"refusing to bind operational API to {host!r}: non-loopback exposure "
        "requires explicitly_allowed=True (or NCAP_OPERATIONAL_EXPOSE=yes)"
    )


def serve_operational_api(store, limits: SnapshotStorageLimits,
                          host: str = "127.0.0.1", port: int = 9108,
                          thresholds: HealthThresholds | None = None,
                          namespace: str = "ncap",
                          *, explicitly_allowed: bool = False) -> ThreadingHTTPServer:
    require_loopback_opt_in(host, explicitly_allowed=explicitly_allowed)
    server = ThreadingHTTPServer(
        (host, port), make_operational_handler(store, limits, thresholds, namespace)
    )
    server.serve_forever()
    return server
