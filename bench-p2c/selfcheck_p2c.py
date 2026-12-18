# -*- coding: utf-8 -*-
"""P2-C 适配器离线自检（不需要任何模型密钥/网关）。

    python bench-p2c/selfcheck_p2c.py

覆盖：新阀门读旧引擎 v12 库、注入硬顶、`used_turns` 只来自编译结果、
mark/rewind（tail 不进回退后的记忆）、同输入确定性、关闭清理。
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
HARNESS = os.environ.get("BENCH22_HARNESS") or os.path.join(
	os.path.expanduser("~"), "Desktop", "dsh-memory-loom-work", "cmb-2.2", "benchmark-2.2", "harness"
)
if os.path.isdir(HARNESS):
	sys.path.insert(0, os.path.abspath(HARNESS))
try:
	import numpy  # noqa: F401
except ImportError:
	sys.path.insert(0, os.path.join(HERE, "_stubs"))
sys.path.insert(0, HERE)

from bench22 import systems  # noqa: E402
from valve_system import ValveSystem, register  # noqa: E402

register(systems.REGISTRY)

BASE_TIME = "2026-01-10T10:00:00+08:00"
TURNS = [
	("我对香菜过敏，记住。", "好的，记住你对香菜过敏。"),
	("周末打算去看房。", "好，记下你周末去看房。"),
	("今天有点累，早点睡。", "嗯，早点休息。"),
	("我养了一只猫叫汤团。", "汤团这个名字好。"),
]

checks = []


def check(name, cond, detail=""):
	checks.append((name, bool(cond), detail))
	if not cond:
		print(f"FAIL {name} {detail}")


def main():
	sysname = "loom-valve"
	check("registered", sysname in systems.REGISTRY)
	s = systems.REGISTRY[sysname](None)
	try:
		for i, (u, a) in enumerate(TURNS, start=1):
			mm = 10 + i
			s.ingest({"turn": i, "time": f"2026-01-10T10:{mm:02d}:00+08:00", "user": u, "assistant": a})
		now = "2026-01-10T12:00:00+08:00"
		r1 = s.retrieve("我对什么过敏？", now, len(TURNS), item_id="T1")
		check("prompt non-empty", len(r1.prompt) > 20, f"len={len(r1.prompt)}")
		check("tokens hard cap <=2100", 0 < r1.meta.get("tokens", 99999) <= 2100, str(r1.meta.get("tokens")))
		check("degraded empty", r1.meta.get("degraded") == [], str(r1.meta.get("degraded")))
		check("used_turns within cutoff", all(t <= len(TURNS) for t in r1.used_turns), str(r1.used_turns))
		r1b = s.retrieve("我对什么过敏？", now, len(TURNS), item_id="T1")
		check("deterministic text", r1b.prompt == r1.prompt)
		check("deterministic tokens/used", r1b.meta.get("tokens") == r1.meta.get("tokens") and r1b.used_turns == r1.used_turns)

		# mark -> tail -> retrieve -> rewind
		tok = s.mark()
		check("mark returns token", isinstance(tok, int), repr(tok))
		s.ingest({"turn": 5, "time": "2026-01-10T12:01:00+08:00", "user": "尾巴消息-甲", "assistant": "尾巴回复-甲"})
		s.ingest({"turn": 6, "time": "2026-01-10T12:02:00+08:00", "user": "尾巴消息-乙", "assistant": "尾巴回复-乙"})
		rt = s.retrieve("我们刚才在聊什么？", "2026-01-10T12:03:00+08:00", 6, item_id="T-TAIL")
		check("tail visible in prompt", "尾巴消息-乙" in rt.prompt, rt.prompt[-160:])
		check("tail used_turns > cutoff allowed", 6 in rt.used_turns or 5 in rt.used_turns, str(rt.used_turns))
		s.rewind(tok)
		check("mark idempotent after rewind", s.mark() == tok)
		ra = s.retrieve("我们刚才在聊什么？", "2026-01-10T12:03:00+08:00", 4, item_id="T-AFTER")
		check("tail gone after rewind", "尾巴消息" not in ra.prompt and all(t <= 4 for t in ra.used_turns), str(ra.used_turns))
	finally:
		s.close()
	failed = [c for c in checks if not c[1]]
	for name, ok, detail in checks:
		print(("PASS " if ok else "FAIL ") + name + (f"  [{detail}]" if detail and not ok else ""))
	print(f"selfcheck: {len(checks) - len(failed)}/{len(checks)} passed")
	return 1 if failed else 0


if __name__ == "__main__":
	sys.exit(main())
