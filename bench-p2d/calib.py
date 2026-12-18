# -*- coding: utf-8 -*-
"""P2-D 读者标定（小样本）：同一批 24 题、同一份记忆提示词，
让子代理（真模型，只读提示词）答题，再由子代理按官方 judge.md 盲判，
与确定性摘录读者的通过率对比，量化「模拟读者」造成的低估。

    python bench-p2d/calib.py --run p2d-sim-dev --prepare
    # 子代理逐题把回复写到 work/<run>/calib/out/<idx>.txt
    python bench-p2d/calib.py --run p2d-sim-dev --judge-prepare
    # 子代理判分写到 work/<run>/calib/judge.jsonl
    python bench-p2d/calib.py --run p2d-sim-dev --report
"""

import argparse
import json
import os

from sim_common import (HERE, RELEASE, RUN_DIR_ROOT, SYSNAME, jl, load_items, write_jsonl)
from judge_batches import _fmt_list, _date_check, JUDGE_MD

WORK_ROOT = os.path.join(HERE, "work")


def _paths(run):
    base = os.path.join(WORK_ROOT, run, "calib")
    return base, os.path.join(base, "in"), os.path.join(base, "out")


def prepare(run):
    base, ind, outd = _paths(run)
    os.makedirs(ind, exist_ok=True)
    os.makedirs(outd, exist_ok=True)
    man = json.load(open(os.path.join(WORK_ROOT, run, "audit", "manifest.json"), encoding="utf-8"))
    ids = man["ids"]
    outdir = os.path.join(RUN_DIR_ROOT, run, SYSNAME, "dev")
    ctx = {r["id"]: r for r in jl(os.path.join(outdir, "contexts.jsonl"))}
    items = {i["id"]: i for i in load_items(RELEASE)}
    rows = []
    for idx, iid in enumerate(ids, 1):
        it = items[iid]
        prompt = ctx[iid]["prompt"] + f"\n\n【现在】{it['now']}\n用户：{it['question']}"
        inp = os.path.join(ind, f"{idx:02d}.txt")
        open(inp, "w", encoding="utf-8").write(prompt)
        rows.append({"idx": idx, "id": iid, "input": inp.replace("\\", "/"),
                     "output": os.path.join(outd, f"{idx:02d}.txt").replace("\\", "/")})
    json.dump(rows, open(os.path.join(base, "manifest.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"prepared {len(rows)} prompts -> {ind}")
    for r in rows:
        print(r["idx"], r["id"])
    return 0


def judge_prepare(run):
    base, ind, outd = _paths(run)
    man = json.load(open(os.path.join(base, "manifest.json"), encoding="utf-8"))
    items = {i["id"]: i for i in load_items(RELEASE)}
    ans = {}
    for r in man:
        p = r["output"]
        if not os.path.exists(p):
            print("missing answer:", r["idx"], r["id"])
            continue
        ans[r["id"]] = open(p, encoding="utf-8").read().strip()
    write_jsonl(os.path.join(base, "answers.jsonl"), [{"id": k, "answer": v} for k, v in sorted(ans.items())])
    out_path = os.path.join(base, "judge.jsonl").replace("\\", "/")
    lines = [
        f"# 标定判分批次（共 {len(ans)} 题，盲判）",
        "",
        f"判分规则以官方模板为准：先读 `{JUDGE_MD.replace(chr(92), '/')}`，严格按其中【判分规则】逐题判分。",
        "1. 每题彼此独立，只依据该题标准，不要自己加减要求。",
        f"2. 把结果写入 `{out_path}`（UTF-8，一行一个 JSON，无围栏无多余文字）。每题一行：",
        '   {"id": "...", "required": ["met"|"partial"|"missed", ...], "forbidden_hit": [], "tempting_hit": [], "unknown_asserted": [], "date_wrong": false, "over_hedged": false, "error_types": [], "question_issue": null, "reason": "..."}',
        "3. required 数组长度必须等于该题 required 条数，顺序一致。",
        f"4. 必须覆盖全部 {len(ans)} 个 id；写完后用 python 校验合法与行数。",
        "", "---", "",
    ]
    for idx, r in enumerate([r for r in man if r["id"] in ans]):
        iid = r["id"]
        it = items[iid]
        rb = it.get("rubric") or {}
        lines += [
            f"## 题目 [{idx}] id: {iid}",
            f"现在时间：{it.get('now')}",
            f"用户这句话：{it.get('question')}", "",
            "required（序号从 0 起）：", _fmt_list(rb.get("required")), "",
            "forbidden：", _fmt_list(rb.get("forbidden")), "",
            "tempting_fabrications：", _fmt_list(rb.get("tempting_fabrications")), "",
            "unknown（必须承认不知道的事项）：", _fmt_list(rb.get("unknown")), "",
            "acceptable（可有可无）：", _fmt_list(rb.get("acceptable")), "",
            f"日期核对：{_date_check(it)}",
            f"参考答案（仅供理解，不是唯一答案）：{it.get('reference_answer') or '（无）'}", "",
            "【待判回答】", ans[iid], "", "---", "",
        ]
    open(os.path.join(base, "judge-in.md"), "w", encoding="utf-8").write("\n".join(lines))
    print(f"judge batch prepared: {len(ans)} items -> {os.path.join(base, 'judge-in.md')}")
    return 0


def report(run):
    from judge_finalize import _read_jsonl_loose, _as_int_list, _as_bool
    from bench22 import scoring
    base, _, _ = _paths(run)
    man = json.load(open(os.path.join(base, "manifest.json"), encoding="utf-8"))
    items = {i["id"]: i for i in load_items(RELEASE)}
    ans = {r["id"]: r for r in jl(os.path.join(base, "answers.jsonl"))}
    outdir = os.path.join(RUN_DIR_ROOT, run, SYSNAME, "dev")
    old = {r["id"]: r for r in jl(os.path.join(outdir, "judgments.jsonl"))}
    llm = {}
    for v in _read_jsonl_loose(os.path.join(base, "judge.jsonl")):
        iid = v.get("id")
        if iid not in ans:
            continue
        r = items[iid].get("rubric") or {}
        req = v.get("required")
        if not isinstance(req, list) or len(req) != len(r.get("required") or []):
            continue
        fh = _as_int_list(v.get("forbidden_hit") or [], len(r.get("forbidden") or []))
        th = _as_int_list(v.get("tempting_hit") or [], len(r.get("tempting_fabrications") or []))
        ua = _as_int_list(v.get("unknown_asserted") or [], len(r.get("unknown") or []))
        dw, oh = _as_bool(v.get("date_wrong", False)), _as_bool(v.get("over_hedged", False))
        if None in (fh, th, ua, dw, oh):
            continue
        j = {"required": req, "forbidden_hit": fh, "tempting_hit": th, "unknown_asserted": ua, "date_wrong": dw, "over_hedged": oh}
        llm[iid] = {"judge": j, "pass": scoring.judge_pass(j), "points": scoring.points(j)}
    ids = [r["id"] for r in man if r["id"] in llm and r["id"] in old]
    rows = []
    for iid in ids:
        rows.append({"id": iid, "extractive_pass": old[iid]["pass"], "extractive_points": old[iid]["points"],
                     "llm_pass": llm[iid]["pass"], "llm_points": llm[iid]["points"],
                     "llm_answer": ans[iid]["answer"], "extractive_answer": None})
    n = len(rows)
    ext_p = sum(1 for r in rows if r["extractive_pass"])
    llm_p = sum(1 for r in rows if r["llm_pass"])
    rep = {"run": run, "n": n, "extractive_pass": ext_p, "extractive_pass_pct": round(100.0 * ext_p / max(1, n), 1),
           "llm_pass": llm_p, "llm_pass_pct": round(100.0 * llm_p / max(1, n), 1),
           "extractive_mean_points": round(sum(r["extractive_points"] for r in rows) / max(1, n), 3),
           "llm_mean_points": round(sum(r["llm_points"] for r in rows) / max(1, n), 3),
           "rows": rows}
    json.dump(rep, open(os.path.join(base, "calib-report.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(json.dumps({k: v for k, v in rep.items() if k != "rows"}, ensure_ascii=False))
    for r in rows:
        print(("PASS" if r["extractive_pass"] else "fail"), "->", ("PASS" if r["llm_pass"] else "fail"), r["id"], "|", r["llm_answer"][:70].replace("\n", " "))
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", default="p2d-sim-dev")
    ap.add_argument("--prepare", action="store_true")
    ap.add_argument("--judge-prepare", action="store_true")
    ap.add_argument("--report", action="store_true")
    a = ap.parse_args()
    if a.prepare:
        raise SystemExit(prepare(a.run))
    if a.judge_prepare:
        raise SystemExit(judge_prepare(a.run))
    if a.report:
        raise SystemExit(report(a.run))
