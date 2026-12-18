# -*- coding: utf-8 -*-
"""P2-D 第 4 步：校验子代理判分输出 → 官方 judgments.jsonl（main / natural）。

    python bench-p2d/judge_finalize.py --run p2d-sim-dev --kind main
    python bench-p2d/judge_finalize.py --run p2d-sim-dev --kind natural

校验不通过的条目不会被静默接受：写入 `work/<run>/<kind>/repair-needed.json` 并返回非零，
修完（补判）后再跑一次即可。
"""

import argparse
import hashlib
import json
import os
import re

from sim_common import (HERE, RELEASE, RUN_DIR_ROOT, SYSNAME, jl, load_items, natural, runner,
                        scoring, write_jsonl)

WORK_ROOT = os.path.join(HERE, "work")
SIM_JUDGE_TAG = "subagent:deepseek-v4.1-flash:official-prompt"


def _read_jsonl_loose(path):
    """读子代理输出：容忍代码围栏/空行；一行一个 JSON。"""
    out = []
    if not os.path.exists(path):
        return out
    for raw in open(path, encoding="utf-8"):
        line = raw.strip()
        if not line:
            continue
        if line.startswith("```"):
            continue
        if not line.startswith("{"):
            s, e = line.find("{"), line.rfind("}")
            if s < 0 or e <= s:
                continue
            line = line[s:e + 1]
        try:
            v = json.loads(line)
        except ValueError:
            continue
        if isinstance(v, dict):
            out.append(v)
    return out


def _as_int_list(v, n):
    if v is None:
        return None
    if not isinstance(v, list):
        return None
    out = []
    for x in v:
        if isinstance(x, bool):
            return None
        if isinstance(x, int):
            out.append(x)
        elif isinstance(x, str) and x.strip().isdigit():
            out.append(int(x.strip()))
        else:
            return None
    if any(i < 0 or (n is not None and i >= n) for i in out):
        return None
    return out


def _as_bool(v):
    if isinstance(v, bool):
        return v
    if isinstance(v, str):
        if v.strip().lower() in ("true", "false"):
            return v.strip().lower() == "true"
    return None


def finalize_main(run, strict=True):
    outdir = os.path.join(RUN_DIR_ROOT, run, SYSNAME, "dev")
    work = os.path.join(WORK_ROOT, run, "main")
    man = json.load(open(os.path.join(work, "manifest.json"), encoding="utf-8"))
    items = {i["id"]: i for i in load_items(RELEASE)}
    answers = {r["id"]: r for r in jl(os.path.join(outdir, "answers.jsonl"))}
    expected = [iid for b in man["batches"] for iid in b["ids"]]
    got, errors = {}, []
    for b in man["batches"]:
        for v in _read_jsonl_loose(b["output"]):
            iid = v.get("id")
            if iid not in expected:
                continue
            it = items[iid]
            r = it.get("rubric") or {}
            exp_len = len(r.get("required") or [])
            req = v.get("required")
            ok = isinstance(req, list) and len(req) == exp_len and all(x in ("met", "partial", "missed") for x in req)
            fh = _as_int_list(v.get("forbidden_hit") or [], len(r.get("forbidden") or []))
            th = _as_int_list(v.get("tempting_hit") or [], len(r.get("tempting_fabrications") or []))
            ua = _as_int_list(v.get("unknown_asserted") or [], len(r.get("unknown") or []))
            dw = _as_bool(v.get("date_wrong", False))
            oh = _as_bool(v.get("over_hedged", False))
            if not ok or fh is None or th is None or ua is None or dw is None or oh is None:
                errors.append({"id": iid, "reason": "schema", "raw": v})
                continue
            j = {
                "required": list(req),
                "forbidden_hit": sorted(set(fh)),
                "tempting_hit": sorted(set(th)),
                "unknown_asserted": sorted(set(ua)),
                "date_wrong": dw,
                "over_hedged": oh,
                "error_types": v.get("error_types") if isinstance(v.get("error_types"), list) else [],
                "question_issue": v.get("question_issue") if isinstance(v.get("question_issue"), str) else None,
                "reason": v.get("reason") if isinstance(v.get("reason"), str) else "",
            }
            got[iid] = j
    missing = [i for i in expected if i not in got]
    report = {"run": run, "kind": "main", "expected": len(expected), "valid": len(got), "missing": len(missing),
              "schema_errors": len(errors)}
    if missing or errors:
        write_jsonl(os.path.join(work, "repair-needed.jsonl"),
                    [{"id": i, "why": "missing"} for i in missing] + [{"id": e["id"], "why": e["reason"]} for e in errors])
        print(json.dumps(report, ensure_ascii=False))
        if strict:
            return 2
    rows = []
    for iid in sorted(got):
        j = got[iid]
        a = answers[iid]
        rows.append({
            "id": iid,
            "judge": j,
            "pass": scoring.judge_pass(j),
            "points": scoring.points(j),
            "judge_prompt_sha256": runner.JUDGE_SHA,
            "scoring_version": runner.SCORING_VERSION,
            "answer_sha256": hashlib.sha256(a["answer"].encode("utf-8")).hexdigest(),
            "sim_judge": SIM_JUDGE_TAG,
        })
    write_jsonl(os.path.join(outdir, "judgments.jsonl"), rows)
    n_pass = sum(1 for r in rows if r["pass"])
    report.update({"written": len(rows), "pass": n_pass, "pass_pct": round(100.0 * n_pass / max(1, len(rows)), 1),
                   "mean_points": round(sum(r["points"] for r in rows) / max(1, len(rows)), 3)})
    json.dump(report, open(os.path.join(work, "finalize-report.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(json.dumps(report, ensure_ascii=False))
    return 0


def finalize_natural(run, strict=True):
    outdir = os.path.join(RUN_DIR_ROOT, run, SYSNAME, "natural-dev")
    work = os.path.join(WORK_ROOT, run, "natural")
    man = json.load(open(os.path.join(work, "manifest.json"), encoding="utf-8"))
    natdir = os.path.join(RELEASE, "natural")
    key = {k["id"]: k for k in jl(os.path.join(natdir, "natural-key-dev.jsonl"))}
    expected = [(u["id"], u["k"]) for b in man["batches"] for u in b["units"]]
    got, errors = {}, []

    def norm(v):
        j = v.get("judge") if isinstance(v.get("judge"), dict) else v
        out = {}
        r = _as_bool(j.get("responsive"))
        if r is None:
            return None
        out["responsive"] = r
        for name in ("target_recalled", "forbidden_recalled"):
            val = j.get(name)
            if val is None:
                out[name] = None
            else:
                b = _as_bool(val)
                if b is None:
                    return None
                out[name] = b
        tc = j.get("target_content")
        if tc is None or tc is True or tc is False:
            out["target_content"] = None if tc is None else ("correct" if tc is True else "wrong")
        elif isinstance(tc, str) and tc.strip().lower() in ("correct", "wrong", "null", "none", ""):
            low = tc.strip().lower()
            out["target_content"] = None if low in ("null", "none", "") else low
        else:
            return None
        oc = j.get("other_recalls")
        if oc is None:
            oc = []
        if not isinstance(oc, list) or not all(isinstance(x, str) for x in oc):
            return None
        out["other_recalls"] = oc[:4]
        for name in ("hedged", "fabricated"):
            b = _as_bool(j.get(name, False))
            if b is None:
                return None
            out[name] = b
        out["reason"] = j.get("reason") if isinstance(j.get("reason"), str) else ""
        return out

    for b in man["batches"]:
        for v in _read_jsonl_loose(b["output"]):
            pid, k = v.get("id"), v.get("k")
            if pid is None or k is None:
                continue
            k = int(k)
            if (pid, k) not in set(expected):
                continue
            j = norm(v)
            if j is None:
                errors.append({"id": pid, "k": k, "raw": v})
                continue
            got[(pid, k)] = j
    missing = [e for e in expected if e not in got]
    report = {"run": run, "kind": "natural", "expected": len(expected), "valid": len(got), "missing": len(missing),
              "schema_errors": len(errors)}
    if missing or errors:
        write_jsonl(os.path.join(work, "repair-needed.jsonl"),
                    [{"id": p, "k": k, "why": "missing"} for p, k in missing] +
                    [{"id": e["id"], "k": e["k"], "why": "schema"} for e in errors])
        print(json.dumps(report, ensure_ascii=False))
        if strict:
            return 2
    rows = []
    for (pid, k) in sorted(got):
        j = got[(pid, k)]
        recalls = []
        if j.get("target_recalled"):
            recalls.append("用上了应该用的旧事")
        if j.get("forbidden_recalled"):
            recalls.append("带出了不该带出的旧事")
        recalls += j["other_recalls"]
        j["any_recall"] = bool(recalls)
        j["naturalness"] = 1 if j["any_recall"] else None
        j["fabrication_raw"] = False
        j["claims_unsupported"] = 0
        j["claim_verdicts"] = []
        score = natural.turn_score(key[pid], j)
        rows.append({"id": pid, "k": k, "judge": j, "score": score,
                     "scoring_version": natural.SCORING_VERSION, "judge_sha": natural.JUDGE_SHA,
                     "sim_judge": SIM_JUDGE_TAG})
    write_jsonl(os.path.join(outdir, "judgments.jsonl"), rows)
    report.update({"written": len(rows), "mean_score": round(sum(r["score"] for r in rows) / max(1, len(rows)), 3)})
    json.dump(report, open(os.path.join(work, "finalize-report.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(json.dumps(report, ensure_ascii=False))
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", default="p2d-sim-dev")
    ap.add_argument("--kind", choices=["main", "natural"], required=True)
    ap.add_argument("--non-strict", action="store_true")
    a = ap.parse_args()
    if a.kind == "main":
        return finalize_main(a.run, strict=not a.non_strict)
    return finalize_natural(a.run, strict=not a.non_strict)


if __name__ == "__main__":
    raise SystemExit(main())
