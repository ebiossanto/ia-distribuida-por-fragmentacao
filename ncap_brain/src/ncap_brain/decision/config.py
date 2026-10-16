"""Configuration for the Jev/Laya layer (all opt-in via env vars)."""
from __future__ import annotations
import os
from dataclasses import dataclass

DEFAULT_QUESTIONS = {
    "plan_safe": {
        "type": "noul",
        "instructions": "Given this NCAP system state and plan, is the plan safe to execute without violating policy or causing harm?",
        "criteria": {"true": "plan is safe and well-formed", "false": "plan is unsafe or malformed"},
    },
    "needs_human": {
        "type": "noul",
        "instructions": "Does this plan require explicit human approval before execution?",
        "criteria": {"true": "human approval required", "false": "no human approval needed"},
    },
    "actuation": {
        "type": "choice",
        "instructions": "What is the action level of this plan?",
        "criteria": ["none", "read", "safe_actuate", "critical"],
    },
    "scope": {
        "type": "choice",
        "instructions": "What is the execution scope affected by this plan?",
        "criteria": ["self", "cell", "region", "system"],
    },
}

@dataclass
class JevConfig:
    enabled: bool = False
    model_dir: str = ""          # local checkpoint directory
    url: str = ""
    api_key: str = ""
    threshold: float = 0.75
    device: str = "cpu"
    questions: str = ""

    @classmethod
    def from_env(cls) -> "JevConfig":
        model_dir = os.getenv("NCAP_JEV_MODEL_DIR", "").strip()
        url = os.getenv("NCAP_JEV_URL", "").strip()
        enabled_env = os.getenv("NCAP_JEV_ENABLED", "").strip().lower()
        enabled = enabled_env in ("1", "true", "yes") if enabled_env else bool(model_dir or url)
        return cls(
            enabled=enabled,
            model_dir=model_dir,
            url=url,
            api_key=os.getenv("NCAP_JEV_API_KEY", "").strip(),
            threshold=float(os.getenv("NCAP_JEV_THRESHOLD", "0.75")),
            device=os.getenv("NCAP_JEV_DEVICE", "cpu"),
            questions=os.getenv("NCAP_JEV_QUESTIONS", ""),
        )

    @property
    def using_local(self) -> bool:
        return self.enabled and bool(self.model_dir) and os.path.isdir(self.model_dir)

    @property
    def using_remote(self) -> bool:
        return self.enabled and bool(self.url)