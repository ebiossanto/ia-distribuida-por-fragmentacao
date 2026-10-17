"""Preenche o cache do encoder (frozen) e salva em disco.

Executa uma passagem de encoder (sem backward) por todos os itens de treino e
avaliacao do dataset NCAP e grava ``models/ncap_laya/encoder_cache.pt``.
Desta forma blocos de treino curtos carregam o cache pronto e nao pagam o
custo do encoder (94% do forward) novamente.

Uso:
    python experiments/precompute_encoder_cache.py
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("USE_TF", "0")
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ncap_brain" / "src"))
sys.path.insert(0, str(ROOT / "experiments"))

import torch  # noqa: E402

from laya.common import collate_items  # noqa: E402
from laya.train import encode_item, items_from_rows, load_checkpoint, read_data  # noqa: E402
from train_ncap_laya import EncoderCache  # noqa: E402

BASE_DIR = ROOT / "models" / "ncap_laya" / "checkpoint_latest"
OUT_DIR = ROOT / "models" / "ncap_laya"
DATA = ROOT / "experiments" / "ncap_laya_dataset.jsonl"
EVAL = ROOT / "experiments" / "ncap_laya_eval.jsonl"


def main() -> int:
    if not (BASE_DIR / "model.safetensors").exists():
        raise SystemExit("checkpoint base sem model.safetensors: %s" % BASE_DIR)

    model, tok, cfg = load_checkpoint(str(BASE_DIR))
    model.eval()
    torch.set_num_threads(os.cpu_count() or 4)

    cache_path = OUT_DIR / "encoder_cache.pt"
    enc = EncoderCache(cache_path, check=False)
    enc.install(model)
    print("cache com %d entradas antes da preenchida" % len(enc.cache), flush=True)

    rows = read_data(str(DATA))
    items_train, _ = items_from_rows(tok, rows, 128, 192, label_smoothing=0.0)

    eval_items = []
    if EVAL.exists():
        rows_ev = read_data(str(EVAL))
        eval_items, _ = items_from_rows(tok, rows_ev, 128, 192, label_smoothing=0.0)

    all_items = items_train + eval_items
    print("itens a passar pelo encoder: %d" % len(all_items), flush=True)

    pad_id = tok.pad_token_id
    dev = torch.device("cpu")
    batch_size = 8
    n = len(all_items)
    for start in range(0, n, batch_size):
        chunk = [encode_item(tok, it, 128, 192) for it in all_items[start:start + batch_size]]
        batch = collate_items([chunk], pad_id)
        with torch.no_grad():
            _ = model.encoder(
                input_ids=batch["input_ids"],
                attention_mask=batch["attention_mask"],
            )
        if (start // batch_size) % 25 == 0:
            print("  %d/%d itens (cache: %d entradas)"
                  % (min(start + batch_size, n), n, len(enc.cache)), flush=True)

    enc.save()
    print("concluido: %d entradas no cache" % len(enc.cache), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
