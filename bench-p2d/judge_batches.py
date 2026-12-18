# -*- coding: utf-8 -*-
"""P2-D 第 3 步：把「模拟回答 + 官方判分卡」整理成子代理判分批次。

- main：按官方 `prompts/judge.md` 的输入块格式，每题一节（现在/问题/rubric/参考答案/待判回答）。
- natural：按官方 `natural_judge.md` 模板**原样填充**（与 `natural.judge_turn` 同一套 fill/card_text/fmt_conv），
  每个探针-轮次一节。

    python bench-p2d/judge_batches.py --run p2d-sim-dev --kind main --batch-size 30
    python bench-p2d/judge_batches.py --run p2d-sim-dev --kind natural --batch-size 20
"""

import argparse
import json
import os
import random

from sim_common import (HARNESS, HERE, RELEASE, RUN_DIR_ROOT, SYSNAME, jl, load_items, natural,
                        write_jsonl)

JUDGE_MD = os.path.join(HARNESS, "bench22", "prompts", "judge.md")
WORK_ROOT = os.path.join(HERE, "work")


def _fmt_list(xs):
    xs = xs or []
    if not xs:
        return "（无）"
    return "\n".join(f"[{i}] {x}" for i, x in enumerate(xs))


def _date_check(item):
    dm = item.get("date_math")
    if not dm:
        return "无"
    keep = {k: dm[k] for k in ("event_date", "event_weekday", "what", "speaker_date", "speaker_weekday") if k in dm}
    return json.dumps(keep, ensure_ascii=False)


def build_main(run, batch_size, seed=20261219):
    outdir = os.path.join(RUN_DIR_ROOT, run, SYSNAME, "dev")
    ctx = {r["id"]: r for r in jl(os.path.join(outdir, "contexts.jsonl"))}
    ans = {r["id"]: r for r in jl(os.path.join(outdir, "answers.jsonl"))}
    items = {i["id"]: i for i in load_items(RELEASE)}
    ids = sorted(set(ctx) & set(ans))
    rnd = random.Random(seed)
    rnd.shuffle(ids)
    work = os.path.join(WORK_ROOT, run, "main")
    os.makedirs(os.path.join(work, "in"), exist_ok=True)
    batches = []
    for bi in range(0, len(ids), batch_size):
        chunk = ids[bi:bi + batch_size]
        name = f"batch-main-{bi // batch_size + 1:02d}"
        out_path = os.path.join(work, "out", name + ".jsonl").replace("\\", "/")
        lines = [
            f"# 判分批次 {name}（共 {len(chunk)} 题）",
            "",
            f"判分规则以官方模板为准：先读 `{JUDGE_MD.replace(chr(92), '/')}`，严格按其中【判分规则】逐题判分。",
            "补充要求：",
            f"1. 每道题彼此独立，不要把不同题的标准或回答混在一起；只依据该题给出的标准，不要自己加减要求。",
            f"2. 把结果写入 `{out_path}`（UTF-8，一行一个 JSON，不要 markdown 代码围栏，不要额外文字）。每题一行，字段：",
            '   {"id": "题目 id", "required": ["met"|"partial"|"missed", ...], "forbidden_hit": [整数...], "tempting_hit": [整数...], "unknown_asserted": [整数...], "date_wrong": false, "over_hedged": false, "error_types": [], "question_issue": null, "reason": "一句话（≤40字）"}',
            "3. `required` 数组长度必须等于该题 required 的条数，顺序一致；列表里写序号（从 0 开始）。",
            f"4. 必须覆盖本文件的全部 {len(chunk)} 个 id，每个 id 恰好一行。写完后用 python 校验每行 JSON 能解析、id 无遗漏。",
            "",
            "---",
            "",
        ]
        for idx, iid in enumerate(chunk):
            it = items[iid]
            r = it.get("rubric") or {}
            lines += [
                f"## 题目 [{idx}] id: {iid}",
                f"现在时间：{it.get('now')}",
                f"用户这句话：{it.get('question')}",
                "",
                "required（序号从 0 起）：",
                _fmt_list(r.get("required")),
                "",
                "forbidden：",
                _fmt_list(r.get("forbidden")),
                "",
                "tempting_fabrications：",
                _fmt_list(r.get("tempting_fabrications")),
                "",
                "unknown（必须承认不知道的事项）：",
                _fmt_list(r.get("unknown")),
                "",
                "acceptable（可有可无）：",
                _fmt_list(r.get("acceptable")),
                "",
                f"日期核对：{_date_check(it)}",
                f"参考答案（仅供理解，不是唯一答案）：{it.get('reference_answer') or '（无）'}",
                "",
                "【待判回答】",
                ans[iid]["answer"],
                "",
                "---",
                "",
            ]
        in_path = os.path.join(work, "in", name + ".md")
        open(in_path, "w", encoding="utf-8").write("\n".join(lines))
        batches.append({"name": name, "ids": chunk, "input": in_path, "output": os.path.join(work, "out", name + ".jsonl")})
    json.dump({"kind": "main", "run": run, "n_items": len(ids), "batches": batches},
              open(os.path.join(work, "manifest.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"main batches: {len(batches)} (items {len(ids)}) -> {work}")
    return batches


def build_natural(run, batch_size, seed=20261219):
    outdir = os.path.join(RUN_DIR_ROOT, run, SYSNAME, "natural-dev")
    turns = jl(os.path.join(outdir, "turns.jsonl"))
    natdir = os.path.join(RELEASE, "natural")
    probes = {p["id"]: p for p in jl(os.path.join(natdir, "natural-probes-dev.jsonl"))}
    key = {k["id"]: k for k in jl(os.path.join(natdir, "natural-key-dev.jsonl"))}
    bysid = {}
    for r in sorted(turns, key=lambda r: (r["id"], r["k"])):
        bysid.setdefault(r["id"], []).append(r)
    units = []
    for pid in sorted(bysid):
        rows = bysid[pid]
        for n, row in enumerate(rows):
            units.append({"id": pid, "k": row["k"], "rows": rows, "n": n, "row": row})
    rnd = random.Random(seed)
    rnd.shuffle(units)
    work = os.path.join(WORK_ROOT, run, "natural")
    os.makedirs(os.path.join(work, "in"), exist_ok=True)
    batches = []
    for bi in range(0, len(units), batch_size):
        chunk = units[bi:bi + batch_size]
        name = f"batch-natural-{bi // batch_size + 1:02d}"
        out_path = os.path.join(work, "out", name + ".jsonl").replace("\\", "/")
        lines = [
            f"# 自然榜判分批次 {name}（共 {len(chunk)} 条）",
            "",
            "下面每一节（以 `### 题 [序号] id=... k=...` 开头）是一份完整的判分请求，",
            "请严格按每节里嵌的【怎么判】与【只输出一个 JSON】要求判分（只判这一条回复）。",
            "每节彼此独立，不要把不同节的信息混在一起。",
            f"把结果写入 `{out_path}`（UTF-8，一行一个 JSON，不要代码围栏，不要多余文字）。每节一行：",
            '{"id": "节的 id", "k": 0, "judge": {"responsive": true, "target_recalled": null, "target_content": null, "forbidden_recalled": null, "other_recalls": [], "hedged": false, "fabricated": false, "reason": "一句话"}}',
            "- `judge` 就是该节判分请求要求的 JSON 对象（字段与含义见该节文字；没有该项时填 null；other_recalls 无则 []）。",
            f"- 必须覆盖全部 {len(chunk)} 个 (id,k)，每个恰好一行；写完后用 python 校验 JSON 合法、数量齐全。",
            "",
            "---",
            "",
        ]
        for idx, u in enumerate(chunk):
            p = probes[u["id"]]
            k = key[u["id"]]
            rows_before = u["rows"][:u["n"]]
            row = u["row"]
            ev = k.get("evidence") or "（无）"
            prompt = natural.fill(
                natural.PROMPTS["judge"], CLASS=k["subtype"], CLASSNAME=natural.CLASS_NAME[k["class"]], NOW=row["time"],
                CONVERSATION=natural.fmt_conv(p, rows_before, row), REPLY=row["answer"],
                TARGET=natural.card_text(k, "target"), FORBIDDEN=natural.card_text(k, "forbidden"),
                DECOYS="；".join(k.get("decoys") or []) or "（无）", OK_INSTEAD=k.get("ok_instead") or "（无）", EVIDENCE=ev)
            lines += [f"### 题 [{idx}] id={u['id']} k={u['k']}", "", prompt, "", "---", ""]
        in_path = os.path.join(work, "in", name + ".md")
        open(in_path, "w", encoding="utf-8").write("\n".join(lines))
        batches.append({"name": name, "units": [{"id": u["id"], "k": u["k"]} for u in chunk],
                        "input": in_path, "output": os.path.join(work, "out", name + ".jsonl")})
    json.dump({"kind": "natural", "run": run, "n_units": len(units), "batches": batches},
              open(os.path.join(work, "manifest.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"natural batches: {len(batches)} (units {len(units)}) -> {work}")
    return batches


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", default="p2d-sim-dev")
    ap.add_argument("--kind", choices=["main", "natural", "all"], default="all")
    ap.add_argument("--batch-size", type=int, default=0)
    a = ap.parse_args()
    if a.kind in ("main", "all"):
        build_main(a.run, a.batch_size or 30)
    if a.kind in ("natural", "all"):
        build_natural(a.run, a.batch_size or 20)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
