# -*- coding: utf-8 -*-
"""P2-D 第 2 步：主榜模拟答题（只读 contexts.jsonl 的 prompt，写官方 answers.jsonl 行）。

    python bench-p2d/answer.py --run p2d-sim-dev [--show 3]
"""

import argparse
import json
import os

from sim_common import (RELEASE, RUN_DIR_ROOT, SYSNAME, est_tokens, jl, load_items, respond, write_jsonl)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--release", default=RELEASE)
    ap.add_argument("--run", default="p2d-sim-dev")
    ap.add_argument("--show", type=int, default=0)
    a = ap.parse_args()
    outdir = os.path.join(RUN_DIR_ROOT, a.run, SYSNAME, "dev")
    ctx = jl(os.path.join(outdir, "contexts.jsonl"))
    items = {i["id"]: i for i in load_items(os.path.abspath(a.release))}
    rows, dbg_rows, shown = [], [], 0
    for c in sorted(ctx, key=lambda r: (r["persona"], r["cutoff_turn"], r["id"])):
        it = items[c["id"]]
        prompt = c["prompt"] + f"\n\n【现在】{it['now']}\n用户：{it['question']}"
        answer, dbg = respond(prompt)
        pt = est_tokens(prompt)
        row = {
            "id": it["id"],
            "answer": answer,
            "prompt_tokens": pt,
            "completion_tokens": est_tokens(answer),
            "mem_tokens": round(pt * len(c["prompt"]) / max(1, len(prompt)), 1),
            "model": "sim-extractive-reader",
            "prompt_sha256": c["prompt_sha256"],
            "leak_turns_after_cutoff": c["leak_turns_after_cutoff"],
        }
        rows.append(row)
        dbg_rows.append({"id": it["id"], "mode": dbg.get("mode"), "picked": dbg.get("picked"),
                         "candidates": dbg.get("candidates"), "question_tokens": dbg.get("question_tokens")})
        if shown < a.show:
            shown += 1
            print("==", it["id"], it.get("probe_type"), "tokens", (c.get("meta") or {}).get("tokens"))
            print("Q:", it["question"].replace("\n", " / "))
            print("A:", answer)
            print("picked:", json.dumps(dbg.get("picked"), ensure_ascii=False)[:300])
    write_jsonl(os.path.join(outdir, "answers.jsonl"), rows)
    write_jsonl(os.path.join(outdir, "sim-reader-debug.jsonl"), dbg_rows)
    print("wrote answers", len(rows), "avg_chars", round(sum(len(r["answer"]) for r in rows) / max(1, len(rows)), 1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
