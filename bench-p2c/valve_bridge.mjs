#!/usr/bin/env node
/**
 * Benchmark 2.2 · P2-C 阶段 A 常驻桥（`loom-valve` 系统）。
 *
 * 分工（VALVE_DESIGN_2026-12-18.md §6 阶段 A）：
 *   - **写入仍由旧引擎**：`ingest` 经旧仓库 `loom-e2e/harness.mjs#createLoom`
 *     走旧版规则抽取，产出 v12 库（facts / events / preferences / l0 / FTS …）。
 *   - **读取只走新阀门**：`retrieve` 用新仓库 `dist/` 的 `createLoomNext`
 *     （`storage.mode=sqlite-readonly`）打开同一份库，调
 *     `services.memoryContext.compile({ scope, sessionId, query, now })`，
 *     把 `compiled.text` 作为 `Retrieval.prompt`、`compiled.usedTurns` 作为
 *     `used_turns`（由 Python 侧 `valve_system.py` 完成）。
 *
 * 协议：stdin 一行一个 JSON 请求，stdout 一行一个 JSON 回复（`id` 回带）：
 *
 *   {"id":1,"op":"open","workDir":"...","db":"...","sid":"bench","subject":"master","config":{...}}
 *   {"id":2,"op":"turn","turn":1,"user":"...","assistant":"...","at":1768500000000}
 *   {"id":3,"op":"compile","query":"...","now":1768503600000,"options":{...}}
 *   {"id":4,"op":"mark"}            -> {"token":n,"snap":k}
 *   {"id":5,"op":"rewind","snap":k} -> {"token":n}
 *   {"id":6,"op":"close"}
 *
 * 与旧桥的差异（`BENCH22_CONTRACT_NOTES_2026-12-18.md` §7）：
 *   1. `turn` 必须带评测程序给的 `turn` 号，并断言 == 已灌轮数 + 1；
 *      不再自计数掩盖协议偏差。
 *   2. `used_turns` 只由新编译器给出（选中证据卡的 `sourceTurns` ∪ 实际
 *      渲染的最近对话轮次），不再做「refs 反解并集」。
 *   3. 不做 `memoryBlock` / `memory_search` / `memory_expand`：旧阀门整条退役。
 *   4. 注入文本硬顶由新配置约束（默认 2000，schema/服务双重硬顶 ≤ 2100）。
 *
 * 回退仍用整库快照（`VACUUM INTO` → 整库替换），理由同旧桥：派生层不记轮次，
 * 无法增量删除；规则允许「结果等价」。
 */
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import readline from 'node:readline';
import { DatabaseSync } from 'node:sqlite';
import { fileURLToPath, pathToFileURL } from 'node:url';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const WORKSPACE = path.resolve(HERE, '..');

function resolveEnvPath(envName, fallback) {
	const v = process.env[envName];
	return v && v.trim() !== '' ? path.resolve(v) : fallback;
}

/** 旧引擎（写入）：旧仓库工作树里的 e2e harness。 */
const OLD_HARNESS = resolveEnvPath(
	'P2C_OLD_HARNESS',
	path.join('C:/Users/shaoz/Documents/GitHub/dsh-memory-loom', 'loom-e2e', 'harness.mjs')
);
/** 新阀门（读取）：新仓库构建产物入口。 */
const NEXT_INDEX = resolveEnvPath(
	'P2C_NEXT_INDEX',
	path.join(WORKSPACE, '_pkg-build', 'p0a1', 'next-src-6d11c44', 'dist', 'index.js')
);
const NEXT_AUTHORIZER = path.join(path.dirname(NEXT_INDEX), 'application', 'ports', 'authorizer.js');

/* stdout 是协议：任何 console 输出都必须去 stderr，否则一行 JSON 就被撕开。 */
const stdout = (obj) => process.stdout.write(`${JSON.stringify(obj)}\n`);
const toStderr = (...args) => process.stderr.write(`${args.map(String).join(' ')}\n`);
for (const key of ['log', 'info', 'warn', 'error', 'debug', 'trace']) console[key] = toStderr;

/* 产品用 Date.now() 取「现在」；模拟时间轴由评测题目的 time/now 拨动。 */
const realNow = Date.now;
let clock = realNow();
Date.now = () => clock;

const TRACE = process.env.P2C_TRACE === '1';
function trace(...args) {
	if (TRACE) toStderr('[p2c]', ...args);
}

let oldMod = null;
let nextMod = null;
let authMod = null;
async function loadModules() {
	if (oldMod === null) {
		oldMod = await import(pathToFileURL(OLD_HARNESS).href);
	}
	if (nextMod === null) {
		nextMod = await import(pathToFileURL(NEXT_INDEX).href);
		authMod = await import(pathToFileURL(NEXT_AUTHORIZER).href);
	}
}

const state = {
	workDir: '',
	dbPath: '',
	sid: 'bench',
	subject: 'master',
	config: {},
	loom: null,
	fed: 0,
	fedOf: new Map(),
	snaps: new Map(),
	snapSeq: 0,
	lastToken: null,
	dirty: true,
	ownsWorkDir: false,
	compiles: 0
};

function cleanupTaskDir(dir) {
	if (!dir || !fs.existsSync(dir)) return;
	try {
		fs.rmSync(dir, { recursive: true, force: true });
	} catch {
		/* 清理失败不改协议结果 */
	}
}

process.on('exit', () => {
	try {
		state.loom?.dispose?.();
	} catch {
		/* ignore */
	}
	if (state.ownsWorkDir && state.workDir) cleanupTaskDir(state.workDir);
});

function seedFromDb() {
	state.fedOf.clear();
	try {
		const db = new DatabaseSync(state.dbPath, { readOnly: true });
		try {
			const hasL0 = db.prepare("SELECT name FROM sqlite_master WHERE type='table' AND name='l0'").get();
			if (hasL0) {
				for (const row of db.prepare('SELECT session_id AS sid, MAX(turn) AS n FROM l0 GROUP BY session_id').all()) {
					state.fedOf.set(String(row.sid), Number(row.n));
				}
			}
		} finally {
			db.close();
		}
	} catch {
		/* 新库：文件还不存在 */
	}
}

function startOldLoom(startTurns) {
	const base = { consolidation: { triggerTokens: 0 }, backup: { keep: 2 } };
	const merged = { ...base, ...state.config };
	state.loom = oldMod.createLoom({
		dbPath: state.dbPath,
		config: merged,
		startTurns,
		settleRounds: Number(process.env.P2C_SETTLE_ROUNDS ?? '1')
	});
}

/** 当前库的整库快照（同旧桥：先 checkpoint，再 `VACUUM INTO`）。 */
function snapshot() {
	const seq = (state.snapSeq += 1);
	const target = path.join(state.workDir, `snap-${seq}.db`);
	fs.rmSync(target, { force: true });
	const side = new DatabaseSync(state.dbPath);
	try {
		side.exec('PRAGMA busy_timeout = 8000');
		try {
			side.exec('PRAGMA wal_checkpoint(TRUNCATE)');
		} catch {
			/* 无 WAL / 无未提交页 */
		}
		side.exec(`VACUUM INTO '${target.replace(/'/g, "''")}'`);
	} finally {
		side.close();
	}
	state.snaps.set(seq, { file: target, fed: state.fed, fedOf: new Map(state.fedOf) });
	for (const [old, other] of [...state.snaps]) {
		if (old <= seq - 2) {
			fs.rmSync(other.file, { force: true });
			state.snaps.delete(old);
		}
	}
	return seq;
}

async function restore(snap) {
	const entry = state.snaps.get(snap);
	if (entry === undefined) throw new Error(`没有快照 ${snap}`);
	if (!fs.existsSync(entry.file)) throw new Error(`快照 ${snap} 的文件已经没了`);
	/* 固定目标文件名：每次 rewind 后复用同一路径，不按快照号新建（否则 95 题会
	 * 留下 95 个 ~18 MB 的库文件）。旧实例已 dispose 后再替换，Windows 上关闭句柄
	 * 偶有延迟，保留重试。 */
	const target = path.join(state.workDir, 'work-live.db');
	state.loom?.dispose?.();
	state.loom = null;
	for (let attempt = 0; attempt < 20; attempt += 1) {
		try {
			fs.rmSync(target, { force: true });
			break;
		} catch (error) {
			if (error?.code !== 'EBUSY' && error?.code !== 'EPERM') throw error;
			await new Promise((resolve) => setTimeout(resolve, 50));
		}
	}
	fs.copyFileSync(entry.file, target);
	for (const suffix of ['-wal', '-shm']) {
		try {
			if (fs.existsSync(target + suffix)) fs.unlinkSync(target + suffix);
		} catch {
			/* 清理旧侧车文件失败不掩盖主流程；正常关闭后不应存在 */
		}
	}
	state.dbPath = target;
	state.fedOf = new Map(entry.fedOf);
	state.fed = entry.fed;
	startOldLoom(Object.fromEntries(state.fedOf));
	for (const [seq, other] of [...state.snaps]) {
		if (seq > snap) {
			fs.rmSync(other.file, { force: true });
			state.snaps.delete(seq);
		}
	}
	state.lastToken = state.fed;
	state.dirty = false;
}

function compileOptions(raw) {
	const opts = raw ?? {};
	const out = {};
	if (opts.maxPromptTokens !== undefined) out.maxPromptTokens = Number(opts.maxPromptTokens);
	if (opts.includeRecent !== undefined) out.includeRecent = Boolean(opts.includeRecent);
	if (opts.recentLimit !== undefined) out.recentLimit = Number(opts.recentLimit);
	if (opts.limitPerChannel !== undefined) out.limitPerChannel = Number(opts.limitPerChannel);
	if (opts.timeZone !== undefined) out.timeZone = String(opts.timeZone);
	return out;
}

const ops = {
	async open(msg) {
		await loadModules();
		const workDir = msg.workDir ? path.resolve(msg.workDir) : fs.mkdtempSync(path.join(os.tmpdir(), 'p2c-'));
		state.ownsWorkDir = !msg.workDir;
		fs.mkdirSync(workDir, { recursive: true });
		const dbPath = msg.db ? path.resolve(msg.db) : path.join(workDir, 'memory.db');
		fs.mkdirSync(path.dirname(dbPath), { recursive: true });
		state.workDir = workDir;
		state.dbPath = dbPath;
		state.sid = String(msg.sid ?? 'bench');
		state.subject = String(msg.subject ?? 'master');
		state.config = msg.config ?? {};
		state.snaps.clear();
		state.snapSeq = 0;
		state.lastToken = null;
		state.dirty = true;
		seedFromDb();
		state.fed = [...state.fedOf.values()].reduce((sum, n) => sum + n, 0);
		startOldLoom(Object.fromEntries(state.fedOf));
		trace('open', { workDir, dbPath, fed: state.fed, sid: state.sid, subject: state.subject });
		return { db: dbPath, dir: workDir, fed: state.fed };
	},

	async turn(msg) {
		if (!state.loom) throw new Error('turn before open');
		const n = Number(msg.turn);
		if (!Number.isInteger(n) || n !== state.fed + 1) {
			throw new Error(`turn 编号不连续：评测给 ${msg.turn}，本地已灌 ${state.fed}`);
		}
		const at = Number(msg.at);
		if (!Number.isFinite(at)) throw new Error(`turn.time 非法：${msg.at}`);
		clock = at;
		await state.loom.turn(state.sid, String(msg.user ?? ''), String(msg.assistant ?? ''), { at });
		state.fed += 1;
		state.fedOf.set(state.sid, (state.fedOf.get(state.sid) ?? 0) + 1);
		state.dirty = true;
		return { turn: n, fed: state.fed };
	},

	async compile(msg) {
		await loadModules();
		const now = Number(msg.now);
		if (!Number.isFinite(now)) throw new Error(`now 非法：${msg.now}`);
		clock = now;
		const options = compileOptions(msg.options);
		const maxPromptTokens = options.maxPromptTokens ?? 2000;
		const cfg = nextMod.LoomConfig({
			storage: { mode: 'sqlite-readonly', path: state.dbPath },
			memoryContext: {
				...(options.includeRecent !== undefined ? { includeRecent: options.includeRecent } : {}),
				...(options.recentLimit !== undefined ? { recentLimit: options.recentLimit } : {}),
				...(options.limitPerChannel !== undefined ? { limitPerChannel: options.limitPerChannel } : {}),
				...(options.timeZone !== undefined ? { timeZone: options.timeZone } : {}),
				maxPromptTokens
			}
		});
		const next = nextMod.createLoomNext(cfg, { logger: nextMod.silentLogger });
		try {
			const scope = authMod.contextAuthorizer().resolve({
				subject: state.subject,
				sessionId: state.sid,
				isMaster: false,
				source: 'bench:p2c'
			});
			const r = await next.services.memoryContext.compile({
				scope,
				sessionId: state.sid,
				query: String(msg.query ?? ''),
				now
			});
			state.compiles += 1;
			trace('compile', { tokens: r.tokens, used: r.usedTurns.length, degraded: r.degraded.length });
			return {
				text: r.text,
				tokens: r.tokens,
				usedTurns: [...r.usedTurns],
				meta: {
					chars: r.text.length,
					tokens: r.tokens,
					selected: r.selected.map((s) => `${s.card.ref.layer}:${s.card.ref.id}`),
					covered: [...r.coveredNeedKeys],
					missing: [...r.missingNeedKeys],
					degraded: [...r.degraded],
					aggregate: Boolean(r.plan.aggregate),
					compiles: state.compiles
				}
			};
		} finally {
			await next.dispose();
		}
	},

	mark() {
		if (!state.dirty && state.lastToken !== null && state.snaps.size > 0) {
			const seq = Math.max(...state.snaps.keys());
			return { token: state.lastToken, snap: seq };
		}
		const seq = snapshot();
		state.lastToken = state.fed;
		state.dirty = false;
		return { token: state.fed, snap: seq };
	},

	async rewind(msg) {
		clock = Date.now();
		await restore(Number(msg.snap));
		return { token: state.fed };
	},

	close() {
		try {
			state.loom?.dispose?.();
		} catch {
			/* ignore */
		}
		state.loom = null;
		const dir = state.ownsWorkDir ? state.workDir : '';
		state.workDir = '';
		setTimeout(() => {
			if (dir) cleanupTaskDir(dir);
			process.exit(0);
		}, 5);
		return { closed: true };
	}
};

let chain = Promise.resolve();
const rl = readline.createInterface({ input: process.stdin, crlfDelay: Infinity });
rl.on('line', (line) => {
	const text = line.trim();
	if (text === '') return;
	chain = chain.then(async () => {
		let msg;
		try {
			msg = JSON.parse(text);
		} catch (error) {
			stdout({ ok: false, error: `bad json: ${String(error).slice(0, 200)}` });
			return;
		}
		const op = ops[msg.op];
		if (typeof op !== 'function') {
			stdout({ id: msg.id, ok: false, error: `unknown op ${msg.op}` });
			return;
		}
		try {
			const out = await op(msg);
			stdout({ id: msg.id, ok: true, ...out });
		} catch (error) {
			stdout({
				id: msg.id,
				ok: false,
				error: `${error?.name ?? 'Error'}: ${String(error?.message ?? error).slice(0, 400)}`
			});
		}
	});
});
rl.on('close', () => {
	chain = chain.then(() => {
		try {
			state.loom?.dispose?.();
		} catch {
			/* ignore */
		}
		if (state.ownsWorkDir && state.workDir) cleanupTaskDir(state.workDir);
		process.exit(0);
	});
});
