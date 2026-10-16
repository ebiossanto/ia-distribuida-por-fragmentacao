"""Micro-benchmark the Laya training forward on this CPU to size the real job.

Measures:
  - checkpoint load time
  - one training forward (batch 8, real NCAP items) with frozen encoder
  - the same with gradient (encoder unfrozen)
  - encoder-only forward (no head) to estimate feature-caching cost

Run:  python experiments/bench_ncap_laya.py [batch] [iters]
"""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

os.environ.setdefault("USE_TF", "0")
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

import torch  # noqa: E402
from laya.train import (  # noqa: E402
    TrainConfig, _forward, collate_items, encode_item, items_from_rows,
    load_checkpoint, read_jsonl,
)

ROOT = Path(__file__).resolve().parents[1]
BASE = Path(os.environ.get("NCAP_LAYA_BASE_DIR",
    "C:/Users/Euz\u00e9bio Soares/.cache/huggingface/hub/models--convaiinnovations--laya/"
    "snapshots/7b928d828b7b0e022f929d9bd2e44165aa270148"))
DATA = ROOT / "experiments" / "ncap_laya_dataset.jsonl"


def main() -> int:
    batch = int(sys.argv[1]) if len(sys.argv) > 1 else 8
    iters = int(sys.argv[2]) if len(sys.argv) > 2 else 3
    torch.set_num_threads(os.cpu_count() or 4)
    print("threads:", torch.get_num_threads(), "| batch:", batch, "| iters:", iters, flush=True)

    t0 = time.time()
    model, tok, cfg = load_checkpoint(str(BASE))
    print("load_checkpoint: %.1f s" % (time.time() - t0), flush=True)

    rows = read_jsonl(str(DATA))[:batch * iters]
    max_len, head_max_len = 256, 192
    items, skipped = items_from_rows(tok, rows, max_len, head_max_len)
    print("items:", len(items), "skipped:", skipped, flush=True)

    # real sequence length
    enc = [encode_item(tok, it, max_len, head_max_len) for it in items[:batch]]
    seq = max(len(e["ids"]) for e in enc)
    print("max encoded seq len (batch %d): %d" % (batch, seq), flush=True)
    b = collate_items([enc], tok.pad_token_id)

    for detach, tag in ((True, "frozen-encoder (train)"), (False, "with-grad encoder")):
        model.train()
        if detach:
            for p in model.encoder.parameters():
                p.requires_grad_(False)
            model.encoder.eval()
        _forward(model, b, torch.device("cpu"), False, detach)
        t = time.time()
        for _ in range(iters):
            _forward(model, b, torch.device("cpu"), False, detach)
        dt = (time.time() - t) / iters
        print("%-24s : %.2f s / forward (batch %d, seq %d)" % (tag, dt, batch, seq), flush=True)

    # encoder-only cost for feature caching
    model.eval()
    with torch.no_grad():
        t = time.time()
        for _ in range(iters):
            model.encoder(input_ids=b["input_ids"], attention_mask=b["attention_mask"])
        dt = (time.time() - t) / iters
    print("%-24s : %.2f s / forward" % ("encoder-only (no_grad)", dt), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
