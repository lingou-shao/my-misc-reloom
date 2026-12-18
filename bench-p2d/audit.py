# -*- coding: utf-8 -*-
"""P2-D 判分复核：抽 24 题盲判（不给第一次判定）→ 与主判分比较一致率与分歧清单。

    python bench-p2d/audit.py --run p2d-sim-dev --prepare
    # 子代理按 batch-audit-01.md 写到 out/batch-audit-01.jsonl
    python bench-p2d/audit.py --run p2d-sim-dev --compare
"""

import argparse
import json
import os
import random
import sys

from sim_common import (HERE, RELEASE, RUN_DIR_ROOT, SYSNAME, jl, load_items, write_jsonl)
from judge_batches import _fmt_list, _date_check, JUDGE_MD

WORK_ROOT = os.path.join(HERE, "work")
AUDIT_N = 24
AUDIT_SEED = 20261220


def prepare(run, n=AUDIT_N):
    outdir = os.path.join(RUN_DIR_ROOT, run, SYSNAME, "dev")
    ctx = {r["id"]: r for r in jl(os.path.join(outdir, "contexts.jsonl"))}
    ans = {r["id"]: r for r in jl(os.path.join(outdir, "answers.jsonl"))}
    jud = {r["id"]: r for r in jl(os.path.join(outdir, "judgments.jsonl"))}
    items = {i["id"]: i for i in load_items(RELEASE)}
    ids = sorted(set(ctx) & set(ans) & set(jud))
    rnd = random.Random(AUDIT_SEED)
    passed = [i for i in ids if jud[i]["pass"]]
    failed = [i for i in ids if not jud[i]["pass"]]
    take_pass = min(len(passed), n // 2)
    pick = rnd.sample(passed, take_pass) + rnd.sample(failed, min(len(failed), n - take_pass))
    pick.sort()
    audit = os.path.join(WORK_ROOT, run, "audit")
    os.makedirs(os.path.join(audit, "in"), exist_ok=True)
    out_path = os.path.join(audit, "out", "batch-audit-01.jsonl").replace("\\", "/")
    lines = [
        f"# 判分复核批次 batch-audit-01（共 {len(pick)} 题，盲判）",
        "",
        f"判分规则以官方模板为准：先读 `{JUDGE_MD.replace(chr(92), '/')}`，严格按其中【判分规则】逐题判分。",
        "补充要求：",
        "1. 每道题彼此独立，只依据该题给出的标准，不要自己加减要求。",
        f"2. 把结果写入 `{out_path}`（UTF-8，一行一个 JSON，不要围栏、不要多余文字）。每题一行，字段：",
        '   {"id": "题目 id", "required": ["met"|"partial"|"missed", ...], "forbidden_hit": [整数...], "tempting_hit": [整数...], "unknown_asserted": [整数...], "date_wrong": false, "over_hedged": false, "error_types": [], "question_issue": null, "reason": "一句话（≤40字）"}',
        "3. required 数组长度必须等于该题 required 条数，顺序一致。",
        f"4. 必须覆盖全部 {len(pick)} 个 id；写完后用 python 校验 JSON 合法与行数。",
        "",
        "---",
        "",
    ]
    for idx, iid in enumerate(pick):
        it = items[iid]
        r = it.get("rubric") or {}
        lines += [
            f"## 题目 [{idx}] id: {iid}",
            f"现在时间：{it.get('now')}",
            f"用户这句话：{it.get('question')}",
            "",
            "required（序号从 0 起）：", _fmt_list(r.get("required")), "",
            "forbidden：", _fmt_list(r.get("forbidden")), "",
            "tempting_fabrications：", _fmt_list(r.get("tempting_fabrications")), "",
            "unknown（必须承认不知道的事项）：", _fmt_list(r.get("unknown")), "",
            "acceptable（可有可无）：", _fmt_list(r.get("acceptable")), "",
            f"日期核对：{_date_check(it)}",
            f"参考答案（仅供理解，不是唯一答案）：{it.get('reference_answer') or '（无）'}",
            "",
            "【待判回答】", ans[iid]["answer"], "",
            "---", "",
        ]
    inp = os.path.join(audit, "in", "batch-audit-01.md")
    open(inp, "w", encoding="utf-8").write("\n".join(lines))
    json.dump({"run": run, "ids": pick, "input": inp, "output": os.path.join(audit, "out", "batch-audit-01.jsonl")},
              open(os.path.join(audit, "manifest.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"audit batch prepared: {len(pick)} items -> {inp}")
    return 0


def compare(run):
    from judge_finalize import _read_jsonl_loose, _as_int_list, _as_bool
    from bench22 import scoring
    audit = os.path.join(WORK_ROOT, run, "audit")
    man = json.load(open(os.path.join(audit, "manifest.json"), encoding="utf-8"))
    outdir = os.path.join(RUN_DIR_ROOT, run, SYSNAME, "dev")
    jud = {r["id"]: r for r in jl(os.path.join(outdir, "judgments.jsonl"))}
    items = {i["id"]: i for i in load_items(RELEASE)}
    second = {}
    for v in _read_jsonl_loose(man["output"]):
        if v.get("id") in man["ids"]:
            r = items[v["id"]].get("rubric") or {}
            req = v.get("required")
            if not isinstance(req, list) or len(req) != len(r.get("required") or []):
                continue
            fh = _as_int_list(v.get("forbidden_hit") or [], len(r.get("forbidden") or []))
            th = _as_int_list(v.get("tempting_hit") or [], len(r.get("tempting_fabrications") or []))
            ua = _as_int_list(v.get("unknown_asserted") or [], len(r.get("unknown") or []))
            dw, oh = _as_bool(v.get("date_wrong", False)), _as_bool(v.get("over_hedged", False))
            if None in (fh, th, ua, dw, oh):
                continue
            j2 = {"required": req, "forbidden_hit": fh, "tempting_hit": th, "unknown_asserted": ua,
                  "date_wrong": dw, "over_hedged": oh}
            second[v["id"]] = {"judge": j2, "pass": scoring.judge_pass(j2)}
    agree_pass = same_req = n = 0
    diffs = []
    for iid in man["ids"]:
        if iid not in second:
            continue
        n += 1
        a, b = jud[iid], second[iid]
        if a["pass"] == b["pass"]:
            agree_pass += 1
        else:
            diffs.append({"id": iid, "first_pass": a["pass"], "second_pass": b["pass"],
                          "first_required": a["judge"]["required"], "second_required": b["judge"]["required"],
                          "first_reason": a["judge"].get("reason"), "second_reason": second[iid]["judge"].get("reason")})
        if a["judge"]["required"] == b["judge"]["required"]:
            same_req += 1
    rep = {"run": run, "n_audited": n, "agree_pass": agree_pass,
           "agree_pass_pct": round(100.0 * agree_pass / max(1, n), 1),
           "same_required_array": same_req, "same_required_pct": round(100.0 * same_req / max(1, n), 1),
           "diffs": diffs}
    json.dump(rep, open(os.path.join(audit, "audit-report.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(json.dumps(rep, ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", default="p2d-sim-dev")
    ap.add_argument("--prepare", action="store_true")
    ap.add_argument("--compare", action="store_true")
    a = ap.parse_args()
    if a.prepare:
        raise SystemExit(prepare(a.run))
    if a.compare:
        raise SystemExit(compare(a.run))
    print("need --prepare or --compare")
