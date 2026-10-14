"""Codec PNG mínimo (8 bits, RGB/RGBA, sem interlace) para experimentos de esteganografia.

Implementado apenas com a biblioteca padrão para manter o P0.9 livre de
dependências além de ``cryptography``. Suporta o suficiente para o laboratório:
leitura de qualquer filtro de linha (0-4) e escrita com filtro 0.
"""

from __future__ import annotations

from pathlib import Path
import struct
import zlib

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
_COLOR_CHANNELS = {2: 3, 6: 4}  # truecolor, truecolor+alpha


class UnsupportedImageError(ValueError):
    pass


def _chunk(tag: bytes, data: bytes) -> bytes:
    body = tag + data
    return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)


def _paeth(a: int, b: int, c: int) -> int:
    pa, pb, pc = abs(b - c), abs(a - c), abs(a + b - 2 * c)
    if pa <= pb and pa <= pc:
        return a
    return b if pb <= pc else c


def read_png(path: str | Path) -> tuple[int, int, int, bytearray]:
    """Retorna ``(largura, altura, canais, pixels)`` com pixels RGB(A) 8 bits."""
    raw = Path(path).read_bytes()
    if raw[:8] != PNG_MAGIC:
        raise UnsupportedImageError("arquivo não é PNG")
    position = 8
    header = None
    idat = bytearray()
    while position + 8 <= len(raw):
        length = struct.unpack(">I", raw[position:position + 4])[0]
        tag = raw[position + 4:position + 8]
        data = raw[position + 8:position + 8 + length]
        position += 12 + length
        if tag == b"IHDR":
            header = struct.unpack(">IIBBBBB", data)
        elif tag == b"IDAT":
            idat += data
        elif tag == b"IEND":
            break
    if header is None:
        raise UnsupportedImageError("PNG sem cabeçalho IHDR")
    width, height, bit_depth, color_type, _comp, _filt, interlace = header
    if bit_depth != 8 or color_type not in _COLOR_CHANNELS or interlace != 0:
        raise UnsupportedImageError("só há suporte a PNG 8 bits RGB/RGBA sem interlace")
    channels = _COLOR_CHANNELS[color_type]
    stream = zlib.decompress(bytes(idat))
    stride = width * channels
    pixels = bytearray()
    previous = bytearray(stride)
    cursor = 0
    for _ in range(height):
        filter_type = stream[cursor]
        cursor += 1
        line = bytearray(stream[cursor:cursor + stride])
        cursor += stride
        if filter_type == 1:
            for i in range(channels, stride):
                line[i] = (line[i] + line[i - channels]) & 0xFF
        elif filter_type == 2:
            for i in range(stride):
                line[i] = (line[i] + previous[i]) & 0xFF
        elif filter_type == 3:
            for i in range(stride):
                left = line[i - channels] if i >= channels else 0
                line[i] = (line[i] + ((left + previous[i]) >> 1)) & 0xFF
        elif filter_type == 4:
            for i in range(stride):
                left = line[i - channels] if i >= channels else 0
                up_left = previous[i - channels] if i >= channels else 0
                line[i] = (line[i] + _paeth(left, previous[i], up_left)) & 0xFF
        elif filter_type != 0:
            raise UnsupportedImageError(f"filtro PNG não suportado: {filter_type}")
        pixels += line
        previous = line
    return width, height, channels, pixels


def write_png(path: str | Path, width: int, height: int, channels: int,
              pixels: bytearray | bytes) -> None:
    if channels not in (3, 4):
        raise UnsupportedImageError("só há suporte a 3 ou 4 canais")
    stride = width * channels
    if len(pixels) != stride * height:
        raise UnsupportedImageError("tamanho de pixels não corresponde às dimensões")
    scanlines = bytearray()
    for row in range(height):
        scanlines.append(0)  # filtro 0 (None)
        scanlines += pixels[row * stride:(row + 1) * stride]
    color_type = 2 if channels == 3 else 6
    ihdr = struct.pack(">IIBBBBB", width, height, 8, color_type, 0, 0, 0)
    blob = (PNG_MAGIC
            + _chunk(b"IHDR", ihdr)
            + _chunk(b"IDAT", zlib.compress(bytes(scanlines), 9))
            + _chunk(b"IEND", b""))
    Path(path).write_bytes(blob)


def lsb_embed(pixels: bytearray, frame: bytes) -> None:
    """Escreve ``frame`` nos bits menos significativos, canal a canal, em ordem."""
    needed = len(frame) * 8
    if needed > len(pixels):
        raise UnsupportedImageError("imagem sem capacidade para a mensagem")
    bit_index = 0
    for byte in frame:
        for shift in range(7, -1, -1):
            pixels[bit_index] = (pixels[bit_index] & 0xFE) | ((byte >> shift) & 1)
            bit_index += 1


def lsb_extract(pixels: bytearray, byte_count: int) -> bytes:
    """Lê ``byte_count`` bytes dos bits menos significativos, em ordem."""
    needed = byte_count * 8
    if needed > len(pixels):
        raise UnsupportedImageError("imagem menor que a mensagem declarada")
    out = bytearray(byte_count)
    bit_index = 0
    for index in range(byte_count):
        value = 0
        for _ in range(8):
            value = (value << 1) | (pixels[bit_index] & 1)
            bit_index += 1
        out[index] = value
    return bytes(out)
