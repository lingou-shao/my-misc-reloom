# -*- coding: utf-8 -*-
"""P2-D 判分裁定：把复核分歧的题目按裁定结果改写 judgments.jsonl 并重算 pass/points。

    用法：python bench-p2d/adjudicate.py --run p2d-sim-dev --follow-second M01-G083/d000,M01-G150/e

裁定口径（主代理人工复核，记录在 P2_D 报告）：两题第一次判分都偏宽（把 partial 判成 met），
按官方 judge.md“required 每条都要体现”的标准，采用盲复核（更严格）的判定。
"""

import argparse
import json
import os

from sim_common import RUN_DIR_ROOT, SYSNAME, jl, scoring, write_jsonl


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", default="p2d-sim-dev")
    ap.add_argument("--follow-second", required=True, help="逗号分隔的 id：采用盲复核结论")
    a = ap.parse_args()
    outdir = os.path.join(RUN_DIR_ROOT, a.run, SYSNAME, "dev")
    jp = os.path.join(outdir, "judgments.jsonl")
    rows = jl(jp)
    second = {}
    audit = os.path.join(os.path.dirname(os.path.abspath(__file__)), "work", a.run, "audit", "out", "batch-audit-01.jsonl")
    for line in open(audit, encoding="utf-8"):
        v = json.loads(line)
        second[v["id"]] = v
    ids = [x.strip() for x in a.follow_second.split(",") if x.strip()]
    changed = []
    for r in rows:
        if r["id"] in ids and r["id"] in second:
            v = second[r["id"]]
            j = r["judge"]
            j["required"] = v["required"]
            j["forbidden_hit"] = v.get("forbidden_hit") or []
            j["tempting_hit"] = v.get("tempting_hit") or []
            j["unknown_asserted"] = v.get("unknown_asserted") or []
            j["date_wrong"] = bool(v.get("date_wrong", False))
            j["over_hedged"] = bool(v.get("over_hedged", False))
            j["reason"] = (v.get("reason") or "") + "【复核裁定采用】"
            j["adjudicated"] = "follow-blind-second"
            r["pass"] = scoring.judge_pass(j)
            r["points"] = scoring.points(j)
            changed.append(r["id"])
    write_jsonl(jp, rows)
    n_pass = sum(1 for r in rows if r["pass"])
    print(json.dumps({"run": a.run, "changed": changed, "pass": n_pass, "n": len(rows),
                      "pass_pct": round(100.0 * n_pass / len(rows), 1)}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
