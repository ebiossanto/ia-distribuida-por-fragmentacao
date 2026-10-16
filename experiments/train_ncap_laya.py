"""Fine-tuning do head do Laya/Jev (System-1) no dominio NCAP.

Treina o head do Laya com o encoder CONGELADO (head-only), o que cabe em CPU.
O resultado em ``models/ncap_laya`` carrega com ``laya.load`` e e consumido pelo
``LocalJevClient``.

Otimizacao central: com o encoder congelado a saida dele e constante por item,
entao memoizamos essa saida. Medido nesta CPU, o encoder responde por ~94% do
custo de um passo; com o cache, cada epoca extra fica ~16x mais barata, o que
viabiliza muitas epocas e um dataset maior.

Variaveis de ambiente (todas opcionais):

    NCAP_LAYA_EPOCHS         numero de epocas (default 10)
    NCAP_LAYA_LOSS           "soft-ce" (default) ou "rlcd"
    NCAP_LAYA_GRAD_ACCUM     acumulacao de gradiente (default 2)
    NCAP_LAYA_MICRO_BATCH    itens por micro-lote (default 8)
    NCAP_LAYA_MAX_LEN        tokens do estado (default 128)
    NCAP_LAYA_HEAD_LR        learning rate do head (default 2e-4)
    NCAP_LAYA_CACHE_ENCODER  "0" desliga o cache do encoder (default ligado)
    NCAP_LAYA_UNFREEZE       "1" treina tambem o encoder (lento; desliga o cache)
    NCAP_LAYA_BASE_DIR       checkpoint base (default: snapshot do HuggingFace)
    NCAP_LAYA_OUT_DIR        saida (default models/ncap_laya)
    NCAP_LAYA_LOG            "0" nao grava o log em experiments/train_ncap_laya.log

Uso:
    python experiments/train_ncap_laya.py
"""
from __future__ import annotations

import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_BASE = Path.home() / ".cache" / "huggingface" / "hub" / (
    "models--convaiinnovations--laya/snapshots/7b928d828b7b0e022f929d9bd2e44165aa270148")

DATA = ROOT / "experiments" / "ncap_laya_dataset.jsonl"
EVAL = ROOT / "experiments" / "ncap_laya_eval.jsonl"
LOG = ROOT / "experiments" / "train_ncap_laya.log"


class _TeeLogger:
    """Escreve no console E no arquivo, linha a linha, com tempo decorrido.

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


def install_encoder_cache(model, check: bool = True) -> dict:
    """Memoiza a saida do encoder congelado, tornando as epocas extras baratas.

    A chave e a sequencia de tokens SEM padding. Como o padding e mascarado na
    atencao, os estados das posicoes reais independentem do comprimento do lote
    (confirmado no self-check); guardamos a saida no comprimento real da linha e
    remontamos o lote pedido. Nao cria nem renomeia parametros, entao o
    checkpoint salvo e identico ao de um treino sem cache.
    """
    import torch
    from types import SimpleNamespace

    real_forward = model.encoder.forward
    d = model.encoder.config.hidden_size
    cache: dict = {}
    stats = {"hits": 0, "misses": 0, "stored": 0}

    def forward(input_ids=None, attention_mask=None, **kwargs):
        if input_ids is None or attention_mask is None:
            return real_forward(input_ids=input_ids, attention_mask=attention_mask, **kwargs)
        lengths = attention_mask.sum(-1).tolist()
        keys = [tuple(int(x) for x in input_ids[i, : int(lengths[i])].tolist())
                for i in range(input_ids.shape[0])]
        if all(k in cache for k in keys):
            stats["hits"] += input_ids.shape[0]
            out = torch.zeros((input_ids.shape[0], input_ids.shape[1], d), dtype=torch.float32)
            for i, k in enumerate(keys):
                h = cache[k]
                out[i, : h.shape[0]] = h
            return SimpleNamespace(last_hidden_state=out)
        stats["misses"] += input_ids.shape[0]
        result = real_forward(input_ids=input_ids, attention_mask=attention_mask, **kwargs)
        hidden = result.last_hidden_state
        for i, k in enumerate(keys):
            if k not in cache:
                cache[k] = hidden[i, : int(lengths[i])].detach().to(torch.float32)
                stats["stored"] += 1
        return result

    model.encoder.forward = forward

    if check:
        with torch.no_grad():
            toks = torch.tensor([[5, 6, 7, 8, 9, 10]])
            mask = torch.ones_like(toks)
            h_short = real_forward(input_ids=toks, attention_mask=mask).last_hidden_state
            toks_long = torch.cat([toks, torch.zeros((1, 10), dtype=toks.dtype)], dim=1)
            mask_long = torch.cat([mask, torch.zeros((1, 10), dtype=mask.dtype)], dim=1)
            h_long = real_forward(input_ids=toks_long, attention_mask=mask_long).last_hidden_state
            diff = float((h_short[0, :6] - h_long[0, :6]).abs().max())
        stats["padding_diff"] = diff
        print("encoder-cache: padding_diff=%.3e" % diff, flush=True)
        if diff > 1e-2:
            raise RuntimeError(
                "padding altera os estados reais (diff=%.4g): cache do encoder inseguro" % diff)

    return stats


def keep_system_awake() -> None:
    """Impede a suspensao automatica do Windows enquanto o treino roda.

    Duas execucoes foram mortas no meio do treino porque a maquina hibernou
    (o log simplesmente para e nenhum processo Python resta). O flag
    ``ES_CONTINUOUS | ES_SYSTEM_REQUIRED`` mantem o sistema acordado enquanto
    esta thread viver. Nao impede fechar a tampa; so o timeout de ociosidade.
    """
    if os.name != "nt":
        return
    try:
        import ctypes

        ES_CONTINUOUS = 0x80000000
        ES_SYSTEM_REQUIRED = 0x00000001
        ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED)
        print("keep-awake: suspensao por ociosidade desativada durante o treino", flush=True)
    except Exception as exc:  # pragma: no cover - depende do Windows
        print("keep-awake: indisponivel (%s)" % exc, flush=True)


def main() -> int:
    os.environ.setdefault("USE_TF", "0")
    os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

    if os.environ.get("NCAP_LAYA_LOG", "1") != "0" and not isinstance(sys.stdout, _TeeLogger):
        sys.stdout = _TeeLogger(sys.__stdout__, LOG)
    print("log    :", LOG, flush=True)
    keep_system_awake()

    import torch
    import laya.train as laya_train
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
    cfg.epochs = int(os.environ.get("NCAP_LAYA_EPOCHS", "10"))
    cfg.micro_batch = int(os.environ.get("NCAP_LAYA_MICRO_BATCH", "8"))
    cfg.grad_accum = int(os.environ.get("NCAP_LAYA_GRAD_ACCUM", "2"))
    cfg.loss = os.environ.get("NCAP_LAYA_LOSS", "soft-ce")
    cfg.head_lr = float(os.environ.get("NCAP_LAYA_HEAD_LR", "2e-4"))
    cfg.max_len = int(os.environ.get("NCAP_LAYA_MAX_LEN", "128"))
    cfg.head_max_len = 192
    cfg.log_every = 10
    cfg.freeze_encoder = os.environ.get("NCAP_LAYA_UNFREEZE", "0") != "1"
    cfg.eval_data = str(EVAL) if EVAL.exists() else None
    cfg.seed = 20260922
    cfg.validate()

    print("base   :", base_dir, flush=True)
    print("out    :", out_dir, flush=True)
    print("config :", {"epochs": cfg.epochs, "loss": cfg.loss, "freeze_encoder": cfg.freeze_encoder,
                       "max_len": cfg.max_len, "head_max_len": cfg.head_max_len,
                       "micro_batch": cfg.micro_batch, "grad_accum": cfg.grad_accum,
                       "head_lr": cfg.head_lr}, flush=True)

    cache_stats = None
    cache_on = os.environ.get("NCAP_LAYA_CACHE_ENCODER", "1") != "0" and cfg.freeze_encoder
    if not cache_on:
        print("encoder cache: DESLIGADO (freeze_encoder=%s, NCAP_LAYA_CACHE_ENCODER=%s)"
              % (cfg.freeze_encoder, os.environ.get("NCAP_LAYA_CACHE_ENCODER", "1")), flush=True)

    if cache_on:
        original_load = laya_train.load_checkpoint

        def load_with_cache(*args, **kwargs):
            nonlocal cache_stats
            model, tok, base_cfg = original_load(*args, **kwargs)
            cache_stats = install_encoder_cache(model)
            print("encoder-cache: instalado", flush=True)
            return model, tok, base_cfg

        laya_train.load_checkpoint = load_with_cache

    t0 = time.time()
    summary = dry_run(str(DATA), str(base_dir), config=cfg)
    print("dry-run:", summary, flush=True)

    print("fine-tuning (%s, loss=%s)..." % (
        "head-only" if cfg.freeze_encoder else "full", cfg.loss), flush=True)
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
    if cache_stats:
        print("encoder-cache stats:", cache_stats, flush=True)
    print("saved to:", out_dir, flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
