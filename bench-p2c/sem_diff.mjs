#!/usr/bin/env node
/**
 * 语义通道全量 dev 探针与基线的逐行对比（只读两份 main-dev-retrieval.jsonl）。
 *
 * 用法: node bench-p2c/sem_diff.mjs <base-dir> <sem-dir>
 */
import fs from 'node:fs';
import path from 'node:path';

const baseDir = path.resolve(process.argv[2] ?? 'bench-p2c/out/valve-probe-base');
const semDir = path.resolve(process.argv[3] ?? 'bench-p2c/out/sem-full-01');
const load = (dir) =>
	fs
		.readFileSync(path.join(dir, 'main-dev-retrieval.jsonl'), 'utf8')
		.trim()
		.split('\n')
		.map((line) => JSON.parse(line));
const base = load(baseDir);
const sem = load(semDir);
const baseById = new Map(base.map((row) => [row.id, row]));
const semById = new Map(sem.map((row) => [row.id, row]));

const pct = (x, n) => (n ? Math.round((1000 * x) / n) / 10 : null);
const quantile = (xs, q) => {
	if (!xs.length) return null;
	const s = [...xs].sort((a, b) => a - b);
	return s[Math.min(s.length - 1, Math.max(0, Math.round(q * (s.length - 1))))];
};

const changes = [];
const byType = new Map();
let gainedAny = 0;
let lostAny = 0;
let gainedAll = 0;
let lostAll = 0;
let tokUp = 0;
let tokDown = 0;
let tokSame = 0;
let lostLeak = 0;
let semDegraded = 0;
let selectedChanged = 0;
let refsAdded = 0;
let refsRemoved = 0;
const tokDeltas = [];
const semSelectedCounts = [];
const semTraceCounts = [];
const compileMs = [];
const compileMsByPersona = new Map();
const rowsWithSemanticSelected = [];

for (const row of base) {
	const other = semById.get(row.id);
	if (!other) continue;
	const type = row.probe_type ?? 'legacy';
	const bucket = byType.get(type) ?? { n: 0, baseAny: 0, semAny: 0, baseAll: 0, semAll: 0, gainedAny: 0, lostAny: 0 };
	bucket.n += 1;
	if (row.evidence_turns.length > 0) {
		if (row.evidence_hit_any) bucket.baseAny += 1;
		if (other.evidence_hit_any) bucket.semAny += 1;
		if (row.evidence_hit_all) bucket.baseAll += 1;
		if (other.evidence_hit_all) bucket.semAll += 1;
	}
	if (!row.evidence_hit_any && other.evidence_hit_any) {
		gainedAny += 1;
		bucket.gainedAny += 1;
	}
	if (row.evidence_hit_any && !other.evidence_hit_any) {
		lostAny += 1;
		bucket.lostAny += 1;
	}
	if (!row.evidence_hit_all && other.evidence_hit_all) gainedAll += 1;
	if (row.evidence_hit_all && !other.evidence_hit_all) lostAll += 1;
	byType.set(type, bucket);
	if (other.leak_turns.length > 0) lostLeak += 1;
	if (other.degraded.length > 0) semDegraded += 1;
	const delta = other.tokens - row.tokens;
	tokDeltas.push(delta);
	if (delta > 0) tokUp += 1;
	else if (delta < 0) tokDown += 1;
	else tokSame += 1;
	const baseRefs = new Set(row.selected_refs);
	const semRefs = new Set(other.selected_refs);
	for (const ref of semRefs) if (!baseRefs.has(ref)) refsAdded += 1;
	for (const ref of baseRefs) if (!semRefs.has(ref)) refsRemoved += 1;
	if (JSON.stringify(row.selected_refs) !== JSON.stringify(other.selected_refs)) selectedChanged += 1;
	semSelectedCounts.push(other.semantic_selected ?? 0);
	semTraceCounts.push(other.semantic_trace ?? 0);
	if ((other.semantic_selected ?? 0) > 0) rowsWithSemanticSelected.push(row.id);
	if (typeof other.compile_ms === 'number') {
		compileMs.push(other.compile_ms);
		const arr = compileMsByPersona.get(row.persona) ?? [];
		arr.push(other.compile_ms);
		compileMsByPersona.set(row.persona, arr);
	}
	if (row.evidence_hit_any !== other.evidence_hit_any || row.evidence_hit_all !== other.evidence_hit_all || delta !== 0) {
		changes.push({
			id: row.id,
			persona: row.persona,
			type,
			baseAny: row.evidence_hit_any,
			semAny: other.evidence_hit_any,
			baseAll: row.evidence_hit_all,
			semAll: other.evidence_hit_all,
			baseHit: row.evidence_hits,
			semHit: other.evidence_hits,
			deltaTokens: delta,
			semSelected: other.semantic_selected ?? 0,
			semSelectedRefs: other.semantic_selected_refs ?? [],
			baseRefs: row.selected_refs,
			semRefs: other.selected_refs
		});
	}
}

const out = {
	base: baseDir,
	sem: semDir,
	rows: base.length,
	any: { base: pct(base.filter((r) => r.evidence_hit_any).length, base.filter((r) => r.evidence_turns.length > 0).length), sem: pct(sem.filter((r) => r.evidence_hit_any).length, sem.filter((r) => r.evidence_turns.length > 0).length), gained: gainedAny, lost: lostAny },
	all: { base: pct(base.filter((r) => r.evidence_hit_all).length, base.filter((r) => r.evidence_turns.length > 0).length), sem: pct(sem.filter((r) => r.evidence_hit_all).length, sem.filter((r) => r.evidence_turns.length > 0).length), gained: gainedAll, lost: lostAll },
	by_type: Object.fromEntries(
		[...byType.entries()].map(([type, b]) => [
			type,
			{
				n: b.n,
				any: [pct(b.baseAny, b.n), pct(b.semAny, b.n)],
				all: [pct(b.baseAll, b.n), pct(b.semAll, b.n)],
				gained_any: b.gainedAny,
				lost_any: b.lostAny
			}
		])
	),
	tokens: {
		base: { median: quantile(base.map((r) => r.tokens), 0.5), p95: quantile(base.map((r) => r.tokens), 0.95), max: Math.max(...base.map((r) => r.tokens)) },
		sem: { median: quantile(sem.map((r) => r.tokens), 0.5), p95: quantile(sem.map((r) => r.tokens), 0.95), max: Math.max(...sem.map((r) => r.tokens)) },
		delta: { up: tokUp, down: tokDown, same: tokSame, median: quantile(tokDeltas, 0.5), p95: quantile(tokDeltas, 0.95), max: Math.max(...tokDeltas), min: Math.min(...tokDeltas) }
	},
	leak_items: sem.filter((r) => r.leak_turns.length > 0).length,
	degraded_items: sem.filter((r) => r.degraded.length > 0).length,
	selected: { changed_rows: selectedChanged, refs_added: refsAdded, refs_removed: refsRemoved },
	semantic: {
		rows_with_selected: rowsWithSemanticSelected.length,
		selected_total: semSelectedCounts.reduce((a, b) => a + b, 0),
		selected_per_row_max: Math.max(...semSelectedCounts),
		trace_total: semTraceCounts.reduce((a, b) => a + b, 0),
		trace_per_row_min: Math.min(...semTraceCounts),
		trace_per_row_max: Math.max(...semTraceCounts)
	},
	compile_ms: {
		mean: Math.round((10 * compileMs.reduce((a, b) => a + b, 0)) / compileMs.length) / 10,
		median: quantile(compileMs, 0.5),
		p95: quantile(compileMs, 0.95),
		max: Math.max(...compileMs),
		by_persona: Object.fromEntries(
			[...compileMsByPersona.entries()].map(([persona, arr]) => [
				persona,
				{ n: arr.length, mean: Math.round((10 * arr.reduce((a, b) => a + b, 0)) / arr.length) / 10, median: quantile(arr, 0.5), p95: quantile(arr, 0.95), max: Math.max(...arr) }
			])
		)
	},
	changed_any_rows: changes.filter((c) => c.baseAny !== c.semAny),
	token_movers: changes.filter((c) => c.deltaTokens !== 0).sort((a, b) => Math.abs(b.deltaTokens) - Math.abs(a.deltaTokens)).slice(0, 12),
	elapsed_s: { base: JSON.parse(fs.readFileSync(path.join(baseDir, 'summary.json'), 'utf8')).elapsed_s, sem: JSON.parse(fs.readFileSync(path.join(semDir, 'summary.json'), 'utf8')).elapsed_s }
};
console.log(JSON.stringify(out, null, 1));
