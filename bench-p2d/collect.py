# -*- coding: utf-8 -*-
"""P2-D 第 1 步：用官方 `runner.run_persona` / `natural.run_item` 口径收集 dev 的
`loom-valve` 检索结果（contexts.jsonl / turns.jsonl），并写出抽样清单。

主榜：每人物 `P2D_SAMPLE_PER_PERSONA`（默认 120）题，`pick_sample(seed=20261109)` 分层抽样
（twin 成对一起抽）。自然榜：dev 全部 95 条探针（tier A 76 + tier B 19）。

    python bench-p2d/collect.py --run p2d-sim-dev [--what all|main|natural]
"""

import argparse
import concurrent.futures as cf
import json
import os
import threading
import time
import types

from sim_common import (HARNESS, REGISTRY, RELEASE, RUN_DIR_ROOT, SAMPLE_PER_PERSONA, SAMPLE_SEED,
                        SYSNAME, append_jsonl, jl, load_histories, load_items, natural, pick_sample,
                        respond, runner, write_jsonl)
from sim_common import est_tokens

LOCK = threading.Lock()
t0 = time.time()


def log(*a):
    print(time.strftime("%H:%M:%S"), round(time.time() - t0, 1), "s", *a, flush=True)


def _install_tracker():
    factory = REGISTRY[SYSNAME]
    live = []

    def tracked(gw):
        s = factory(gw)
        live.append(s)
        return s

    REGISTRY[SYSNAME] = tracked
    return live


def collect_main(release, run, hist):
    outdir = os.path.join(RUN_DIR_ROOT, run, SYSNAME, "dev")
    os.makedirs(outdir, exist_ok=True)
    items = [i for i in load_items(release) if i.get("split") == "dev"]
    sample_ids = set()
    for pe in ("M01", "M02"):
        sample_ids |= pick_sample([i for i in items if i["persona"] == pe], SAMPLE_PER_PERSONA, SAMPLE_SEED)
    json.dump({"seed": SAMPLE_SEED, "per_persona": SAMPLE_PER_PERSONA, "n_ids": len(sample_ids),
               "ids": sorted(sample_ids)},
              open(os.path.join(outdir, "sim-sample.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    args = argparse.Namespace(system=SYSNAME, split="dev")
    live = _install_tracker()
    try:
        with cf.ThreadPoolExecutor(2) as ex:
            futs = [ex.submit(runner.run_persona, args, release, hist, pe, items, outdir, types.SimpleNamespace(system=""), sample_ids)
                    for pe in ("M01", "M02")]
            leaks = []
            for f in futs:
                leaks += f.result()
        log("main contexts done: sample_ids", len(sample_ids), "leaks", len(leaks))
    finally:
        for s in live:
            try:
                s.close()
            except Exception:  # noqa: BLE001
                pass
    rows = jl(os.path.join(outdir, "contexts.jsonl"))
    log("main contexts rows", len(rows))
    return outdir


def collect_natural(release, run, hist):
    natdir = os.path.join(release, "natural")
    outdir = os.path.join(RUN_DIR_ROOT, run, SYSNAME, "natural-dev")
    os.makedirs(outdir, exist_ok=True)
    probes = [p for p in jl(os.path.join(natdir, "natural-probes-dev.jsonl")) if p["split"] == "dev"]
    turns_path = os.path.join(outdir, "turns.jsonl")
    if os.path.exists(turns_path):
        os.remove(turns_path)
    dbg_path = os.path.join(outdir, "sim-reader-debug.jsonl")
    if os.path.exists(dbg_path):
        os.remove(dbg_path)
    live = _install_tracker()

    def per_persona(persona):
        system = REGISTRY[SYSNAME](None)
        todo = sorted([p for p in probes if p["persona"] == persona], key=lambda p: (p["cutoff_turn"], p["id"]))
        pos, turns = 0, hist[persona]
        done = 0
        for p in todo:
            while pos < p["cutoff_turn"]:
                system.ingest(dict(turns[pos]))
                pos += 1
            rows = []

            def answer_fn(row, async_ok):
                full_prompt = natural.answer_prompt(row["prompt"], row["time"], row["user"])
                ans, dbg = respond(full_prompt)
                row["answer"] = ans
                pt = est_tokens(full_prompt)
                row["prompt_tokens"] = pt
                row["completion_tokens"] = est_tokens(ans)
                row["mem_tokens"] = round(pt * len(row["prompt"]) / max(1, len(full_prompt)), 1)
                row["model"] = "sim-extractive-reader"
                rows.append(row)
                with LOCK:
                    append_jsonl(dbg_path, {"id": p["id"], "k": row["k"], "mode": dbg.get("mode"),
                                            "picked": dbg.get("picked"), "question_tokens": dbg.get("question_tokens")})

            natural.run_item(system, None, len(turns), p, outdir, answer_fn, SYSNAME)
            with LOCK:
                for r in rows:
                    append_jsonl(turns_path, r)
            done += 1
            if done % 10 == 0:
                log("natural", persona, done, "/", len(todo))
        return system

    systems = []
    try:
        with cf.ThreadPoolExecutor(2) as ex:
            futs = [ex.submit(per_persona, pe) for pe in ("M01", "M02")]
            for f in futs:
                systems.append(f.result())
    finally:
        for s in systems + live:
            try:
                s.close()
            except Exception:  # noqa: BLE001
                pass
    rows = jl(turns_path)
    log("natural turns rows", len(rows), "probes", len({r["id"] for r in rows}))
    return outdir


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--release", default=RELEASE)
    ap.add_argument("--run", default="p2d-sim-dev")
    ap.add_argument("--what", default="all", choices=["all", "main", "natural"])
    a = ap.parse_args()
    release = os.path.abspath(a.release)
    hist = load_histories(release)
    if a.what in ("all", "main"):
        collect_main(release, a.run, hist)
    if a.what in ("all", "natural"):
        collect_natural(release, a.run, hist)
    log("collect done")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
