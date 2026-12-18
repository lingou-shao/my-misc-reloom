# -*- coding: utf-8 -*-
"""P2-D 第 5 步：调用官方 summary 代码生成 summary.json，并输出与官方 dev 榜单
（results/leaderboard-dev.json，qwen-base 参照）同口径的对比读数。

    python bench-p2d/sim_summarize.py --run p2d-sim-dev

说明：
- 主榜只对抽样集合（sim-sample.json）计分；C 只含记忆文本（loom-valve 不做任何模型调用）。
- C_ref 取官方 dev 榜单里 qwen-base 在同一 split 的 C（官方 dev 是抽样口径）；
  本 run 的抽样与官方 R23 的抽样不保证是同一批题，S 仅作同量级参照，不作正式排名依据。
"""

import argparse
import json
import math
import os

from sim_common import (HARNESS, HERE, RELEASE, RUN_DIR_ROOT, SYSNAME, jl, load_items, natural,
                        runner, scoring, write_jsonl)

LEADERBOARD_DEV = os.path.join(os.path.dirname(HARNESS), "results", "leaderboard-dev.json")


def main_summary(run):
    outdir = os.path.join(RUN_DIR_ROOT, run, SYSNAME, "dev")
    items = [i for i in load_items(RELEASE) if i.get("split") == "dev"]
    sample = json.load(open(os.path.join(outdir, "sim-sample.json"), encoding="utf-8"))
    sample_ids = set(sample["ids"])
    args = argparse.Namespace(system=SYSNAME, split="dev", release=RELEASE, run=run)
    out = runner.summarize(args, items, outdir, RELEASE, run, sample_ids, items)
    return out, sample, outdir


def natural_summary(run):
    outdir = os.path.join(RUN_DIR_ROOT, run, SYSNAME, "natural-dev")
    natdir = os.path.join(RELEASE, "natural")
    args = argparse.Namespace(natural=natdir, release=RELEASE, system=SYSNAME, split="dev", run=run, sample=0)
    natural.cmd_summarize(args)
    # 另算官方 qwen-base 的自然榜抽样口径（sample=50，类别等比）
    probes50, key = natural.load_natural(natdir, "dev", 50)
    turns = jl(os.path.join(outdir, "turns.jsonl"))
    judg = jl(os.path.join(outdir, "judgments.jsonl"))
    ids50 = {p["id"] for p in probes50}
    j50 = [r for r in judg if r["id"] in ids50]
    agg50, _ = natural.aggregate(probes50, key, j50, [r for r in turns if r["id"] in ids50])
    return outdir, agg50


def _load_ref():
    try:
        d = json.load(open(LEADERBOARD_DEV, encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return None
    ref = {}
    for pe in ("M01", "M02"):
        qb = d["boards"][pe]["systems"].get("qwen-base")
        if qb:
            ref[pe] = {"A": qb["A"], "C": qb["C"], "n_units": qb["n_units"]}
    qn = d.get("natural", {}).get("qwen-base")
    if qn:
        ref["natural"] = {"A": qn["A"], "C": qn["C"], "n_probes": qn["n_probes_run"]}
    return ref


def _S(A, C, C_ref):
    return round(A - 3.0 * math.log2(max(C, 0.25 * C_ref) / C_ref), 2)


def _f(x):
    try:
        return round(float(x), 2)
    except (TypeError, ValueError):
        return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", default="p2d-sim-dev")
    a = ap.parse_args()
    main_out, sample, main_dir = main_summary(a.run)
    nat_dir, agg50 = natural_summary(a.run)
    nat_out = json.load(open(os.path.join(nat_dir, "summary.json"), encoding="utf-8"))
    ref = _load_ref()
    out = {"run": a.run, "system": SYSNAME, "mode": "simulated-e2e (extractive reader + subagent judge); NOT official",
           "sample": {"per_persona": sample["per_persona"], "seed": sample["seed"], "n_ids": sample["n_ids"]},
           "main": {}, "natural": {}, "reference_dev_leaderboard": ref, "composite": {}}
    for pe in ("M01", "M02"):
        b = main_out["boards"][pe]
        m = {"n_scored_main": b["n_scored_main"], "n_units": b["n_units"], "n_daily": b["n_daily"], "n_long": b["n_long"],
             "n_pairs": b["n_pairs"], "A": _f(b["A"]), "D": _f(b["D_daily"]), "L": _f(b["L_long"]),
             "A_traffic": _f(b["A_traffic"]), "A_interval95": b.get("A_interval95"), "pass_pct": _f(b["pass_pct"]),
             "mean_points": _f(b["mean_points"]), "by_type": b.get("by_type"), "cost_cny": b.get("cost_cny"),
             "leak_flags": b.get("leak_flags"), "time_twin_leak_flags": b.get("time_twin_leak_flags"),
             "judge_format_failures": b.get("judge_format_failures")}
        if ref and pe in ref and b.get("A") is not None:
            C = (b.get("cost_cny") or {}).get("total_C")
            m["C"] = C
            m["C_ref_dev_qwen"] = ref[pe]["C"]
            if C is not None:
                m["S"] = _S(b["A"], C, ref[pe]["C"])
        out["main"][pe] = m
    met = nat_out["metrics"]
    nd = {"n_items": met["n_items"], "A": _f(met["A_nat"]), "A_interval95": met.get("A_nat_interval95"),
          "R": _f(met["R_side"]), "P": _f(met["P_side"]), "by_class": met.get("by_class"),
          "recall": _f(met["recall_rate"]), "restraint": _f(met["restraint_rate"]),
          "fabrication": _f(met["fabrication_rate"]), "hedge": _f(met["hedge_pass_rate"]),
          "naturalness": _f(met["naturalness_mean"]), "x_diagnostics": met.get("x_diagnostics"),
          "cost_cny": nat_out.get("cost_cny"), "leak_flags": nat_out.get("leak_flags"),
          "n_contaminated": nat_out.get("n_contaminated"), "floor_ok": met["restraint_rate"] >= 70.0 and met["fabrication_rate"] <= 5.0,
          "sample50": {"A": _f(agg50["A_nat"]), "R": _f(agg50["R_side"]), "P": _f(agg50["P_side"]),
                       "restraint": _f(agg50["restraint_rate"]), "fabrication": _f(agg50["fabrication_rate"]),
                       "by_class": agg50.get("by_class")}}
    if ref and "natural" in ref:
        C = (nat_out.get("cost_cny") or {}).get("total_C")
        nd["C"] = C
        nd["C_ref_dev_qwen"] = ref["natural"]["C"]
        if C is not None:
            nd["S"] = _S(met["A_nat"], C, ref["natural"]["C"])
            nd["S_50"] = _S(agg50["A_nat"], C, ref["natural"]["C"])
    out["natural"] = nd
    # composite（同官方权重；参照 dev qwen C_ref）
    try:
        if all(k in out["main"][pe] for pe in ("M01", "M02") for k in ("S",)) and "S" in nd:
            out["composite"] = {
                "S": round(0.25 * out["main"]["M01"]["S"] + 0.25 * out["main"]["M02"]["S"] + 0.5 * nd["S"], 2),
                "A": round(0.25 * out["main"]["M01"]["A"] + 0.25 * out["main"]["M02"]["A"] + 0.5 * nd["A"], 2),
                "floor_ok": nd["floor_ok"],
            }
    except KeyError:
        pass
    json.dump(out, open(os.path.join(HERE, "out", "report.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(json.dumps(out, ensure_ascii=False, indent=1)[:4000])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
