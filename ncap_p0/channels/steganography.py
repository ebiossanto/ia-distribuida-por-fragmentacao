"""Canal esteganográfico de laboratório (NCAP P0.8+).

Embute **envelope NCAP** nos bits menos significativos de um PNG. É canal de
transporte, não camada de segurança: quem lê a imagem e conhece o formato
recupera a mensagem. A confidencialidade, quando necessária, vem da
assinatura Ed25519 do envelope e da criptografia do canal real — nunca da
ocultação.

Limites invariáveis (não são configurações):

* exige ``ChannelAuthorization(allow_steganography=True, ...)``;
* só aceita envelope NCAP (dicionário com ``message_type`` do protocolo),
  portanto não é um carregador de arquivos arbitrários;
* recusa qualquer formato que não seja PNG 8 bits RGB/RGBA;
* toda operação, inclusive as recusadas, é auditada.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Dict, Tuple

from ncap_p0.protocol import MESSAGE_TYPES

from .authorization import ChannelAuthorization, ChannelAuthorizationError
from .png_lsb import (UnsupportedImageError, lsb_embed, lsb_extract, read_png,
                      write_png)

MAGIC = b"NCST"
HEADER_BYTES = len(MAGIC) + 4 + 32  # assinatura + tamanho + sha256


def _check_payload(payload: dict) -> bytes:
    if not isinstance(payload, dict):
        raise ChannelAuthorizationError("o canal esteganográfico transporta envelope NCAP, não bytes arbitrários")
    if payload.get("message_type") not in MESSAGE_TYPES:
        raise ChannelAuthorizationError(
            "payload não é envelope NCAP válido (message_type desconhecido)")
    return json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")


def capacity_bytes(image_path: str | Path) -> int:
    """Quantos bytes úteis a imagem comporta, já descontado o cabeçalho."""
    width, height, channels, _pixels = read_png(image_path)
    return max(0, (width * height * channels) // 8 - HEADER_BYTES)


def embed(payload: dict, source_image: str | Path, output_image: str | Path,
          authorization: ChannelAuthorization) -> Dict[str, int]:
    authorization.require("steganography",
                          f"embutir envelope em {Path(output_image).name}")
    body = _check_payload(payload)
    width, height, channels, pixels = read_png(source_image)
    frame = MAGIC + len(body).to_bytes(4, "big") + hashlib.sha256(body).digest() + body
    try:
        lsb_embed(pixels, frame)
    except UnsupportedImageError as exc:
        authorization.audit(f"steganography: recusado ({exc})")
        raise
    write_png(output_image, width, height, channels, pixels)
    return {"payload_bytes": len(body), "capacity_bytes": capacity_bytes(output_image)}


def extract(image_path: str | Path, authorization: ChannelAuthorization) -> dict:
    authorization.require("steganography", f"extrair envelope de {Path(image_path).name}")
    _width, _height, _channels, pixels = read_png(image_path)
    header = lsb_extract(pixels, HEADER_BYTES)
    if header[:len(MAGIC)] != MAGIC:
        raise ChannelAuthorizationError("nenhum envelope NCAP nesta imagem")
    length = int.from_bytes(header[len(MAGIC):len(MAGIC) + 4], "big")
    digest = header[len(MAGIC) + 4:]
    body = lsb_extract(pixels, HEADER_BYTES + length)[HEADER_BYTES:]
    if hashlib.sha256(body).digest() != digest:
        authorization.audit("steganography: checksum divergente (imagem adulterada)")
        raise ChannelAuthorizationError("checksum do payload esteganográfico não confere")
    envelope = json.loads(body.decode("utf-8"))
    if envelope.get("message_type") not in MESSAGE_TYPES:
        raise ChannelAuthorizationError("payload extraído não é envelope NCAP")
    authorization.audit(f"steganography: envelope extraído ({length} bytes, "
                        f"message_type={envelope['message_type']})")
    return envelope


__all__ = ["MAGIC", "HEADER_BYTES", "capacity_bytes", "embed", "extract",
           "ChannelAuthorizationError", "UnsupportedImageError"]
