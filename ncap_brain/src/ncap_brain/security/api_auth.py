"""API key authentication for the brain HTTP API.

Fecha a divida da "autenticacao da API": com chaves configuradas, TODOS os
endpoints exigem ``Authorization: Bearer <chave>`` ou ``X-API-Key: <chave>``
(401 caso contrario). Varias chaves podem valer ao mesmo tempo — isso e o
que permite rotacao com janela de sobreposicao, igual a filosofia de
rotacao de chaves do NCAP.

Sem chaves configuradas o servidor sobre em modo dev (autenticacao
desligada, com aviso explicito no log). Nenhuma persistencia: as chaves
vem de fora (env/config), o modulo nao grava nada.
"""

from __future__ import annotations

import os
import secrets
from typing import Iterable, List, Optional

AUTH_HEADER = "authorization"
API_KEY_HEADER = "x-api-key"
BEARER_PREFIX = "bearer "


def load_api_keys_from_env(var: str = "NCAP_API_KEY") -> List[str]:
    """Chaves configuradas via env, separadas por virgula.

    Duas chaves simultaneas = janela de sobreposicao para rotacao segura:
    emita a nova, reinicie, entao remova a antiga.
    """
    raw = os.getenv(var, "")
    return [k.strip() for k in raw.split(",") if k.strip()]


def generate_api_key() -> str:
    """Nova chave aleatoria (256 bits, URL-safe)."""
    return secrets.token_urlsafe(32)


class ApiKeyAuth:
    """Verificacao de chave de API (comparacao em tempo constante)."""

    def __init__(self, keys: Optional[Iterable[str]] = None):
        # Copia defensiva e descarte de chaves vazias.
        self._keys = [k for k in (keys or []) if k]

    @property
    def enabled(self) -> bool:
        return bool(self._keys)

    @property
    def key_count(self) -> int:
        return len(self._keys)

    @staticmethod
    def extract_key(headers) -> Optional[str]:
        """Extrai a chave do cabecalho Bearer ou X-API-Key (ou None)."""
        auth = headers.get(AUTH_HEADER)
        if auth and auth.lower().startswith(BEARER_PREFIX):
            return auth[len(BEARER_PREFIX):].strip()
        api_key = headers.get(API_KEY_HEADER)
        if api_key:
            return api_key.strip()
        return None

    def is_valid(self, key: Optional[str]) -> bool:
        """True quando a chave e aceita (ou quando a autenticacao esta desligada)."""
        if not self.enabled:
            return True  # modo dev: nenhuma chave configurada
        if not key:
            return False
        # Compara contra TODAS as chaves; secrets.compare_digest e const-time
        # e nao vaza a posicao da chave correta.
        valid = False
        for configured in self._keys:
            if secrets.compare_digest(
                key.encode("utf-8"), configured.encode("utf-8")
            ):
                valid = True
        return valid
