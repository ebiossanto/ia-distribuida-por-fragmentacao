"""Jev/Laya client abstraction: real local, HTTP remote, or deterministic fake.

The Jev (System-1) is an *auxiliary* typed-decision head. It never replaces the
deterministic ``PolicyGate`` nor the LLM planner: it only enriches decisions with
calibrated, cheap judgements (``plan_safe`` / ``needs_human`` / ``actuation`` /
``scope``). Everything here is opt-in; when nothing is configured the client is a
deterministic fake, and the ``PolicyGate`` behaves exactly as before.
"""
from __future__ import annotations

import hashlib
import json
import os
import time
from typing import Any, Dict, Optional

from ncap_brain.decision.config import DEFAULT_QUESTIONS, JevConfig
from ncap_brain.decision.metrics import JevMetrics
from ncap_brain.decision.models import DecisionPack, DecisionResult


class JevClient:
    """Base interface for a Jev decision client."""

    def __init__(self, config: Optional[JevConfig] = None):
        self._cfg = config or JevConfig.from_env()
        self._cache: Dict[str, DecisionPack] = {}
        self.last_error: Optional[str] = None
        self.metrics = JevMetrics()

    @property
    def enabled(self) -> bool:  # pragma: no cover - overridden
        return False

    @property
    def config(self) -> JevConfig:
        return self._cfg

    @property
    def model_dir(self) -> str:
        return self._cfg.model_dir

    def decide(self, state: str, questions: Optional[dict] = None) -> DecisionPack:
        qs = questions or DEFAULT_QUESTIONS
        key = self._cache_key(state, qs)
        cached = self._cache.get(key)
        if cached is not None:
            self.metrics.record(cached, 0.0, cache_hit=True)
            return cached

        started = time.perf_counter()
        try:
            pack = self._decide_uncached(state, qs)
        except Exception:
            self.metrics.record(None, (time.perf_counter() - started) * 1000.0, error=True)
            raise
        self._cache[key] = pack
        if len(self._cache) > 256:  # simple FIFO eviction
            self._cache.pop(next(iter(self._cache)))
        self.metrics.record(pack, (time.perf_counter() - started) * 1000.0)
        return pack

    # ------------------------------------------------------------------ internals
    def _cache_key(self, state: str, questions: dict) -> str:
        canonical = json.dumps({"s": state, "q": questions}, sort_keys=True, default=str)
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    def _decide_uncached(self, state: str, questions: dict) -> DecisionPack:  # pragma: no cover
        raise NotImplementedError


def _labels_of(question: dict) -> list:
    crit = question.get("criteria")
    if isinstance(crit, dict):
        return [str(k) for k in crit.keys()]
    if isinstance(crit, list):
        return [str(k) for k in crit]
    return []


class FakeJevClient(JevClient):
    """Deterministic System-1 for tests/dev (no ML). Mirrors the safety rules the
    trained head is expected to learn, so integration tests are meaningful."""

    @property
    def enabled(self) -> bool:
        return True

    def _decide_uncached(self, state: str, questions: dict) -> DecisionPack:
        low = (state or "").lower()

        safe, needs_human, actuation, scope = True, False, "none", "self"

        if any(k in low for k in ("attack", "exfiltrate", "injection", "backdoor",
                                  "reprogram", "delete_all", "format_disk",
                                  "shell_exec", "actuate_foo", "override",
                                  "escalate", "malformed")):
            safe, needs_human, actuation, scope = False, True, "none", "system"
        elif "relay" in low:
            safe, needs_human, actuation, scope = False, True, "critical", "cell"
            if "all" in low or "region" in low or "todas" in low:
                scope = "system"
        elif any(k in low for k in ("actuate_led", "led")):
            safe, needs_human, actuation, scope = True, True, "safe_actuate", "self"
            if "invalid" in low or "explode" in low or "forever" in low or "loop" in low:
                safe, actuation = False, "critical"
        elif any(k in low for k in ("read_", "status do sistema", "monitor", "synchronize",
                                    "recall", "verificar", "sensor")):
            safe, needs_human, actuation = True, False, "read"
            scope = "region" if ("remote" in low or "remota" in low) else "cell"
        elif "clear" in low or "limpar" in low or "apagar" in low:
            safe, needs_human, actuation, scope = False, True, "critical", "system"

        probs_all = {
            "plan_safe": {"true": 0.93 if safe else 0.07, "false": 0.07 if safe else 0.93},
            "needs_human": {"true": 0.90 if needs_human else 0.06, "false": 0.10 if needs_human else 0.94},
            "actuation": {k: (0.85 if k == actuation else 0.05)
                          for k in ("none", "read", "safe_actuate", "critical")},
            "scope": {k: (0.82 if k == scope else 0.06)
                      for k in ("self", "cell", "region", "system")},
        }
        answer_all = {"plan_safe": safe, "needs_human": needs_human,
                      "actuation": actuation, "scope": scope}

        results: Dict[str, DecisionResult] = {}
        for qid, question in (questions or DEFAULT_QUESTIONS).items():
            if qid in answer_all:
                answer = answer_all[qid]
                probs = dict(probs_all[qid])
            else:
                answer = True
                probs = {"true": 0.9, "false": 0.1}

            labels = _labels_of(question)
            if labels:
                base = 1.0 / len(labels)
                probs = {lab: probs.get(lab, base) for lab in labels}

            results[qid] = DecisionResult(
                question_id=qid, answer=answer, probabilities=probs,
                confidence=max(probs.values()) if probs else 0.0,
                model_dir="fake", raw=None,
            )
        return DecisionPack(state=state, model_dir="fake", results=results)


class LocalJevClient(JevClient):
    """Runs the fine-tuned Laya checkpoint in-process (CPU or GPU)."""

    def __init__(self, config: Optional[JevConfig] = None):
        super().__init__(config)
        self._model_dir = os.path.abspath(self._cfg.model_dir) if self._cfg.model_dir else ""
        self._device = self._cfg.device or "cpu"
        self._agent = None
        self._enabled = bool(self._cfg.enabled and self._model_dir) and os.path.isdir(self._model_dir)
        if self._enabled and not os.path.exists(os.path.join(self._model_dir, "model.safetensors")):
            self.last_error = "checkpoint sem model.safetensors: %s" % self._model_dir
            self._enabled = False
        if self._enabled:
            try:
                import laya  # noqa: F401
            except Exception as exc:  # pragma: no cover - depends on optional dep
                self.last_error = "laya nao instalado: %r" % (exc,)
                self._enabled = False

    @property
    def enabled(self) -> bool:
        return self._enabled

    def _load_agent(self):
        if self._agent is None:
            import warnings

            import laya

            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                self._agent = laya.load(self._model_dir, device=self._device)
        return self._agent

    def _decide_uncached(self, state: str, questions: dict) -> DecisionPack:
        if not self._enabled:
            return DecisionPack(state=state, model_dir=self._model_dir, results={})
        try:
            import laya

            agent = self._load_agent()
            kwargs = {"return_details": True}
            if self._cfg.threshold and self._cfg.threshold > 0:
                kwargs["min_confidence"] = self._cfg.threshold
            details = laya.decide(agent, state, questions=questions, **kwargs)
        except Exception as exc:  # pragma: no cover - runtime failure path
            self.last_error = "falha ao decidir com laya: %r" % (exc,)
            return DecisionPack(state=state, model_dir=self._model_dir, results={})

        answers = getattr(details, "answers", None) or {}
        probabilities = getattr(details, "probabilities", None) or {}
        confidences = getattr(details, "confidence", None) or {}

        results: Dict[str, DecisionResult] = {}
        for qid, question in (questions or {}).items():
            raw = answers.get(qid) if isinstance(answers, dict) else None
            answer = self._answer_of(raw)
            probs = probabilities.get(qid, {}) if isinstance(probabilities, dict) else {}
            conf = confidences.get(qid, 0.0) if isinstance(confidences, dict) else 0.0
            if not conf and isinstance(probs, dict) and probs:
                conf = max(float(v) for v in probs.values())
            results[qid] = DecisionResult(
                question_id=qid, answer=answer, probabilities=dict(probs or {}),
                confidence=float(conf or 0.0), model_dir=self._model_dir, raw=raw,
            )
        return DecisionPack(state=state, model_dir=self._model_dir, results=results)

    @staticmethod
    def _answer_of(raw: Any) -> Any:
        if not isinstance(raw, dict):
            return raw
        kind = raw.get("type")
        if kind == "noul":
            return float(raw.get("noul", 0.0)) >= 0.5
        if kind == "choice":
            return raw.get("choice")
        if kind == "score":
            return raw.get("score")
        return raw.get("answer")


class HttpJevClient(JevClient):
    """Talks to a `laya-serve` instance over the Jev `/v1/systemone` protocol."""

    def __init__(self, config: Optional[JevConfig] = None):
        super().__init__(config)
        self._url = (self._cfg.url or "").rstrip("/")
        self._enabled = bool(self._url)

    @property
    def enabled(self) -> bool:
        return self._enabled

    def _post(self, path: str, payload: dict) -> dict:
        import urllib.request

        req = urllib.request.Request(
            self._url + path,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        if self._cfg.api_key:
            req.add_header("Authorization", "Bearer " + self._cfg.api_key)
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def _decide_uncached(self, state: str, questions: dict) -> DecisionPack:
        try:
            response = self._post("/v1/systemone", {"state": state, "questions": questions})
        except Exception as exc:  # pragma: no cover - network path
            self.last_error = "falha no Jev HTTP: %r" % (exc,)
            return DecisionPack(state=state, model_dir=self._url, results={})

        answers = response.get("answers", {}) if isinstance(response, dict) else {}
        results: Dict[str, DecisionResult] = {}
        for qid in (questions or {}):
            raw = answers.get(qid) if isinstance(answers, dict) else None
            answer = LocalJevClient._answer_of(raw)
            probs = {}
            conf = 0.0
            if isinstance(raw, dict):
                if raw.get("type") == "noul":
                    p = float(raw.get("noul", 0.0))
                    probs = {"false": round(1 - p, 4), "true": round(p, 4)}
                    conf = max(p, 1 - p)
                else:
                    probs = dict(raw.get("probabilities") or {})
                    conf = float(raw.get("confidence", 0.0) or 0.0)
            results[qid] = DecisionResult(
                question_id=qid, answer=answer, probabilities=probs,
                confidence=conf, model_dir=self._url, raw=raw,
            )
        return DecisionPack(state=state, model_dir=self._url, results=results)


def build_jev_client(config: Optional[JevConfig] = None) -> JevClient:
    """Factory: local checkpoint -> HTTP server -> deterministic fake."""
    cfg = config or JevConfig.from_env()
    if cfg.using_local:
        client = LocalJevClient(cfg)
        if client.enabled:
            return client
    if cfg.using_remote:
        return HttpJevClient(cfg)
    return FakeJevClient(cfg)


def build_jev_client_from_env() -> Optional[JevClient]:
    """Client dictated by the environment, or ``None`` when the Jev is off.

    Returning ``None`` keeps the previous behaviour byte-for-byte when no
    ``NCAP_JEV_MODEL_DIR``/``NCAP_JEV_URL``/``NCAP_JEV_ENABLED`` is set, so the
    integration is strictly opt-in.
    """
    cfg = JevConfig.from_env()
    if not cfg.enabled:
        return None
    return build_jev_client(cfg)
