# -*- coding: utf-8 -*-
"""把 `loom-valve` 注册进官方 REGISTRY，再按原样调官方 runner / natural。

    python bench-p2c/run_p2c.py --release <dataset> --system loom-valve --split dev --run p2c-dev
    python bench-p2c/run_p2c.py natural run --release <dataset> --natural <dataset>/natural \
        --system loom-valve --split dev --run p2c-dev-natural
    python bench-p2c/run_p2c.py --release <dataset> --system loom-valve --split dev --run p2c-sentinel --sentinel

环境：
    BENCH22_HARNESS  benchmark-2.2/harness 路径（默认本机工作区路径）
    P2C_*            见 valve_system.py / valve_bridge.mjs

注意：本入口**不改**官方 harness 任何文件，只往 `systems.REGISTRY` 这个 dict
里塞一项（与旧 `bench-22/run_dev.py` 同一手法）；`--system` 的 choices 在
`parse_args()` 时才求值，所以 register 必须在 main 之前。
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
_cands = [
	os.environ.get("BENCH22_HARNESS") or "",
	os.path.join(HERE, "..", "dsh-memory-loom-work", "cmb-2.2", "benchmark-2.2", "harness"),
	os.path.join(os.path.expanduser("~"), "Desktop", "dsh-memory-loom-work", "cmb-2.2", "benchmark-2.2", "harness"),
]
HARNESS = next((os.path.abspath(c) for c in _cands if c and os.path.isdir(c)), "")
if not HARNESS:
	sys.stderr.write("找不到 benchmark-2.2/harness；请设 BENCH22_HARNESS\n")
	sys.exit(2)

sys.path.insert(0, HARNESS)
sys.path.insert(0, HERE)
# 本机未装 numpy 时用受控替身顶住 `bench22.systems` 的顶层 import（仅参考基线用 numpy；
# 真用到 numpy 属性会立刻抛错，见 `_stubs/numpy.py`）。装了真 numpy 就不走这里。
try:
	import numpy  # noqa: F401
except ImportError:
	sys.path.insert(0, os.path.join(HERE, "_stubs"))

from bench22 import systems  # noqa: E402
from valve_system import register  # noqa: E402

register(systems.REGISTRY)

if len(sys.argv) > 1 and sys.argv[1] == "natural":
	sys.argv = [sys.argv[0], *sys.argv[2:]]
	from bench22 import natural  # noqa: E402

	sys.exit(natural.main())
else:
	from bench22 import runner  # noqa: E402

	sys.exit(runner.main())
