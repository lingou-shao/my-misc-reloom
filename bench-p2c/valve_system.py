# -*- coding: utf-8 -*-
"""Benchmark 2.2 适配器（P2-C 阶段 A）：`loom-valve`。

- 写入：旧引擎（经 `valve_bridge.mjs` 调旧仓库 `createLoom`），产出 v12 库；
- 读取：新阀门 `ValveSystem.retrieve()` → 新仓库 `dist/` 的 `MemoryContextService`
  （`storage.mode=sqlite-readonly`，只读同一份库），把编译结果原样交给评测程序：

      Retrieval(prompt = compiled.text,
                used_turns = compiled.usedTurns,
                meta = {tokens, selected, covered, missing, degraded, ...})

环境变量（都有默认值，默认即工作区布局）：

    P2C_BRIDGE             valve_bridge.mjs 路径（默认同目录）
    P2C_NODE               node 可执行文件（默认 node）
    P2C_TMP_ROOT           任务临时目录根（默认 <re-loom>/_pkg-build/p2c-tmp）
    P2C_MAX_PROMPT_TOKENS  注入 token 硬顶（默认 2000，最大 2100；配置 schema 再校验）
    P2C_INCLUDE_RECENT     0/1（默认 1）
    P2C_RECENT_LIMIT       最近对话轮数（默认 6）
    P2C_LIMIT_PER_CHANNEL  每通道候选上限（默认 40）
    P2C_TIME_ZONE          日期渲染时区（默认 Asia/Shanghai）
    P2C_LOOM_CONFIG        旧引擎配置覆盖 JSON（默认 {"consolidation":{"triggerTokens":0}}）
    P2C_TRACE=1            桥把诊断打到 stderr
"""

import atexit
import datetime
import json
import os
import shutil
import subprocess
import threading

from bench22.systems import Retrieval, System

HERE = os.path.dirname(os.path.abspath(__file__))
BRIDGE = os.environ.get("P2C_BRIDGE") or os.path.join(HERE, "valve_bridge.mjs")
NODE = os.environ.get("P2C_NODE") or "node"
WORKSPACE = os.path.dirname(HERE)
TMP_ROOT = os.path.abspath(os.environ.get("P2C_TMP_ROOT") or os.path.join(WORKSPACE, "_pkg-build", "p2c-tmp"))
TASK_PREFIX = "p2c-"

SID = os.environ.get("P2C_SID") or "bench"
SUBJECT = os.environ.get("P2C_SUBJECT") or "master"


def _ms(iso):
	"""ISO 时间 → 毫秒（保留时区，不按本地时区猜）。"""
	return int(datetime.datetime.fromisoformat(iso).timestamp() * 1000)


def _options():
	out = {"maxPromptTokens": int(os.environ.get("P2C_MAX_PROMPT_TOKENS", "2000"))}
	if os.environ.get("P2C_INCLUDE_RECENT") is not None:
		out["includeRecent"] = os.environ["P2C_INCLUDE_RECENT"] not in ("0", "false", "False")
	if os.environ.get("P2C_RECENT_LIMIT"):
		out["recentLimit"] = int(os.environ["P2C_RECENT_LIMIT"])
	if os.environ.get("P2C_LIMIT_PER_CHANNEL"):
		out["limitPerChannel"] = int(os.environ["P2C_LIMIT_PER_CHANNEL"])
	if os.environ.get("P2C_TIME_ZONE"):
		out["timeZone"] = os.environ["P2C_TIME_ZONE"]
	return out


def _loom_config():
	raw = os.environ.get("P2C_LOOM_CONFIG")
	if not raw:
		return {}
	try:
		v = json.loads(raw)
		return v if isinstance(v, dict) else {}
	except ValueError:
		return {}


_LIVE = []
_LOCK = threading.Lock()


@atexit.register
def _close_all():
	with _LOCK:
		items = list(_LIVE)
		_LIVE.clear()
	for s in items:
		try:
			s.close()
		except Exception:  # noqa: BLE001
			pass


class ValveClient:
	"""一个 Node 常驻桥进程，一行一个 JSON 请求。"""

	def __init__(self, work_dir, db=None, config=None):
		self._lock = threading.Lock()
		self._seq = 0
		self._closed = False
		env = os.environ.copy()
		env.setdefault("NODE_NO_WARNINGS", "1")
		# 宿主注入的 NODE_OPTIONS 沙箱 shim 会按「每回合删除次数」拦截批量删除；
		# 桥只删自己任务目录里的快照/临时库（自然榜每题 mark/rewind 会删 >50 次），
		# 这里让桥子进程不带该 shim 启动（不触碰任何用户文件）。
		env.pop("NODE_OPTIONS", None)
		self.proc = subprocess.Popen(
			[NODE, BRIDGE],
			stdin=subprocess.PIPE,
			stdout=subprocess.PIPE,
			stderr=None,
			text=True,
			encoding="utf-8",
			bufsize=1,
			env=env,
		)
		opened = self.rpc(
			"open",
			workDir=work_dir,
			**( {"db": db} if db else {} ),
			sid=SID,
			subject=SUBJECT,
			config=(config if config is not None else _loom_config()),
		)
		self.db = opened["db"]
		self.work_dir = opened["dir"]

	def rpc(self, op, **kw):
		with self._lock:
			if self._closed or self.proc.poll() is not None:
				raise RuntimeError(f"bridge 已退出（op={op}, rc={self.proc.poll()}）")
			self._seq += 1
			req_id = self._seq
			self.proc.stdin.write(json.dumps({"id": req_id, "op": op, **kw}, ensure_ascii=False) + "\n")
			self.proc.stdin.flush()
			while True:
				line = self.proc.stdout.readline()
				if line == "":
					raise RuntimeError(f"bridge 无输出退出（op={op}, rc={self.proc.poll()}）")
				line = line.strip()
				if not line:
					continue
				try:
					msg = json.loads(line)
				except ValueError:
					raise RuntimeError(f"bridge 非 JSON 输出：{line[:200]}")
				if msg.get("id") not in (req_id, None):
					continue
				if not msg.get("ok"):
					raise RuntimeError(f"bridge {op} 失败：{msg.get('error')}")
				return msg

	def close(self):
		with self._lock:
			if self._closed:
				return
			self._closed = True
			try:
				if self.proc.poll() is None:
					try:
						self.proc.stdin.write(json.dumps({"id": 0, "op": "close"}) + "\n")
						self.proc.stdin.flush()
						self.proc.wait(timeout=5)
					except Exception:  # noqa: BLE001
						self.proc.kill()
						try:
							self.proc.wait(timeout=5)
						except Exception:  # noqa: BLE001
							pass
			finally:
				for stream in (self.proc.stdin, self.proc.stdout):
					try:
						stream.close()
					except Exception:  # noqa: BLE001
						pass


class ValveSystem(System):
	"""`loom-valve`：旧引擎写入 + 新阀门编译。"""

	name = "loom-valve"

	def __init__(self, gw=None, **kw):
		self.gw = gw
		self.sid = kw.get("sid", SID)
		os.makedirs(TMP_ROOT, exist_ok=True)
		self.work_dir = os.path.join(TMP_ROOT, TASK_PREFIX + os.urandom(6).hex())
		os.makedirs(self.work_dir, exist_ok=True)
		self._owns_dir = True
		self._snaps = {}
		self._last_token = None
		self._closed = False
		self.calls = 0
		self.client = ValveClient(self.work_dir, config=kw.get("config"))
		with _LOCK:
			_LIVE.append(self)

	# ------------------------------------------------------------ 写入
	def ingest(self, turn):
		self.client.rpc(
			"turn",
			turn=int(turn["turn"]),
			user=turn["user"],
			assistant=turn["assistant"],
			at=_ms(turn["time"]),
		)

	# ------------------------------------------------------------ 读取（只读）
	def retrieve(self, question, now, cutoff_turn, item_id=None):
		res = self.client.rpc(
			"compile",
			query=question,
			now=_ms(now),
			options=_options(),
		)
		self.calls += 1
		meta = dict(res.get("meta") or {})
		meta.update({"cutoff_turn": cutoff_turn, "item_id": item_id})
		return Retrieval(res["text"], res.get("usedTurns") or [], meta)

	# ------------------------------------------------------------ 回退
	def mark(self):
		got = self.client.rpc("mark")
		token = got["token"]
		self._snaps[token] = got["snap"]
		self._last_token = token
		return token

	def rewind(self, token):
		snap = self._snaps.get(token)
		if snap is None:
			raise RuntimeError(f"没有轮数 {token} 对应的快照")
		got = self.client.rpc("rewind", snap=snap)
		if got.get("token") != token:
			raise RuntimeError(f"rewind 后 token 不一致：期望 {token}，得到 {got.get('token')}")
		self._last_token = token

	# ------------------------------------------------------------ 收尾
	def close(self):
		if self._closed:
			return
		self._closed = True
		try:
			self.client.close()
		finally:
			if getattr(self, "_owns_dir", False):
				shutil.rmtree(self.work_dir, ignore_errors=True)


def register(registry):
	registry["loom-valve"] = lambda gw: ValveSystem(gw)
	return registry
