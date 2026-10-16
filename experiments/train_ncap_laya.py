"""Fine-tuning do head do Laya/Jev (System-1) para o dominio NCAP.

Treina uma cabeca de decisao tipada (plan_safe / needs_human / actuation / scope)
sobre o checkpoint base do Laya, com o encoder CONGELADO (feature extractor) para
viabilizar treino em CPU. O artefato resultante carrega com ``laya.load(<out>)`` e
e usado pelo ``LocalJevClient`` do ncap_brain.

Variaveis de ambiente (opcionais):
  NCAP_LAYA_BASE_DIR   checkpoint base (default: snapshot em cache do HF)
  NCAP_LAYA_OUT_DIR    diretorio de saida   (default: models/ncap_laya)
  NCAP_LAYA_EPOCHS     epocas               (default: 3)
  NCAP_LAYA_MAX_LEN    tokens de estado     (default: 256)
  NCAP_LAYA_UNFREEZE   "1" treina tambem o encoder (lento em CPU)

Uso:
    python experiments/train_ncap_laya.py
"""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

DEFAULT_BASE = Path(
    "C:/Users/Euz\u00e9bio Soares/.cache/huggingface/hub/"
    "models--convaiinnovations--laya/snapshots/"
    "7b928d828b7b0e022f929d9bd2e44165aa270148"
)

DATA = ROOT / "experiments" / "ncap_laya_dataset.jsonl"
EVAL = ROOT / "experiments" / "ncap_laya_eval.jsonl"


class _TeeLogger:
    """stdout que ecoa no console e grava num arquivo linha a linha (com tempo).

    O ``Tee-Object`` do PowerShell faz buffer e esconde o progresso de um job
    longo; gravar direto do Python garante visibilidade.
    """

    def __init__(self, console, path: Path):
        self._console = console
        self._file = open(path, "w", encoding="utf-8", buffering=1)
        self._t0 = time.time()
        self._pending = ""

    def write(self, text: str) -> int:
        self._console.write(text)
        self._pending += text
        while "\n" in self._pending:
            line, self._pending = self._pending.split("\n", 1)
            self._file.write("[%7.1fs] %s\n" % (time.time() - self._t0, line))
        return len(text)

    def flush(self) -> None:
        self._console.flush()
        self._file.flush()

    def isatty(self) -> bool:
        return False


def main() -> int:
    os.environ.setdefault("USE_TF", "0")
    os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

    log_path = ROOT / "experiments" / "train_ncap_laya.log"
    if os.environ.get("NCAP_LAYA_LOG", "1") != "0" and not isinstance(sys.stdout, _TeeLogger):
        sys.stdout = _TeeLogger(sys.__stdout__, log_path)
    print("log    :", log_path, flush=True)

    import torch
    from laya.train import TrainConfig, dry_run, finetune

    try:
        torch.set_num_threads(os.cpu_count() or 4)
    except Exception:
        pass

    base_dir = Path(os.environ.get("NCAP_LAYA_BASE_DIR", str(DEFAULT_BASE)))
    out_dir = Path(os.environ.get("NCAP_LAYA_OUT_DIR", str(ROOT / "models" / "ncap_laya")))
    out_dir.mkdir(parents=True, exist_ok=True)

    if not (base_dir / "model.safetensors").exists():
        raise SystemExit("checkpoint base sem model.safetensors: %s" % base_dir)

    cfg = TrainConfig()
    cfg.epochs = int(os.environ.get("NCAP_LAYA_EPOCHS", "3"))
    cfg.micro_batch = 8
    cfg.grad_accum = 4
    cfg.max_len = int(os.environ.get("NCAP_LAYA_MAX_LEN", "128"))
    cfg.head_max_len = 192
    cfg.log_every = 10  # progress line a cada ~10 micro-lotes (~100 s nesta CPU)
    cfg.freeze_encoder = os.environ.get("NCAP_LAYA_UNFREEZE", "0") != "1"
    cfg.eval_data = str(EVAL) if EVAL.exists() else None
    cfg.seed = 20260922
    cfg.validate()

    print("base   :", base_dir, flush=True)
    print("out    :", out_dir, flush=True)
    print("config :", {"epochs": cfg.epochs, "freeze_encoder": cfg.freeze_encoder,
                       "max_len": cfg.max_len, "head_max_len": cfg.head_max_len,
                       "micro_batch": cfg.micro_batch, "grad_accum": cfg.grad_accum},
          flush=True)

    t0 = time.time()
    summary = dry_run(str(DATA), str(base_dir), config=cfg)
    print("dry-run:", summary, flush=True)

    print("fine-tuning (%s)..." % ("head-only" if cfg.freeze_encoder else "full"), flush=True)
    result = finetune(str(DATA), str(base_dir), str(out_dir), config=cfg, device="cpu")
    elapsed = time.time() - t0
    print("elapsed: %.1f s (%.1f min)" % (elapsed, elapsed / 60.0), flush=True)

    tr = result.get("train_report", {}) or {}
    if tr:
        print("eval_mode:", tr.get("eval_mode"), "items:", tr.get("eval_items"), flush=True)
        print("before  :", tr.get("before"), flush=True)
        print("after   :", tr.get("after"), flush=True)
        print("delta   :", tr.get("comparison"), flush=True)
    print("epoch_loss:", result.get("epoch_loss"), flush=True)
    print("saved to:", out_dir, flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
