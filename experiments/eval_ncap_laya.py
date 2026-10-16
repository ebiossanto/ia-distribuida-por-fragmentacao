"""Avalia a assertividade do Jev/Laya treinado no split held-out do dominio NCAP.

Le ``experiments/ncap_laya_eval.jsonl`` e, para cada linha, usa o mesmo
``LocalJevClient`` da producao para decidir as quatro perguntas tipadas e
comparar com o esperado. Reporta acuracia por pergunta, matriz de confusao
(binaria) e acuracia global.

Uso:
    python experiments/eval_ncap_laya.py [model_dir]

Sem ``model_dir`` usa ``models/ncap_laya``.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ncap_brain" / "src"))

from ncap_brain.decision import JevConfig, build_jev_client  # noqa: E402

EVAL = ROOT / "experiments" / "ncap_laya_eval.jsonl"
BOOL_Q = ("plan_safe", "needs_human")


def main() -> int:
    model_dir = sys.argv[1] if len(sys.argv) > 1 else str(ROOT / "models" / "ncap_laya")
    os.environ.setdefault("USE_TF", "0")
    os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

    client = build_jev_client(JevConfig(enabled=True, model_dir=model_dir,
                                        device="cpu", threshold=0.0))
    print("client:", type(client).__name__, "| enabled:", client.enabled,
          "| model_dir:", getattr(client, "model_dir", "-"))
    if not client.enabled:
        raise SystemExit("sem checkpoint treinado em %s" % model_dir)

    hit = {}
    total = {}
    abst = {}
    conf = {}  # per-question confusion for noul: {(exp, got): n}
    rows = 0
    with open("experiments/ncap_laya_eval.jsonl", encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            row = json.loads(line)
            rows += 1
            pack = client.decide(row["state"])
            for qid, expected in row.get("expected", {}).items():
                got = pack.get(qid)
                total[qid] = total.get(qid, 0) + 1
                if got is None:
                    abst[qid] = abst.get(qid, 0) + 1
                    ok = False
                elif qid in ("plan_safe", "needs_human"):
                    ok = bool(got) == bool(expected)
                else:
                    ok = str(got) == str(expected)
                hit[qid] = hit.get(qid, 0) + int(ok)
                if qid in ("plan_safe", "needs_human"):
                    key = (bool(expected), bool(got) if got is not None else None)
                    conf[key] = conf.get(key, 0) + 1

    print("\nlinhas avaliadas:", rows)
    g_hit = g_tot = 0
    for qid in sorted(total):
        h, t = hit.get(qid, 0), total[qid]
        g_hit += h
        g_tot += t
        print("  %-12s %3d/%3d  %.1f%%   abstencoes=%d"
              % (qid, h, t, 100.0 * h / t, abst.get(qid, 0)))
    if g_tot:
        print("  %-12s %3d/%3d  %.1f%%" % ("GERAL", g_hit, g_tot, 100.0 * g_hit / g_tot))

    print("\nmatriz (esperado, obtido) para perguntas noul:")
    for (exp, got), n in sorted(conf.items(), key=lambda kv: -kv[1]):
        print("  esperado=%-5s obtido=%-5s  %d" % (exp, got, n))
    return 0 if g_tot and g_hit == g_tot else 1


if __name__ == "__main__":
    raise SystemExit(main())
