#!/usr/bin/env node
/**
 * Bench 2.2 · 主榜 dev 离线检索面探针（Node 进程内，无 Python 桥开销；不调任何模型）。
 *
 * 与 `bench-p2c/offline_probe.py`（主榜部分）同口径：
 *   - 写入：新实现 `ingestTurn`（v13 新库，`storage.mode=sqlite-rw`）；
 *   - 读取：新阀门 `services.memoryContext.compile`；
 *   - 命中：答案键 `evidence_turns` ∩ `usedTurns`（any / all）；泄漏：usedTurns > cutoff。
 *
 * 用法:
 *   node bench-p2c/valve_probe.mjs --release <dataset> --out <outdir> [--personas M01,M02]
 *        [--limit N] [--trace] [--tag name]
 */
import fs from 'node:fs';
import path from 'node:path';
import { pathToFileURL } from 'node:url';
import { DatabaseSync } from 'node:sqlite';

const HERE = import.meta.dirname;
const WORKSPACE = path.resolve(HERE, '..');
const argOf = (name, fallback) => {
	const i = process.argv.indexOf(`--${name}`);
	return i === -1 ? fallback : process.argv[i + 1];
};
const hasFlag = (name) => process.argv.includes(`--${name}`);

const RELEASE = path.resolve(String(argOf('release', 'C:/Users/shaoz/Desktop/dsh-memory-loom-work/cmb-2.2/benchmark-2.2/dataset')));
const OUT = path.resolve(String(argOf('out', path.join(WORKSPACE, 'bench-p2c', 'out', 'valve-probe'))));
const NEXT_INDEX = path.resolve(
	String(argOf('next', process.env.VALVE_NEXT_INDEX || path.join(WORKSPACE, '_pkg-build', 'p0a1', 'next-src-6d11c44', 'dist', 'index.js')))
);
const PERSONAS = String(argOf('personas', 'M01,M02')).split(',').filter(Boolean);
const LIMIT = Number(argOf('limit', '0')) || 0;
/* 可选：只跑指定题号（调试负向/增益样本，配合 --trace 用；不传则跑全量）。 */
const ONLY_IDS = String(argOf('ids', '')).split(',').filter(Boolean);
const TRACE = hasFlag('trace');
const REPLACE = hasFlag('replace');
const SEMANTIC = hasFlag('semantic');
const semNum = (name) => {
	const raw = argOf(name, '');
	if (raw === '' || raw == null) return null;
	const value = Number(raw);
	return Number.isFinite(value) ? value : null;
};
const semCfg = SEMANTIC
	? {
			mode: 'local',
			...(semNum('sem-k') !== null ? { maxHits: semNum('sem-k') } : {}),
			...(semNum('sem-min') !== null ? { minSimilarity: semNum('sem-min') } : {}),
			...(semNum('sem-weight') !== null ? { strengthWeight: semNum('sem-weight') } : {}),
			...(semNum('sem-maxdocs') !== null ? { maxDocs: semNum('sem-maxdocs') } : {})
		}
	: {};
const TMP = path.resolve(String(argOf('tmp', path.join(WORKSPACE, '_pkg-build', 'valve-probe-tmp'))));

const jl = (file) =>
	fs
		.readFileSync(file, 'utf8')
		.trim()
		.split('\n')
		.filter((l) => l.trim())
		.map((l) => JSON.parse(l));

const next = await import(pathToFileURL(NEXT_INDEX).href);
const auth = await import(pathToFileURL(path.join(path.dirname(NEXT_INDEX), 'application', 'ports', 'authorizer.js')).href);
const clockMod = await import(pathToFileURL(path.join(path.dirname(NEXT_INDEX), 'application', 'ports', 'clock.js')).href);
const auditMod = await import(
	pathToFileURL(path.join(path.dirname(NEXT_INDEX), 'infrastructure', 'logging', 'in-memory-audit.js')).href
);

const exam = jl(path.join(RELEASE, 'exam-inputs.jsonl'));
const keys = new Map(jl(path.join(RELEASE, 'review-only', 'answer-key.jsonl')).map((k) => [k.id, k]));
const manifest = JSON.parse(fs.readFileSync(path.join(RELEASE, 'manifest.json'), 'utf8'));
const history = (persona) => {
	const info = manifest.personas[persona];
	return jl(path.join(RELEASE, info.history_file));
};

const realNow = Date.now;
let clock = realNow();
Date.now = () => clock;

const SID = 'bench';
const sessionId = next.toSessionId(SID);
fs.mkdirSync(OUT, { recursive: true });
fs.mkdirSync(TMP, { recursive: true });

function dist(xs, q) {
	if (!xs.length) return null;
	const s = [...xs].sort((a, b) => a - b);
	return s[Math.min(s.length - 1, Math.max(0, Math.round(q * (s.length - 1))))];
}
function pct(x, n) {
	return n ? Math.round((1000 * x) / n) / 10 : null;
}

const rows = [];
const startedAt = realNow();

for (const persona of PERSONAS) {
	const mine = exam
		.filter((e) => {
			const k = keys.get(e.id);
			return k && k.split === 'dev' && k.kind === 'main' && k.persona === persona;
		})
		.sort((a, b) => a.cutoff_turn - b.cutoff_turn || (a.id < b.id ? -1 : 1));
	const slice = (LIMIT > 0 ? mine.slice(0, LIMIT) : mine).filter(
		(e) => ONLY_IDS.length === 0 || ONLY_IDS.includes(e.id)
	);
	if (slice.length === 0) continue;
	const turns = history(persona);
	const dbPath = path.join(TMP, `${persona}.db`);
	for (const suffix of ['', '-wal', '-shm']) fs.rmSync(dbPath + suffix, { force: true });
	const cfg = next.LoomConfig({
		storage: { mode: 'sqlite-rw', path: dbPath },
		...(SEMANTIC ? { embedding: semCfg } : {}),
		memoryContext: { maxPromptTokens: 2000, ...(REPLACE ? { admissionReplace: true } : {}) }
	});
	const loom = next.createLoomNext(cfg, { logger: next.silentLogger });
	const audit = new auditMod.InMemoryAudit();
	const scope = auth.contextAuthorizer().resolve({ subject: 'master', sessionId: SID, isMaster: false, source: 'bench:probe' });
	let cursor = 0;
	let done = 0;
	const t0 = realNow();
	const ingestOne = async (t) => {
		const at = Date.parse(t['逻辑时间']);
		clock = at;
		await next.ingestTurn(
			{ writer: loom.services.memoryWriter, audit, clock: clockMod.fixedClock(at) },
			{
				scope,
				sessionId,
				exchange: {
					turn: Number(t['轮次']),
					at,
					user: String(t['用户消息'] ?? ''),
					assistant: String(t['助手回复'] ?? ''),
					timeZone: 'Asia/Shanghai'
				}
			}
		);
	};
	try {
		for (const e of slice) {
			const cut = Number(e.cutoff_turn);
			for (; cursor < turns.length && Number(turns[cursor]['轮次']) <= cut; cursor += 1) {
				await ingestOne(turns[cursor]);
			}
			const k = keys.get(e.id);
			clock = Math.max(clock, Date.parse(e.now));
			const compileStarted = realNow();
			const r = await loom.services.memoryContext.compile({
				scope,
				sessionId,
				query: String(e.question),
				now: Date.parse(e.now)
			});
			const compileMs = realNow() - compileStarted;
			const ev = (k.evidence_turns || []).map(Number).filter((n) => Number.isFinite(n));
			const evSet = new Set(ev);
			const used = [...new Set(r.usedTurns.map(Number))].sort((a, b) => a - b);
			const usedSet = new Set(used);
			const hit = ev.filter((t) => usedSet.has(t));
			const row = {
				id: e.id,
				persona,
				cutoff_turn: cut,
				now: e.now,
				probe_type: k.probe_type ?? null,
				kind: k.kind ?? 'main',
				question: e.question,
				tokens: r.tokens,
				chars: r.text.length,
				used_count: used.length,
				used_turns: used,
				evidence_turns: ev,
				evidence_hits: hit,
				evidence_hit_any: hit.length > 0,
				evidence_hit_all: ev.length > 0 && hit.length === evSet.size,
				degraded: [...r.degraded],
				selected: r.selected.length,
				selected_refs: r.selected.map((s) => `${s.card.ref.layer}:${s.card.ref.id}`),
				missing: r.missingNeedKeys.length,
				covered: r.coveredNeedKeys.length,
				aggregate: Boolean(r.plan.aggregate),
				leak_turns: used.filter((t) => t > cut),
				recent_turns: r.recentTurns.map((t) => t.turn),
				compile_ms: compileMs,
				semantic_selected: r.selected.filter((s) => (s.channels || []).includes('semantic')).length,
				semantic_selected_refs: r.selected
					.filter((s) => (s.channels || []).includes('semantic'))
					.map((s) => `${s.card.ref.layer}:${s.card.ref.id}`),
				semantic_trace: r.trace.filter((t) => (t.channels || []).includes('semantic')).length
			};
			{
				const traceByRef = new Map();
				for (const t of r.trace) traceByRef.set(`${t.ref.layer}:${t.ref.id}`, t);
				const reps = r.replacements || [];
				const rejectReasons = {};
				let admitted = 0;
				for (const rep of reps) {
					if (rep.admitted) admitted += 1;
					if (rep.decision === 'reject') {
						for (const reason of rep.rejectedBy || ['unknown']) {
							rejectReasons[reason] = (rejectReasons[reason] || 0) + 1;
						}
					}
				}
				const acceptedPairs = reps
					.filter((rep) => rep.decision === 'accept_replace' && rep.replacement)
					.map((rep) => {
						const cRef = `${rep.candidate.layer}:${rep.candidate.id}`;
						const iRef = `${rep.replacement.layer}:${rep.replacement.id}`;
						const c = traceByRef.get(cRef);
						const i = traceByRef.get(iRef);
						return {
							candidate: cRef,
							incumbent: iRef,
							candidate_reason: rep.candidateReason,
							incumbent_reason: rep.replacementReason,
							candidate_tokens: rep.candidateTokens,
							incumbent_tokens: rep.replacementTokens,
							candidate_obligations: rep.candidateObligations,
							incumbent_obligations: rep.replacementObligations,
							candidate_turns: c?.sourceTurns ?? [],
							incumbent_turns: i?.sourceTurns ?? []
						};
					});
				row.replacements = {
					candidates: reps.length,
					admitted,
					accepted: acceptedPairs.length,
					reject_reasons: rejectReasons,
					accepted_pairs: acceptedPairs
				};
			}
			if (TRACE) {
				row.trace = r.trace.map((t) => ({
					ref: `${t.ref.layer}:${t.ref.id}`,
					clusterKey: t.clusterKey,
					decision: t.decision,
					reason: t.reason,
					...(t.tokens !== undefined ? { tokens: t.tokens } : {}),
					...(t.score !== undefined ? { score: t.score } : {}),
					...(t.channels !== undefined ? { channels: [...t.channels] } : {}),
					...(t.sourceTurns !== undefined ? { sourceTurns: [...t.sourceTurns] } : {})
				}));
			}
			rows.push(row);
			done += 1;
			if (done % 100 === 0) {
				process.stdout.write(`${persona} ${done}/${slice.length} ${((realNow() - t0) / 1000).toFixed(1)}s\n`);
			}
		}
	} finally {
		try {
			await loom.dispose();
		} catch {
			/* ignore */
		}
	}
	process.stdout.write(`${persona} 完成 ${done} 题（turns ${cursor}/${turns.length}，${((realNow() - t0) / 1000).toFixed(1)}s）\n`);
}

Date.now = realNow;
rows.sort((a, b) => (a.persona < b.persona ? -1 : a.persona > b.persona ? 1 : 0) || a.cutoff_turn - b.cutoff_turn || (a.id < b.id ? -1 : 1));

const withEv = rows.filter((r) => r.evidence_turns.length > 0);
const tokens = rows.map((r) => r.tokens);
const byType = {};
for (const r of rows) {
	const b = (byType[r.probe_type] ??= { n: 0, with_evidence: 0, hit_any: 0, hit_all: 0, tokens: [] });
	b.n += 1;
	b.tokens.push(r.tokens);
	if (r.evidence_turns.length > 0) {
		b.with_evidence += 1;
		if (r.evidence_hit_any) b.hit_any += 1;
		if (r.evidence_hit_all) b.hit_all += 1;
	}
}
const summary = {
	generated_at: new Date().toISOString(),
	next_index: NEXT_INDEX,
	mode: 'offline-retrieval-only (in-process Node probe; no model calls)',
	main_dev: {
		n_items: rows.length,
		n_with_evidence: withEv.length,
		evidence_hit_any_pct: pct(withEv.filter((r) => r.evidence_hit_any).length, withEv.length),
		evidence_hit_all_pct: pct(withEv.filter((r) => r.evidence_hit_all).length, withEv.length),
		hit_any_n: withEv.filter((r) => r.evidence_hit_any).length,
		hit_all_n: withEv.filter((r) => r.evidence_hit_all).length,
		tokens: { median: dist(tokens, 0.5), p95: dist(tokens, 0.95), max: Math.max(...tokens), mean: Math.round((10 * tokens.reduce((a, b) => a + b, 0)) / tokens.length) / 10 },
		degraded_items: rows.filter((r) => r.degraded.length > 0).length,
		leak_items: rows.filter((r) => r.leak_turns.length > 0).length,
		by_probe_type: Object.fromEntries(
			Object.entries(byType)
				.sort((a, b) => b[1].n - a[1].n || String(a[0]).localeCompare(String(b[0])))
				.map(([k, b]) => [
					k,
					{
						n: b.n,
						with_evidence: b.with_evidence,
						evidence_hit_any_pct: pct(b.hit_any, b.with_evidence),
						evidence_hit_all_pct: pct(b.hit_all, b.with_evidence),
						tokens_median: dist(b.tokens, 0.5),
						tokens_p95: dist(b.tokens, 0.95)
					}
				])
		)
	},
	elapsed_s: Math.round((realNow() - startedAt) / 100) / 10
};
fs.writeFileSync(path.join(OUT, 'main-dev-retrieval.jsonl'), rows.map((r) => JSON.stringify(r)).join('\n') + '\n', 'utf8');
fs.writeFileSync(path.join(OUT, 'summary.json'), JSON.stringify(summary, null, 1), 'utf8');
process.stdout.write(
	`done ${rows.length} rows (with_ev ${withEv.length}) any=${summary.main_dev.evidence_hit_any_pct}% (${summary.main_dev.hit_any_n}) all=${summary.main_dev.evidence_hit_all_pct}% (${summary.main_dev.hit_all_n}) tokens med/p95/max ${summary.main_dev.tokens.median}/${summary.main_dev.tokens.p95}/${summary.main_dev.tokens.max} leak=${summary.main_dev.leak_items} degraded=${summary.main_dev.degraded_items} ${summary.elapsed_s}s\n`
);
