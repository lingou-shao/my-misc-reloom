# -*- coding: utf-8 -*-
"""P2-C 阶段 A 离线检索面读数（不需要任何模型密钥）。

用 `loom-valve`（旧引擎写入 + 新阀门编译）在 benchmark 2.2 **开发集**上只跑
`ingest → retrieve`，不调答题/判分模型（因此**不是**官方 A/S 分数）。产出：

1. 主榜 dev（M01/M02，`kind=main`）每题的编译结果摘要：
   - 注入 token（`counter.estimate`，硬顶 2100）、字符数
   - `used_turns` 与 answer-key `evidence_turns` 的交集（金标证据是否进提示词）
   - 泄漏（`used_turns > cutoff_turn`，应为 0）
   - 按 `probe_type` 分组的命中率 / token 分布
2. 自然榜 dev **tier A**（不依赖现场回复，tier B 跳过）：tail 经
   `mark → ingest(tail) → retrieve → rewind` 流程，按 X 类同官方口径计算
   `needed_memory_reached`（`evidence` 里的「第N轮」∩ used_turns）；并统计
   克制侧类（Y/N0）的 `terms_absent` 是否落进提示词。

    python bench-p2c/offline_probe.py --release <dataset> --out <outdir> [--personas M01,M02]
"""

import argparse
import concurrent.futures as cf
import datetime
import json
import os
import re
import statistics
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
HARNESS = os.environ.get("BENCH22_HARNESS") or os.path.join(
	os.path.expanduser("~"), "Desktop", "dsh-memory-loom-work", "cmb-2.2", "benchmark-2.2", "harness"
)
sys.path.insert(0, os.path.abspath(HARNESS))
sys.path.insert(0, HERE)
try:
	import numpy  # noqa: F401
except ImportError:
	sys.path.insert(0, os.path.join(HERE, "_stubs"))

from bench22.release import jl, load_histories, load_items  # noqa: E402
from bench22.systems import REGISTRY  # noqa: E402
from valve_system import register  # noqa: E402

register(REGISTRY)


def ms(iso):
	return int(datetime.datetime.fromisoformat(iso).timestamp() * 1000)


def pct(x, n):
	return round(100.0 * x / n, 1) if n else None


def dist(xs, q):
	if not xs:
		return None
	xs = sorted(xs)
	i = min(len(xs) - 1, max(0, int(round(q * (len(xs) - 1)))))
	return round(xs[i], 1)


def run_main_persona(release, out_dir, persona, hist):
	items = [i for i in load_items(release) if i.get("split") == "dev" and i["persona"] == persona and i.get("kind") == "main"]
	items.sort(key=lambda x: (x["cutoff_turn"], x["id"]))
	sysname = "loom-valve"
	s = REGISTRY[sysname](None)
	rows = []
	t0 = time.time()
	pos = 0
	try:
		for idx, it in enumerate(items):
			while pos < it["cutoff_turn"]:
				t = hist[persona][pos]
				s.ingest({"turn": t["turn"], "time": t["time"], "user": t["user"], "assistant": t["assistant"]})
				pos += 1
			ret = s.retrieve(it["question"], it["now"], it["cutoff_turn"], item_id=it["id"])
			ev = [int(x) for x in (it.get("evidence_turns") or [])]
			ev_set = set(ev)
			used = set(int(x) for x in ret.used_turns)
			hit = sorted(ev_set & used)
			row = {
				"id": it["id"],
				"persona": persona,
				"cutoff_turn": it["cutoff_turn"],
				"now": it["now"],
				"probe_type": it.get("probe_type"),
				"kind": it.get("kind"),
				"content_tags": it.get("content_tags") or [],
				"difficulty": it.get("difficulty"),
				"question_chars": len(it["question"]),
				"tokens": ret.meta.get("tokens"),
				"chars": ret.meta.get("chars"),
				"used_count": len(ret.used_turns),
				"used_turns": sorted(used),
				"evidence_turns": ev,
				"evidence_hits": hit,
				"evidence_hit_any": bool(hit),
				"evidence_hit_all": bool(ev) and len(hit) == len(ev_set),
				"degraded": ret.meta.get("degraded"),
				"selected": len(ret.meta.get("selected") or []),
				"missing": len(ret.meta.get("missing") or []),
				"aggregate": ret.meta.get("aggregate"),
				"leak_turns": [t for t in ret.used_turns if t > it["cutoff_turn"]],
			}
			rows.append(row)
			if (idx + 1) % 100 == 0:
				print(f"[{persona}] {idx + 1}/{len(items)} {time.time() - t0:.0f}s", flush=True)
	finally:
		s.close()
	return rows


def run_natural_persona(release, out_dir, persona, hist, natdir):
	probes, key = [], {}
	for p in jl(os.path.join(natdir, "natural-probes-dev.jsonl")):
		if p["persona"] == persona and p["split"] == "dev":
			probes.append(p)
	for r in jl(os.path.join(natdir, "natural-key-dev.jsonl")):
		key[r["id"]] = r
	# tier B 需要现场模型回复，离线不跑
	probes = [p for p in probes if p["tier"] == "A"]
	probes.sort(key=lambda p: (p["cutoff_turn"], p["id"]))
	s = REGISTRY["loom-valve"](None)
	rows = []
	t0 = time.time()
	pos = 0
	try:
		for p in probes:
			while pos < p["cutoff_turn"]:
				t = hist[persona][pos]
				s.ingest({"turn": t["turn"], "time": t["time"], "user": t["user"], "assistant": t["assistant"]})
				pos += 1
			k = key[p["id"]]
			tok = s.mark()
			seq = p["cutoff_turn"]
			for tt in p.get("tail") or []:
				seq += 1
				s.ingest({"turn": seq, "time": tt["time"], "user": tt["user"], "assistant": tt["assistant"]})
			probe = p["probe"]
			ret = s.retrieve(probe["user"], probe["time"], seq, item_id=p["id"])
			used = set(int(x) for x in ret.used_turns)
			ev_text = k.get("evidence") or ""
			ev_turns = {int(n) for n in re.findall(r"第(\d+)轮", ev_text)}
			reached = bool(ev_turns) and bool(ev_turns & used)
			absent = [t for t in (k.get("terms_absent") or []) if t and t in ret.prompt]
			rows.append({
				"id": p["id"],
				"persona": persona,
				"class": k.get("class"),
				"subtype": k.get("subtype"),
				"tier": p["tier"],
				"cutoff_turn": p["cutoff_turn"],
				"visible_until": seq,
				"tail_n": len(p.get("tail") or []),
				"tokens": ret.meta.get("tokens"),
				"chars": ret.meta.get("chars"),
				"used_count": len(ret.used_turns),
				"used_turns": sorted(used),
				"evidence_turns": sorted(ev_turns),
				"needed_reached": reached,
				"terms_absent_hits": absent,
				"degraded": ret.meta.get("degraded"),
				"leak_turns": [t for t in ret.used_turns if t > seq],
			})
			s.rewind(tok)
			assert s.mark() == tok
	finally:
		s.close()
	return rows


def summarize_main(rows):
	by_type = {}
	for r in rows:
		b = by_type.setdefault(r["probe_type"], {"n": 0, "hit_any": 0, "hit_all": 0, "has_ev": 0, "tokens": []})
		b["n"] += 1
		if r["evidence_turns"]:
			b["has_ev"] += 1
			b["hit_any"] += int(r["evidence_hit_any"])
			b["hit_all"] += int(r["evidence_hit_all"])
		b["tokens"].append(r["tokens"])
	out = {}
	for k, b in sorted(by_type.items(), key=lambda kv: (-kv[1]["n"], str(kv[0]))):
		out[k] = {
			"n": b["n"],
			"with_evidence": b["has_ev"],
			"evidence_hit_any_pct": pct(b["hit_any"], b["has_ev"]),
			"evidence_hit_all_pct": pct(b["hit_all"], b["has_ev"]),
			"tokens_median": dist(b["tokens"], 0.5),
			"tokens_p95": dist(b["tokens"], 0.95),
		}
	all_ev = [r for r in rows if r["evidence_turns"]]
	toks = [r["tokens"] for r in rows]
	return {
		"n_items": len(rows),
		"n_with_evidence": len(all_ev),
		"evidence_hit_any_pct": pct(sum(1 for r in all_ev if r["evidence_hit_any"]), len(all_ev)),
		"evidence_hit_all_pct": pct(sum(1 for r in all_ev if r["evidence_hit_all"]), len(all_ev)),
		"tokens": {"median": dist(toks, 0.5), "p95": dist(toks, 0.95), "max": max(toks) if toks else None,
			"mean": round(statistics.mean(toks), 1) if toks else None},
		"degraded_items": sum(1 for r in rows if r["degraded"]),
		"leak_items": sum(1 for r in rows if r["leak_turns"]),
		"by_probe_type": out,
		"by_persona": {
			p: {"n": len([r for r in rows if r["persona"] == p]),
				"tokens_median": dist([r["tokens"] for r in rows if r["persona"] == p], 0.5),
				"evidence_hit_any_pct": pct(sum(1 for r in all_ev if r["persona"] == p and r["evidence_hit_any"]), len([r for r in all_ev if r["persona"] == p]))}
			for p in sorted({r["persona"] for r in rows})
		},
	}


def summarize_natural(rows):
	by_class = {}
	for r in rows:
		b = by_class.setdefault(r["class"], {"n": 0, "reached": 0, "absent_hits": 0, "tokens": []})
		b["n"] += 1
		b["reached"] += int(r["needed_reached"])
		b["absent_hits"] += int(bool(r["terms_absent_hits"]))
		b["tokens"].append(r["tokens"])
	xs = [r for r in rows if r["class"] == "X"]
	x_reached = [r for r in xs if r["needed_reached"]]
	out = {
		"n_tierA": len(rows),
		"tierA_note": "tier B（19/95 的 dev 探针）依赖现场模型回复，离线未跑",
		"x_diagnostics_offline": {
			"n_X": len(xs),
			"needed_memory_reached_model_pct": pct(len(x_reached), len(xs)),
			"n_reached": len(x_reached),
			"X4": {"n": len([r for r in xs if r["subtype"] == "X4"]),
				"reached_pct": pct(sum(1 for r in xs if r["subtype"] == "X4" and r["needed_reached"]), len([r for r in xs if r["subtype"] == "X4"]))},
		},
		"terms_absent_items": sum(1 for r in rows if r["terms_absent_hits"]),
		"leak_items": sum(1 for r in rows if r["leak_turns"]),
		"degraded_items": sum(1 for r in rows if r["degraded"]),
		"by_class": {
			c: {"n": b["n"], "needed_reached_pct": pct(b["reached"], b["n"]),
				"terms_absent_items_pct": pct(b["absent_hits"], b["n"]),
				"tokens_median": dist(b["tokens"], 0.5)}
			for c, b in sorted(by_class.items())
		},
		"tokens": {"median": dist([r["tokens"] for r in rows], 0.5), "p95": dist([r["tokens"] for r in rows], 0.95),
			"max": max([r["tokens"] for r in rows]) if rows else None},
	}
	return out


def write_jsonl(path, rows):
	with open(path, "w", encoding="utf-8") as f:
		for r in rows:
			f.write(json.dumps(r, ensure_ascii=False) + "\n")


def main():
	ap = argparse.ArgumentParser()
	ap.add_argument("--release", required=True)
	ap.add_argument("--out", required=True)
	ap.add_argument("--personas", default="M01,M02")
	ap.add_argument("--skip-main", action="store_true")
	ap.add_argument("--skip-natural", action="store_true")
	a = ap.parse_args()
	os.makedirs(a.out, exist_ok=True)
	release = os.path.abspath(a.release)
	natdir = os.path.join(release, "natural")
	hist = load_histories(release)
	personas = [p.strip() for p in a.personas.split(",") if p.strip()]
	summary = {"generated_at": datetime.datetime.now().isoformat(timespec="seconds"), "system": "loom-valve",
		"mode": "offline-retrieval-only (no answer/judge model calls)"}
	t0 = time.time()
	main_path = os.path.join(a.out, "main-dev-retrieval.jsonl")
	if not a.skip_main:
		rows = []
		with cf.ThreadPoolExecutor(len(personas)) as ex:
			futs = [ex.submit(run_main_persona, release, a.out, p, hist) for p in personas]
			for f in futs:
				rows += f.result()
		rows.sort(key=lambda r: (r["persona"], r["cutoff_turn"], r["id"]))
		write_jsonl(main_path, rows)
		summary["main_dev"] = summarize_main(rows)
		print("main done", round(time.time() - t0, 1), "s", flush=True)
	elif os.path.exists(main_path):
		summary["main_dev"] = summarize_main(jl(main_path))
	nat_path = os.path.join(a.out, "natural-dev-tierA-retrieval.jsonl")
	if not a.skip_natural:
		rows = []
		with cf.ThreadPoolExecutor(len(personas)) as ex:
			futs = [ex.submit(run_natural_persona, release, a.out, p, hist, natdir) for p in personas]
			for f in futs:
				rows += f.result()
		rows.sort(key=lambda r: (r["persona"], r["cutoff_turn"], r["id"]))
		write_jsonl(nat_path, rows)
		summary["natural_dev_tierA"] = summarize_natural(rows)
		print("natural done", round(time.time() - t0, 1), "s", flush=True)
	elif os.path.exists(nat_path):
		summary["natural_dev_tierA"] = summarize_natural(jl(nat_path))
	with open(os.path.join(a.out, "summary.json"), "w", encoding="utf-8") as f:
		json.dump(summary, f, ensure_ascii=False, indent=1)
	print(json.dumps(summary, ensure_ascii=False, indent=1))
	return 0


if __name__ == "__main__":
	sys.exit(main())
