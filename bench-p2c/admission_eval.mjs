#!/usr/bin/env node
/**
 * 方向 2b 影子替换离线评估（不调模型）。
 *
 * 输入：`valve_probe.mjs` 输出的目录（`--trace`，默认 `admissionReplace=false`）。
 * 输出：候选/准入/接受计数、按原因分布，以及把 `accept_replace` 一对一替换
 * 应用到 `used_turns` 后的命中变化：
 *   - 新增命中（pos）：new_evidence_hits > old_evidence_hits；
 *   - 负向样本（neg）：任何一行 gold 命中数减少（同时单列 hit_any/hit_all 丢失）。
 * 另核对与基线目录（如有）之间的影子零改动（tokens/used_turns/命中全同）。
 *
 * 用法:
 *   node bench-p2c/admission_eval.mjs --shadow bench-p2c/out/valve-probe-shadow \
 *        [--base bench-p2c/out/valve-probe-base] [--out bench-p2c/out/admission-eval.json]
 */
import fs from 'node:fs';
import path from 'node:path';

const argOf = (name, fallback) => {
	const i = process.argv.indexOf(`--${name}`);
	return i === -1 ? fallback : process.argv[i + 1];
};
const SHADOW_DIR = path.resolve(argOf('shadow', 'bench-p2c/out/valve-probe-shadow'));
const BASE_DIR = argOf('base', '') ? path.resolve(argOf('base', '')) : null;
const OUT_FILE = argOf('out', path.join(SHADOW_DIR, '..', 'admission-eval.json'));

const jsonl = (file) =>
	fs
		.readFileSync(file, 'utf8')
		.trim()
		.split('\n')
		.filter((l) => l.trim())
		.map((l) => JSON.parse(l));

const rows = jsonl(path.join(SHADOW_DIR, 'main-dev-retrieval.jsonl'));

const totals = {
	n_items: rows.length,
	n_with_evidence: 0,
	candidates: 0,
	admitted: 0,
	accepted: 0,
	reject_reasons: {},
	accepted_rows: 0,
	tokens_delta_on_accepted: 0
};
const positives = [];
const negatives = [];
const allAccepted = [];

function usedTurnSet(row) {
	const set = new Set();
	for (const t of row.trace) {
		if (t.decision !== 'selected') continue;
		for (const turn of t.sourceTurns || []) set.add(Number(turn));
	}
	for (const turn of row.recent_turns || []) set.add(Number(turn));
	return set;
}

for (const row of rows) {
	const rep = row.replacements || { candidates: 0, admitted: 0, accepted: 0, reject_reasons: {}, accepted_pairs: [] };
	totals.candidates += rep.candidates;
	totals.admitted += rep.admitted;
	totals.accepted += rep.accepted;
	for (const [reason, n] of Object.entries(rep.reject_reasons || {})) {
		totals.reject_reasons[reason] = (totals.reject_reasons[reason] || 0) + n;
	}
	const ev = (row.evidence_turns || []).map(Number);
	if (ev.length > 0) totals.n_with_evidence += 1;
	if (rep.accepted === 0) continue;
	totals.accepted_rows += 1;

	const oldSet = usedTurnSet(row);
	const oldHits = ev.filter((t) => oldSet.has(t));
	/* 精确重算：selected 各卡 turns 计数，减 incumbent、加 challenger，再并 recent。 */
	const turnCount = new Map();
	for (const t of row.trace) {
		if (t.decision !== 'selected') continue;
		for (const turn of t.sourceTurns || []) {
			const n = Number(turn);
			if (!Number.isFinite(n)) continue;
			turnCount.set(n, (turnCount.get(n) || 0) + 1);
		}
	}
	const pairs = rep.accepted_pairs || [];
	for (const pair of pairs) {
		for (const turn of pair.incumbent_turns || []) {
			const n = Number(turn);
			const next = (turnCount.get(n) || 0) - 1;
			if (next > 0) turnCount.set(n, next);
			else turnCount.delete(n);
		}
		for (const turn of pair.candidate_turns || []) {
			const n = Number(turn);
			if (Number.isFinite(n)) turnCount.set(n, (turnCount.get(n) || 0) + 1);
		}
	}
	const newSet = new Set([...turnCount.keys()]);
	for (const turn of row.recent_turns || []) newSet.add(Number(turn));
	const newHits = ev.filter((t) => newSet.has(t));

	const tokenDelta = pairs.reduce((sum, p) => sum + (p.candidate_tokens - p.incumbent_tokens), 0);
	totals.tokens_delta_on_accepted += tokenDelta;
	const record = {
		id: row.id,
		persona: row.persona,
		probe_type: row.probe_type,
		cutoff_turn: row.cutoff_turn,
		old_hits: oldHits,
		new_hits: newHits,
		pairs: pairs.map((p) => ({
			candidate: p.candidate,
			incumbent: p.incumbent,
			candidate_reason: p.candidate_reason,
			incumbent_reason: p.incumbent_reason,
			candidate_tokens: p.candidate_tokens,
			incumbent_tokens: p.incumbent_tokens,
			candidate_turns: p.candidate_turns,
			incumbent_turns: p.incumbent_turns,
			candidate_obligations: p.candidate_obligations,
			incumbent_obligations: p.incumbent_obligations
		})),
		old_hit_any: oldHits.length > 0,
		new_hit_any: newHits.length > 0,
		old_hit_all: ev.length > 0 && oldHits.length === ev.length,
		new_hit_all: ev.length > 0 && newHits.length === ev.length,
		token_delta: tokenDelta
	};
	if (newHits.length > oldHits.length) {
		positives.push(record);
		allAccepted.push(record);
	} else if (newHits.length < oldHits.length || (oldHits.length > 0 && newHits.length === 0)) {
		negatives.push(record);
		allAccepted.push(record);
	} else {
		allAccepted.push({ ...record, neutral: true });
	}
}

let shadowIdentical = null;
if (BASE_DIR) {
	const baseRows = jsonl(path.join(BASE_DIR, 'main-dev-retrieval.jsonl'));
	const baseById = new Map(baseRows.map((r) => [r.id, r]));
	let diffs = 0;
	const samples = [];
	for (const row of rows) {
		const base = baseById.get(row.id);
		if (!base) {
			diffs += 1;
			samples.push({ id: row.id, why: 'missing-in-base' });
			continue;
		}
		for (const key of ['tokens', 'used_turns', 'selected', 'evidence_hits', 'degraded', 'leak_turns', 'recent_turns']) {
			if (key === 'recent_turns' && base[key] === undefined) continue;
			if (JSON.stringify(base[key]) !== JSON.stringify(row[key])) {
				diffs += 1;
				if (samples.length < 10) samples.push({ id: row.id, key, base: base[key], now: row[key] });
			}
		}
	}
	shadowIdentical = { diffs, samples };
}

const report = {
	shadow_dir: SHADOW_DIR,
	base_dir: BASE_DIR,
	totals,
	shadow_identical_to_base: shadowIdentical,
	positives_n: positives.length,
	negatives_n: negatives.length,
	positives,
	negatives,
	accepted_all: allAccepted
};
fs.mkdirSync(path.dirname(OUT_FILE), { recursive: true });
fs.writeFileSync(OUT_FILE, JSON.stringify(report, null, 1), 'utf8');
console.log(JSON.stringify({ totals, shadow_identical_to_base: shadowIdentical, positives_n: positives.length, negatives_n: negatives.length }, null, 1));
for (const p of positives) console.log('POS', p.id, 'old', p.old_hits, 'new', p.new_hits, 'pairs', p.pairs.map((x) => `${x.candidate}->${x.incumbent}`).join(','));
for (const n of negatives) console.log('NEG', n.id, 'old', n.old_hits, 'new', n.new_hits, 'pairs', n.pairs.map((x) => `${x.candidate}->${x.incumbent}`).join(','));
