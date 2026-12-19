#!/usr/bin/env node
/**
 * Benchmark 2.2 · P3-B 阶段 B 常驻桥（`loom-stageb` 系统）。
 *
 * 与阶段 A（`valve_bridge.mjs`：旧引擎写 + 新阀门读）的差异：
 *   - **写入与读取都用新源码**：`turn` 调新用例 `ingestTurn`（`createLoomNext`
 *     `storage.mode=sqlite-rw`，v13 新 schema：规则抽取 / l0_due / facts/events /
 *     `due_precision` 同写同更新）；
 *   - `compile` 仍用 `createLoomNext` 只读打开同一份 v13 库，调
 *     `services.memoryContext.compile`，返回与阶段 A 完全相同的 `{text,tokens,usedTurns,meta}`；
 *   - 协议与 `valve_bridge.mjs` 一致（open/turn/compile/mark/rewind/close），
 *     `valve_system.py` 只需用 `P2C_BRIDGE` 指向本文件即可切换。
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

const NEXT_INDEX = resolveEnvPath(
	'P3B_NEXT_INDEX',
	path.join(WORKSPACE, '_pkg-build', 'p0a1', 'next-src-6d11c44', 'dist', 'index.js')
);
const NEXT_AUTHORIZER = path.join(path.dirname(NEXT_INDEX), 'application', 'ports', 'authorizer.js');
const NEXT_CLOCK = path.join(path.dirname(NEXT_INDEX), 'application', 'ports', 'clock.js');
const NEXT_AUDIT = path.join(path.dirname(NEXT_INDEX), 'infrastructure', 'logging', 'in-memory-audit.js');

const stdout = (obj) => process.stdout.write(`${JSON.stringify(obj)}\n`);
const toStderr = (...args) => process.stderr.write(`${args.map(String).join(' ')}\n`);
for (const key of ['log', 'info', 'warn', 'error', 'debug', 'trace']) console[key] = toStderr;

const realNow = Date.now;
let clock = realNow();
Date.now = () => clock;

const TRACE = process.env.P2C_TRACE === '1';
const trace = (...args) => {
	if (TRACE) toStderr('[p3b]', ...args);
};

let mods = null;
async function loadModules() {
	if (mods !== null) return mods;
	mods = {
		next: await import(pathToFileURL(NEXT_INDEX).href),
		auth: await import(pathToFileURL(NEXT_AUTHORIZER).href),
		clock: await import(pathToFileURL(NEXT_CLOCK).href),
		audit: await import(pathToFileURL(NEXT_AUDIT).href)
	};
	return mods;
}

const state = {
	workDir: '',
	dbPath: '',
	sid: 'bench',
	subject: 'master',
	loom: null,
	tenantAudit: null,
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

async function startLoom() {
	const { next } = await loadModules();
	const config = next.LoomConfig({
		storage: { mode: 'sqlite-rw', path: state.dbPath },
		memoryContext: { maxPromptTokens: 2000 }
	});
	state.loom = next.createLoomNext(config, { logger: next.silentLogger });
	state.tenantAudit = new mods.audit.InMemoryAudit();
}

function scopeFor(sessionId) {
	return mods.auth.contextAuthorizer().resolve({
		subject: state.subject,
		sessionId,
		isMaster: false,
		source: 'bench:p3b'
	});
}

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
	const target = path.join(state.workDir, 'work-live.db');
	await state.loom?.dispose?.();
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
			/* 清理旧侧车文件失败不掩盖主流程 */
		}
	}
	state.dbPath = target;
	state.fedOf = new Map(entry.fedOf);
	state.fed = entry.fed;
	await startLoom();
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
		const workDir = msg.workDir ? path.resolve(msg.workDir) : fs.mkdtempSync(path.join(os.tmpdir(), 'p3b-'));
		state.ownsWorkDir = !msg.workDir;
		fs.mkdirSync(workDir, { recursive: true });
		const dbPath = msg.db ? path.resolve(msg.db) : path.join(workDir, 'memory.db');
		fs.mkdirSync(path.dirname(dbPath), { recursive: true });
		state.workDir = workDir;
		state.dbPath = dbPath;
		state.sid = String(msg.sid ?? 'bench');
		state.subject = String(msg.subject ?? 'master');
		state.snaps.clear();
		state.snapSeq = 0;
		state.lastToken = null;
		state.dirty = true;
		seedFromDb();
		state.fed = [...state.fedOf.values()].reduce((sum, n) => sum + n, 0);
		await startLoom();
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
		const scope = scopeFor(state.sid);
		await mods.next.ingestTurn(
			{ writer: state.loom.services.memoryWriter, audit: state.tenantAudit, clock: mods.clock.fixedClock(at) },
			{
				scope,
				sessionId: state.sid,
				exchange: {
					turn: n,
					at,
					user: String(msg.user ?? ''),
					assistant: String(msg.assistant ?? ''),
					timeZone: 'Asia/Shanghai'
				}
			}
		);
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
		const cfg = mods.next.LoomConfig({
			storage: { mode: 'sqlite-readonly', path: state.dbPath },
			memoryContext: {
				...(options.includeRecent !== undefined ? { includeRecent: options.includeRecent } : {}),
				...(options.recentLimit !== undefined ? { recentLimit: options.recentLimit } : {}),
				...(options.limitPerChannel !== undefined ? { limitPerChannel: options.limitPerChannel } : {}),
				...(options.timeZone !== undefined ? { timeZone: options.timeZone } : {}),
				maxPromptTokens
			}
		});
		const reader = mods.next.createLoomNext(cfg, { logger: mods.next.silentLogger });
		try {
			const scope = scopeFor(state.sid);
			const r = await reader.services.memoryContext.compile({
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
			await reader.dispose();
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
		clock = realNow();
		await restore(Number(msg.snap));
		return { token: state.fed };
	},

	async close() {
		try {
			await state.loom?.dispose?.();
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
	chain = chain.then(async () => {
		try {
			await state.loom?.dispose?.();
		} catch {
			/* ignore */
		}
		if (state.ownsWorkDir && state.workDir) cleanupTaskDir(state.workDir);
		process.exit(0);
	});
});
