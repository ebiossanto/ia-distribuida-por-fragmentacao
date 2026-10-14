from __future__ import annotations

from collections import OrderedDict, defaultdict, deque
from copy import deepcopy
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
import heapq
import itertools
import random
from typing import Any, Callable, Deque, Dict, List, Optional

from .model import TinyMLP
from .protocol import make_message, validate_message
from .security import sign_message, verify_message


@dataclass
class Peer:
    cell_id: str
    capabilities: List[str]
    input_size: int
    output_size: int
    last_seen: datetime
    lease_seconds: int = 30
    secret: bytes = b"ncap-p0-laboratory-key"
    key_id: str = "lab-key-1"
    ack_timeout_ms: int = 50
    max_retries: int = 3

    def alive(self, now: datetime) -> bool:
        return now <= self.last_seen + timedelta(seconds=self.lease_seconds)


class Registry:
    """Authorized in-memory discovery registry for P0."""

    def __init__(self) -> None:
        self._cells: Dict[str, Dict[str, Any]] = {}

    def register(self, manifest: Dict[str, Any], now: datetime) -> None:
        entry = deepcopy(manifest)
        entry["last_seen"] = now
        self._cells[manifest["cell_id"]] = entry

    def heartbeat(self, cell_id: str, now: datetime) -> None:
        if cell_id in self._cells:
            self._cells[cell_id]["last_seen"] = now

    def unregister(self, cell_id: str) -> None:
        self._cells.pop(cell_id, None)

    def discover(self, requester: str, now: datetime) -> List[Peer]:
        peers: List[Peer] = []
        for cell_id, item in self._cells.items():
            if cell_id == requester:
                continue
            peer = Peer(
                cell_id=cell_id,
                capabilities=list(item["capabilities"]),
                input_size=item["input_size"],
                output_size=item["output_size"],
                last_seen=item["last_seen"],
                lease_seconds=item["lease_seconds"],
            )
            if peer.alive(now):
                peers.append(peer)
        return sorted(peers, key=lambda p: p.cell_id)


class SimulatedTransport:
    """Deterministic event queue with configurable latency and packet loss."""

    def __init__(self, seed: int = 1, latency_ms: int = 5,
                 loss_rate: float = 0.0) -> None:
        if not 0.0 <= loss_rate <= 1.0:
            raise ValueError("loss_rate must be between 0 and 1")
        self.rng = random.Random(seed)
        self.latency_ms = latency_ms
        self.loss_rate = loss_rate
        self.handlers: Dict[str, Callable[[Dict[str, Any], datetime], None]] = {}
        self.queue: List[Any] = []
        self.sequence = itertools.count()
        self.sent = 0
        self.dropped = 0
        self.partitions: set[frozenset[str]] = set()

    def partition(self, a: str, b: str) -> None:
        self.partitions.add(frozenset((a, b)))

    def heal(self, a: str, b: str) -> None:
        self.partitions.discard(frozenset((a, b)))

    def subscribe(self, cell_id: str,
                  handler: Callable[[Dict[str, Any], datetime], None]) -> None:
        self.handlers[cell_id] = handler

    def unsubscribe(self, cell_id: str) -> None:
        self.handlers.pop(cell_id, None)

    def publish(self, destination: str, message: Dict[str, Any], now: datetime) -> None:
        self.sent += 1
        if frozenset((message.get("source", ""), destination)) in self.partitions:
            self.dropped += 1
            return
        if self.rng.random() < self.loss_rate:
            self.dropped += 1
            return
        deliver_at = now + timedelta(milliseconds=self.latency_ms)
        heapq.heappush(self.queue, (deliver_at, next(self.sequence), destination, deepcopy(message)))

    def deliver_due(self, now: datetime) -> int:
        delivered = 0
        while self.queue and self.queue[0][0] <= now:
            deliver_at, _, destination, message = heapq.heappop(self.queue)
            handler = self.handlers.get(destination)
            if handler:
                handler(message, deliver_at)
                delivered += 1
            else:
                self.dropped += 1
        return delivered


@dataclass
class NeuralCell:
    cell_id: str
    model: TinyMLP
    capability: str
    registry: Registry
    transport: SimulatedTransport
    max_message_bytes: int = 4096
    lease_seconds: int = 30
    secret: bytes = b"ncap-p0-laboratory-key"
    key_id: str = "lab-key-1"
    ack_timeout_ms: int = 50
    max_retries: int = 3
    state: str = "CREATED"
    peers: Dict[str, Peer] = field(default_factory=dict)
    events: List[Dict[str, Any]] = field(default_factory=list)
    results: Dict[str, List[float]] = field(default_factory=dict)
    metrics: Dict[str, int] = field(default_factory=lambda: defaultdict(int))

    def __post_init__(self) -> None:
        self._seen: OrderedDict[str, None] = OrderedDict()
        self._history: Deque[List[float]] = deque(maxlen=32)
        self._pending: Dict[str, Dict[str, Any]] = {}
        self.trusted_keys = {self.key_id: self.secret}

    def manifest(self) -> Dict[str, Any]:
        return {
            "cell_id": self.cell_id,
            "capabilities": [self.capability],
            "input_size": self.model.input_size,
            "output_size": self.model.output_size,
            "numeric_format": "float32",
            "max_message_bytes": self.max_message_bytes,
            "lease_seconds": self.lease_seconds,
            "protocol_version": "0.1",
        }

    def emit(self, event: str, now: datetime, **details: Any) -> None:
        self.events.append({"event": event, "cell_id": self.cell_id,
                            "at": now.isoformat(), **details})

    def start(self, now: datetime) -> None:
        self.state = "VALIDATING"
        if self.model.input_size < 1 or self.model.output_size < 1:
            self.state = "FAILED"
            raise ValueError("invalid model dimensions")
        self.registry.register(self.manifest(), now)
        self.transport.subscribe(self.cell_id, self.receive)
        self.state = "READY"
        self.emit("CELL_STARTED", now)

    def stop(self, now: datetime) -> None:
        self.registry.unregister(self.cell_id)
        self.transport.unsubscribe(self.cell_id)
        self.state = "STOPPED"
        self.emit("CELL_STOPPED", now)

    def heartbeat(self, now: datetime) -> None:
        self.registry.heartbeat(self.cell_id, now)
        self.metrics["heartbeats"] += 1

    def discover(self, now: datetime) -> None:
        latest = {p.cell_id: p for p in self.registry.discover(self.cell_id, now)}
        for cell_id in latest.keys() - self.peers.keys():
            self.emit("PEER_DISCOVERED", now, peer_id=cell_id)
        for cell_id in self.peers.keys() - latest.keys():
            self.emit("PEER_EXPIRED", now, peer_id=cell_id)
        self.peers = latest

    def submit(self, destination: str, values: List[float], now: datetime,
               *, route: Optional[List[str]] = None,
               correlation_id: Optional[str] = None) -> str:
        payload = {
            "operation": "vector.transform",
            "shape": [len(values)],
            "values": values,
            "route": route or [],
            "reply_to": self.cell_id,
        }
        message = make_message("TASK", self.cell_id, destination, payload,
                               correlation_id=correlation_id, now=now)
        message = sign_message(message, self.key_id, self.secret)
        self.transport.publish(destination, message, now)
        self._pending[message["message_id"]] = {"message": deepcopy(message), "destination": destination, "deadline": now + timedelta(milliseconds=self.ack_timeout_ms), "retries": 0}
        self.metrics["messages_sent"] += 1
        return message["correlation_id"]

    def _remember(self, message_id: str) -> bool:
        if message_id in self._seen:
            return False
        self._seen[message_id] = None
        if len(self._seen) > 256:
            self._seen.popitem(last=False)
        return True

    def receive(self, message: Dict[str, Any], now: datetime) -> None:
        self.metrics["messages_received"] += 1
        try:
            validate_message(message, now=now, max_message_bytes=self.max_message_bytes)
            if not verify_message(message, self.trusted_keys):
                raise ValueError("authentication failed")
            if message["destination"] not in {self.cell_id, "*"}:
                raise ValueError("message addressed to another cell")
            if not self._remember(message["message_id"]):
                self.metrics["duplicates_rejected"] += 1
                return
            if message["message_type"] == "ACK":
                acknowledged = message["payload"].get("acknowledged_message_id")
                if acknowledged in self._pending:
                    self._pending.pop(acknowledged, None)
                    self.metrics["acks_received"] += 1
                return
            if message["message_type"] in {"TASK", "RESULT"}:
                self._send_ack(message, now)
            if message["message_type"] == "TASK":
                self._handle_task(message, now)
            elif message["message_type"] == "RESULT":
                values = [float(v) for v in message["payload"]["values"]]
                self.results[message["correlation_id"]] = values
                self.emit("RESULT_RECEIVED", now, correlation_id=message["correlation_id"])
            elif message["message_type"] == "HEARTBEAT":
                self.metrics["peer_heartbeats"] += 1
        except (ValueError, KeyError, TypeError) as exc:
            self.metrics["messages_rejected"] += 1
            self.emit("MESSAGE_REJECTED", now, reason=str(exc))

    def _send_ack(self, message: Dict[str, Any], now: datetime) -> None:
        ack = make_message("ACK", self.cell_id, message["source"], {"acknowledged_message_id": message["message_id"], "status": "RECEIVED"}, correlation_id=message["correlation_id"], now=now)
        ack = sign_message(ack, self.key_id, self.secret)
        self.transport.publish(ack["destination"], ack, now)
        self.metrics["acks_sent"] += 1

    def retry_due(self, now: datetime) -> None:
        for message_id, item in list(self._pending.items()):
            if now < item["deadline"]:
                continue
            if item["retries"] >= self.max_retries:
                self._pending.pop(message_id, None)
                self.metrics["delivery_failures"] += 1
                self.emit("DELIVERY_FAILED", now, message_id=message_id)
                continue
            self.transport.publish(item["destination"], item["message"], now)
            item["retries"] += 1
            item["deadline"] = now + timedelta(milliseconds=self.ack_timeout_ms)
            self.metrics["retries"] += 1

    def _handle_task(self, message: Dict[str, Any], now: datetime) -> None:
        payload = message["payload"]
        values = payload["values"]
        if payload.get("operation") != "vector.transform":
            raise ValueError("unsupported operation")
        if payload.get("shape") != [self.model.input_size]:
            raise ValueError("incompatible input shape")
        self.state = "PROCESSING"
        output = self.model.infer(values)
        self._history.append(output)
        self.metrics["inferences"] += 1
        self.emit("INFERENCE_COMPLETED", now, correlation_id=message["correlation_id"])
        route = list(payload.get("route", []))
        if route:
            destination = route.pop(0)
            forwarded = deepcopy(message)
            forwarded["destination"] = destination
            forwarded["source"] = self.cell_id
            forwarded["hop_count"] += 1
            forwarded["payload"] = {
                "operation": "vector.transform",
                "shape": [len(output)],
                "values": output,
                "route": route,
                "reply_to": payload.get("reply_to", message["source"]),
            }
            forwarded = sign_message(forwarded, self.key_id, self.secret)
            self.transport.publish(destination, forwarded, now)
            self.metrics["messages_forwarded"] += 1
            self.emit("MESSAGE_FORWARDED", now, destination=destination)
        else:
            result = make_message(
                "RESULT", self.cell_id, payload.get("reply_to", message["source"]),
                {"shape": [len(output)], "values": output,
                 "origin_task": message["message_id"]},
                correlation_id=message["correlation_id"], now=now,
            )
            result = sign_message(result, self.key_id, self.secret)
            self.transport.publish(result["destination"], result, now)
            self.metrics["messages_sent"] += 1
        self.state = "READY"


class Simulation:
    def __init__(self, seed: int = 1, latency_ms: int = 5,
                 loss_rate: float = 0.0) -> None:
        self.now = datetime(2026, 1, 1, tzinfo=timezone.utc)
        self.registry = Registry()
        self.transport = SimulatedTransport(seed, latency_ms, loss_rate)
        self.cells: Dict[str, NeuralCell] = {}

    def add_cell(self, cell_id: str, input_size: int, output_size: int,
                 capability: str, seed: int) -> NeuralCell:
        cell = NeuralCell(
            cell_id=cell_id,
            model=TinyMLP.seeded(seed, input_size, 16, output_size),
            capability=capability,
            registry=self.registry,
            transport=self.transport,
        )
        cell.start(self.now)
        self.cells[cell_id] = cell
        return cell

    def tick(self, milliseconds: int = 10) -> int:
        self.now += timedelta(milliseconds=milliseconds)
        delivered = self.transport.deliver_due(self.now)
        for cell in self.cells.values():
            cell.retry_due(self.now)
        return delivered

    def run_until_idle(self, max_ticks: int = 1000) -> None:
        for _ in range(max_ticks):
            delivered = self.tick()
            if not self.transport.queue and delivered == 0:
                return
        raise TimeoutError("simulation did not become idle")
