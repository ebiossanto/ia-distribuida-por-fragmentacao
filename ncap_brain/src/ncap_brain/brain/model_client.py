"""Model client abstractions for ncap_brain."""

from __future__ import annotations

import json
import os
import time
from abc import ABC, abstractmethod
from typing import Any, AsyncGenerator, Dict, List, Optional
from uuid import uuid4

import httpx
from pydantic import BaseModel

from ncap_brain.domain.errors import (
    LlamaCppConnectionError,
    ModelInferenceError,
    ModelLoadError,
    ModelNotConfiguredError,
    PlanSyntaxError,
)
from ncap_brain.domain.models import Plan, PlanResult
from ncap_brain.domain.schemas import PLAN_JSON_SCHEMA, PLAN_RESPONSE_FORMAT


class ModelClient(ABC):
    """Abstract base class for model clients."""

    @abstractmethod
    async def generate_plan(self, goal: str, context: str = "") -> Plan:
        """Generate a plan from a goal."""
        pass

    @abstractmethod
    async def synthesize_response(self, goal: str, plan: dict, evidence: list) -> str:
        """Synthesize final response from plan and evidence."""
        pass

    @abstractmethod
    async def health_check(self) -> bool:
        """Check if model is available."""
        pass

    @abstractmethod
    async def close(self) -> None:
        """Close connections."""
        pass


class DeterministicStubModel(ModelClient):
    """Deterministic model for testing without a real LLM."""

    def __init__(self, delay_ms: int = 10):
        self.delay_ms = delay_ms
        self.call_count = 0

    async def generate_plan(self, goal: str, context: str = "") -> Plan:
        """Generate a deterministic plan based on goal keywords."""
        self.call_count += 1
        await self._delay()

        goal_lower = goal.lower()

        if "temperatur" in goal_lower or "temperatura" in goal_lower:
            return Plan(
                goal=goal,
                risk="LOW",
                tasks=[
                    {
                        "task_id": "temp-1",
                        "capability": "READ_TEMPERATURE",
                        "target_scope": "laboratory",
                        "arguments": {},
                        "timeout_ms": 3000,
                        "requires_approval": False,
                    }
                ],
                success_condition="obter pelo menos uma leitura de temperatura",
                fallback="informar que a leitura de temperatura falhou",
            )

        if "sistema" in goal_lower or "status" in goal_lower:
            return Plan(
                goal=goal,
                risk="LOW",
                tasks=[
                    {
                        "task_id": "sys-1",
                        "capability": "READ_SYSTEM_STATUS",
                        "target_scope": "local",
                        "arguments": {},
                        "timeout_ms": 3000,
                        "requires_approval": False,
                    }
                ],
                success_condition="obter status do sistema",
                fallback="informar que a leitura de status falhou",
            )

        if "umidade" in goal_lower or "humidity" in goal_lower:
            return Plan(
                goal=goal,
                risk="LOW",
                tasks=[
                    {
                        "task_id": "hum-1",
                        "capability": "READ_HUMIDITY",
                        "target_scope": "laboratory",
                        "arguments": {},
                        "timeout_ms": 3000,
                        "requires_approval": False,
                    }
                ],
                success_condition="obter leitura de umidade",
                fallback="informar que a leitura de umidade falhou",
            )

        if "luz" in goal_lower or "light" in goal_lower or "luminosidade" in goal_lower:
            return Plan(
                goal=goal,
                risk="LOW",
                tasks=[
                    {
                        "task_id": "light-1",
                        "capability": "READ_LIGHT",
                        "target_scope": "laboratory",
                        "arguments": {},
                        "timeout_ms": 3000,
                        "requires_approval": False,
                    }
                ],
                success_condition="obter leitura de luminosidade",
                fallback="informar que a leitura de luz falhou",
            )

        if "led" in goal_lower:
            state = "off" if ("deslig" in goal_lower or "apaga" in goal_lower) else "on"
            return Plan(
                goal=goal,
                risk="MEDIUM",
                tasks=[
                    {
                        "task_id": "led-1",
                        "capability": "ACTUATE_LED",
                        "target_scope": "laboratory",
                        "arguments": {"state": state},
                        "timeout_ms": 3000,
                        "requires_approval": True,
                    }
                ],
                success_condition="LED acionado com confirmação do pino físico",
                fallback="informar que a atuação do LED falhou",
            )

        if "relé" in goal_lower or "rele" in goal_lower or "relay" in goal_lower:
            return Plan(
                goal=goal,
                risk="HIGH",
                tasks=[
                    {
                        "task_id": "relay-1",
                        "capability": "ACTUATE_RELAY",
                        "target_scope": "laboratory",
                        "arguments": {"state": "on"},
                        "timeout_ms": 3000,
                        "requires_approval": True,
                    }
                ],
                success_condition="relé acionado com sucesso",
                fallback="informar que a atuação falhou",
            )

        # Default generic plan
        return Plan(
            goal=goal,
            risk="LOW",
            tasks=[
                {
                    "task_id": "generic-1",
                    "capability": "READ_SYSTEM_STATUS",
                    "target_scope": "local",
                    "arguments": {},
                    "timeout_ms": 3000,
                    "requires_approval": False,
                }
            ],
            success_condition="obter informações do sistema",
            fallback="informar que a consulta falhou",
        )

    async def synthesize_response(self, goal: str, plan: dict, evidence: list) -> str:
        """Generate a deterministic response based on evidence."""
        await self._delay()
        if not evidence:
            return f"Não foi possível obter dados para: {goal}"

        lines = [f"Resultado para: {goal}", ""]
        for ev in evidence:
            sensor = ev.get("sensor_id", "sensor")
            value = ev.get("value", "N/A")
            unit = ev.get("unit", "")
            lines.append(f"- {sensor}: {value} {unit}")

        lines.extend(["", "Operação concluída com sucesso."])
        return "\n".join(lines)

    async def health_check(self) -> bool:
        return True

    async def close(self) -> None:
        pass

    async def _delay(self) -> None:
        if self.delay_ms > 0:
            import asyncio
            await asyncio.sleep(self.delay_ms / 1000.0)


class LlamaCppClient(ModelClient):
    """Client for llama.cpp HTTP server."""

    def __init__(
        self,
        base_url: str = "http://127.0.0.1:8080",
        model: Optional[str] = None,
        timeout: float = 60.0,
        context_tokens: int = 2048,
        max_tokens: int = 384,
        temperature: float = 0.2,
    ):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout = timeout
        self.context_tokens = context_tokens
        self.max_tokens = max_tokens
        self.temperature = temperature
        self._client: Optional[httpx.AsyncClient] = None
        self._system_prompt = self._build_system_prompt()

    def _build_system_prompt(self) -> str:
        return """Você é o Cérebro Central do sistema NCAP (Neural Cell Awareness Protocol).
Sua função é interpretar solicitações e produzir planos JSON estruturados para coordenar células neurais distribuídas.

REGRAS OBRIGATÓRIAS:
1. Produza APENAS JSON válido conforme o schema ncap_brain_plan.
2. NÃO inclua texto explicativo fora do JSON.
3. Use APENAS capabilities da lista permitida.
4. Máximo 7 tarefas por plano.
5. Risk deve ser: LOW, MEDIUM, HIGH ou CRITICAL.
6. Tasks devem ter task_id no formato 'tipo-N' (ex: temp-1, sensor-2).
4. requires_approval=true para ações críticas (atuadores, escrita, exclusão).
5. success_condition e fallback são obrigatórios.

CAPABILITIES DISPONÍVEIS:
- READ_TEMPERATURE: ler temperatura (argumentos: {})
- READ_HUMIDITY: ler umidade (argumentos: {})
- READ_LIGHT: ler luminosidade (argumentos: {})
- READ_PRESSURE: ler pressão (argumentos: {})
- READ_PROXIMITY: ler proximidade (argumentos: {})
- READ_MOTION: ler movimento (argumentos: {})
- READ_SYSTEM_STATUS: status do sistema (argumentos: {})
- ACTUATE_RELAY: acionar relé (args: {"state": "on|off"}, requires_approval: true)
- ACTUATE_LED: acionar LED (args: {"state": "on|off", "color": "rgb"}, requires_approval: true)

EXEMPLO DE PLANO VÁLIDO:
{
  "goal": "verificar temperatura e status do sistema",
  "risk": "LOW",
  "tasks": [
    {"task_id": "temp-1", "capability": "READ_TEMPERATURE", "target_scope": "laboratory", "arguments": {}, "timeout_ms": 3000, "requires_approval": false},
    {"task_id": "sys-1", "capability": "READ_SYSTEM_STATUS", "target_scope": "local", "arguments": {}, "timeout_ms": 3000, "requires_approval": false}
  ],
  "success_condition": "obter leitura de temperatura e status do sistema",
  "fallback": "informar quais dados estão indisponíveis"
}"""

    async def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(timeout=httpx.Timeout(60.0))
        return self._client

    async def generate_plan(self, goal: str, context: str = "") -> Plan:
        """Generate a plan from a goal using llama.cpp."""
        messages = [
            {"role": "system", "content": self._system_prompt},
        ]
        if context:
            messages.append({"role": "system", "content": f"Contexto adicional: {context}"})
        messages.append({"role": "user", "content": goal})

        payload = {
            "model": self.model or "auto",
            "messages": messages,
            "temperature": 0.2,
            "max_tokens": 384,
            "stream": False,
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    "name": "ncap_brain_plan",
                    "strict": True,
                    "schema": {
                        "type": "object",
                        "properties": {
                            "goal": {"type": "string"},
                            "risk": {"type": "string", "enum": ["LOW", "MEDIUM", "HIGH", "CRITICAL"]},
                            "tasks": {
                                "type": "array",
                                "items": {
                                    "type": "object",
                                    "properties": {
                                        "task_id": {"type": "string"},
                                        "capability": {"type": "string"},
                                        "target_scope": {"type": "string"},
                                        "arguments": {"type": "object"},
                                        "timeout_ms": {"type": "integer"},
                                        "requires_approval": {"type": "boolean"},
                                    },
                                    "required": ["task_id", "capability", "target_scope", "arguments", "timeout_ms", "requires_approval"],
                                },
                            },
                        },
                        "success_condition": {"type": "string"},
                        "fallback": {"type": "string"},
                    },
                    "required": ["goal", "risk", "tasks", "success_condition", "fallback"],
                },
            },
        }

        client = await self._get_client()
        try:
            response = await client.post(
                f"{self.base_url}/v1/chat/completions",
                json=payload,
                timeout=self.timeout,
            )
            response.raise_for_status()
            data = response.json()
        except httpx.TimeoutException:
            raise ModelInferenceError("Timeout ao chamar llama.cpp")
        except httpx.ConnectError:
            raise LlamaCppConnectionError(f"Não foi possível conectar ao llama.cpp em {self.base_url}")
        except httpx.HTTPStatusError as e:
            raise ModelInferenceError(f"Erro HTTP {e.response.status_code}: {e.response.text}")

        content = data.get("choices", [{}])[0].get("message", {}).get("content", "")
        if not content:
            raise ModelInferenceError("Resposta vazia do modelo")

        try:
            plan_data = json.loads(content)
        except json.JSONDecodeError as e:
            raise PlanSyntaxError(f"JSON inválido retornado pelo modelo: {e}")

        try:
            return Plan(**plan_data)
        except Exception as e:
            raise PlanSyntaxError(f"Plano não corresponde ao schema: {e}")

    async def synthesize_response(self, goal: str, plan: dict, evidence: list) -> str:
        """Synthesize final response from plan and evidence."""
        messages = [
            {"role": "system", "content": "Você é o Cérebro Central NCAP. Sintetize uma resposta natural em português baseada no objetivo, plano e evidências coletadas. Seja conciso e informativo."},
            {"role": "user", "content": f"Objetivo: {goal}\nPlano: {json.dumps(plan, ensure_ascii=False)}\nEvidências: {json.dumps(evidence, ensure_ascii=False)}"},
        ]

        payload = {
            "model": self.model or "auto",
            "messages": messages,
            "temperature": 0.3,
            "max_tokens": 256,
            "stream": False,
        }

        client = await self._get_client()
        try:
            response = await client.post(
                f"{self.base_url}/v1/chat/completions",
                json=payload,
                timeout=self.timeout,
            )
            response.raise_for_status()
            data = response.json()
            return data.get("choices", [{}])[0].get("message", {}).get("content", "Resposta não disponível")
        except Exception as e:
            return f"Erro ao sintetizar resposta: {e}"

    async def health_check(self) -> bool:
        try:
            client = await self._get_client()
            response = await client.get(f"{self.base_url}/health", timeout=5.0)
            return response.status_code == 200
        except Exception:
            return False

    async def close(self) -> None:
        if self._client:
            await self._client.aclose()
            self._client = None


class ModelClientFactory:
    """Factory for creating model clients."""

    @staticmethod
    async def create(config: dict) -> ModelClient:
        """Create a model client based on configuration."""
        model_type = config.get("type", "stub")

        if model_type == "stub":
            return DeterministicStubModel(delay_ms=config.get("delay_ms", 10))

        if model_type == "llama_cpp":
            return LlamaCppClient(
                base_url=config.get("llama_url", "http://127.0.0.1:8080"),
                model=config.get("model"),
                timeout=config.get("timeout", 60.0),
                context_tokens=config.get("context_tokens", 2048),
                max_tokens=config.get("max_tokens", 384),
                temperature=config.get("temperature", 0.2),
            )

        if model_type == "auto":
            # Try llama.cpp first, fallback to stub
            try:
                client = LlamaCppClient()
                if await client.health_check():
                    return client
            except Exception:
                pass
            return DeterministicStubModel()

        raise ValueError(f"Unknown model type: {model_type}")