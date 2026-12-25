# 方向 0 归因 + 方向 2 准入证明书与受约束替换 · 2026-12-25

> 依据：负责人贴入的两篇分析（方向 0 故障归因、方向 1 可拒绝阀门决策影子、方向 2 准入证明书 + 受约束替换 2a/2b/2c、方向 3 只追加状态裁决核查；冻结项与验收口径见该分析），指令「**先分析，找出具体实现方法，再实现，做完后，然后用子代理跑一遍 714，看是否有进步**」；延续「每次做完记得上传 git」「不调真实模型 API（子代理/离线）」。
> 状态：**方向 0 完成；方向 2a/2b/2c 已实现并验证；方向 1 未单独实现（由 2b 覆盖且更保守）；方向 3 未单独做；714 由子代理复跑，持平 694/714（路径不经过阀门，属预期）。**
> 未改旧仓库、`snapshot/**`、`golden/**`；未调用任何真实模型 API；`R-09`（2100 硬顶）、`R-10`（风险门）、`R-08`（语义通道有条件重开）均未变。

---

## 0. 验收口径逐项对照（主验收：新增命中 > 0、负向样本 = 0）

| 验收项 | 要求 | 实测 | 结论 |
|---|---|---|---|
| 新增命中 | > 0 | **+3 行**：`M01-G190/s2`（3707）、`M01-G149/h`（3825）、`M02-G130/e`（4504）；主榜 any 326→**329/628（52.4%）**、all 159→**160/628（25.5%）** | ✅ |
| 负向样本 | = 0 | **0**（`gained 3 / lost []`；逐行 `evidence_hits` 差集无丢失） | ✅ |
| token 中位 / P95 | 不劣于 1967 / 1999 | **1964 / 1998**（max 2000，mean 1803.1→1796.6，≤2100 题数 0 超限） | ✅ |
| `leak` | 0 | **0/797** | ✅ |
| `degraded` | 0 | **0/797** | ✅ |
| 确定性 | 逐字节不变 | 同参数两次 `--personas M01 --limit 24 --replace` 输出 `main-dev-retrieval.jsonl` sha256 同为 `84297eb9…1839b`；证书/替换为纯函数（无时钟、无 IO），单测覆盖 | ✅ |
| 单测 | ≥340/340 | **344/344**（28 文件；原 340 + 新增 4 用例 = 344） | ✅ |
| 架构 | 0 违规 | **157 文件 / 625 边 / 0 违规** | ✅ |
| 行为快照 | 56/56 | **pass=56 allowed=0 fail=0**（含 `search-sequences.json` 11 例） | ✅ |
| 影子不改变线上输出 | 2b 只记录 | `shadow2` vs `base`：`selected/used_turns/evidence_hits/tokens/degraded/leak_turns` **diffs=0** | ✅ |
| 714 端到端 | 子代理复跑看进步 | 产物与 12-20 基线**逐字节相同**，**694/714 持平**；原因：714 生产路径 `promptSurface.memoryText → recallProductMemory` **不经过阀门**，本轮阀门改动不影响其输出 | ✅（持平，非退步） |

口径说明：本节数字均为 2.2 **dev 离线检索面**（主榜 797 题 / 分母 628 有答案键证据的题；不调答题/判分模型），不是官方 A/S。

---

## 1. 方向 0 · 故障归因（不改线上行为）

数据：`bench-p2c/out/valve-probe-base`（主榜 dev 797 题，`--trace` 前基线；分母 628）。

| 分类 | 题数 | 占有证据分母 | 判定 |
|---|---|---|---|
| hit（gold 证据进入 `used_turns`） | 228 | 36.3% | — |
| **valve_miss**（池内但有 gold 卡未被选中） | **27** | **4.3%**（池内 255 题中 **10.6%**） | 阀门内损失有限 |
| pool_miss（召回池内无 gold 证据） | 373 | 59.4% | 主矛盾在召回侧 |

- valve_miss 27 题的原因（`trace.reason`）：`budget` **19**、`below-threshold` **9**（一题可多因）。
- 决策闸门解读：按分析里的闸门「召回低 → 回词法 query 改写/字段权重；Valve Miss 高 → 进方向 1–2；Use Miss 高 → 停阀门改造」。实测召回缺口 59.4% 占绝对多数，但向量/语义融合、多查询+RRF、冗余惩罚、动态扩深、条件检索层等均被明确冻结（且多查询/冗余惩罚此前已证伪或暂缓），本轮不动召回；阀门内 10.6% 的池内损失用方向 2 做「只回收、不破坏」的局部非劣回收。
- 结果：方向 2c 启用后回收 **3 题**（池内 valve_miss 27→24，占池内 10.6%→9.4%；any 51.9%→52.4%）。方向 0 的归因用尽后，剩余主矛盾（pool_miss 59.4%）不在本轮冻结列表可解范围。

---

## 2. 方向 2 · 设计与实现

### 2a 准入证明书（不改 schema）

- 新文件 `src/application/context/admission.ts`：
  - `ADMISSION_CERT_SCHEMA = "loom.admission.v1"`；`POLARITY_GAP = "polarity:lexical-only"`。
  - 6 条布尔谓词（全部来自现有 `EvidenceCard`/`QueryPlan` 字段，确定性、无 IO）：

    | 谓词 | 判定 |
    |---|---|
    | `cue` | `plan.keywords` 为空时空真；否则 `hasCue(haystack, plan)`（问题关键词在卡片文本/主题词命中） |
    | `needFill` | `plan.needs` 中至少一条被 `cardSatisfiesNeed` 满足 |
    | `stateValid` | `certainty !== "outdated"`；`time` 各字段有限且 `from <= to` |
    | `polarity` | **缺口**：无结构化极字段，仅词面保守比对（卡片与问题是否都含否定/反转标记 `不/没/未/别/勿/取消/改为/停止/禁止/戒`）；`gaps` 恒记 `polarity:lexical-only` |
    | `provenance` | `sourceTurns` 非空且全部为有限数 |
    | `conflictFree` | `certainty !== "outdated"` 且 `clusterKey` 非空（同簇去重已在选择器完成） |

  - `verdict = failed.length === 0 ? "admit" : "reject"`；`memoryId = "${layer}:${id}"`（`layerRefKey` 同形）。
  - `obligationsOf(card, plan, haystack)`：满足的每条 `plan.needs` → `need:<need.key>`，另加状态保底义务 `flag:dueToday` / `flag:overdue`。
  - `clusterConflicts(a, b)`：同非空 `clusterKey`；`coverageRelation(candObl, incObl)` → `strict_superset | equal | not_superset`。
- 证书挂在 `ValveTraceEntry.admission`（`CompiledMemoryContext.trace`），**不进 prompt**；`CompiledMemoryContext.replacements` 单独承载 2b 决策。
- 证书 JSON 示例（单测 `test/valve.test.mjs` 实物，`planQuery('我对什么过敏')` + 卡片「用户对香菜过敏」）：

```json
{
  "schema": "loom.admission.v1",
  "memoryId": "fact:1",
  "clusterKey": "a",
  "verdict": "admit",
  "predicates": {
    "cue": true, "needFill": true, "stateValid": true,
    "polarity": true, "provenance": true, "conflictFree": true
  },
  "failed": [],
  "gaps": ["polarity:lexical-only"],
  "obligations": ["need:kw:过敏"]
}
```

- 新增 `src/application/context/card-match.ts`：把 `layerRefKey / normalizeText / cardHaystack / cardMatchesKeyword / cardHasTime / cardIsDue / cardSatisfiesNeed / hasCue` 从 `select-evidence.ts` 拆出，供 `admission.ts` 复用（避免循环依赖）；`select-evidence.ts` 原样 re-export。

### 2b 影子一对一受约束替换（不改输出）

`src/application/context/select-evidence.ts`（重写，728 行）在贪心入选完成后对 `dropped` 候选（`below-threshold` / `budget`）逐个尝试挑战 `selected` 的每个槽位：

1. 候选证书必须 `verdict === "admit"`，否则 `decision:"reject", rejectedBy: cert.failed`。
2. 对每个槽位（候选自身、同簇 `clusterConflicts` 跳过），`replacementBlocker(candObl, incObl, candCost, incTokens)` 依次检查：
   - `coverageRelation === "not_superset"` → `covers_all_obligations_of`；
   - `coverageRelation !== "strict_superset"` → `covers_strictly_more`；
   - `incObl.length === 0`（无义务占位卡）→ 候选 `need:kw:*` 数 `< MIN_KEYWORD_OBLIGATIONS_FOR_EMPTY_INCUMBENT (2)` → `empty_incumbent_needs_two_keywords`；
   - 否则 `incObl` 含 `need:kw:*` → `incumbent_keyword_obligation`（问题直接命中的语义证据不动）；
   - `candCost > incTokens` → `budget_non_increase`（不增加 token 成本）。
3. 可行槽位排序：义务数少 → 槽位分数低 → 槽位 token 多 → key 字典序；取第一个。若被 `claimedIncumbents` 占用 → 记 `one_to_one`（候选至多换一个，槽位至多被换一次）。
4. 仍无可行槽位时按固定顺序取首个拒绝码：`budget_non_increase → incumbent_keyword_obligation → empty_incumbent_needs_two_keywords → covers_strictly_more → covers_all_obligations_of`，都没有则 `no_dominated_incumbent`。

**保守约束的由来（首版实测教训）**：首版只含「覆盖全部义务且严格更多 + 成本不增 + 一对一 + 冲突封闭」（无两条保守约束）时，接受 **1095 对（526 行）**，影子评估出新增命中 **5** 行（`M01-G171/a`、`M01-G190/h`、`M01-G190/s2`、`M01-G149/h`、`M02-G130/e`）但**负向 3 行**（`M01-G171/k`、`M01-G140/c`、`M02-G147/s2`；如 `M01-G140/c` 把带 gold 6261 的 `fact:699` 换掉、`M01-G171/k` 把 gold 2444 的 `fact:270` 换掉）。离线筛选（`/tmp/filter_sim*.mjs`）显示：要求「被替换项非空义务 + 不含关键词义务」即把负向清零而保留 3 个正向；最终再加「无义务被替换项需候选 ≥2 关键词」把剩余误换压到 0。

### 2c 受控启用

- 配置：`src/composition/config.ts` `memoryContext.admissionReplace: z.boolean().default(true)`（注释记录 2026-12-25 影子证明后默认 true）；`container.ts` 把 `config.memoryContext.admissionReplace` 传入 `createMemoryContextService` 与 `selectEvidence`；`CompileMemoryContextRequest` 也带同名可选字段（测试/探针可逐请求覆盖）。
- 写回逻辑（仅 `admissionReplace === true` 且 `accepted.length > 0`）：被换槽原 trace → `{decision:"dropped", reason:"admission-replaced"}`；候选原 trace → `{decision:"selected", reason:"admission-replace"}`；`selected[slot.selectedIndex] = {card: 候选, reason:"admission-replace", tokens: drop.cost, score: 候选分, channels}`；`remaining += slot.cost - drop.cost`（**不增加选中卡数、不提高 2100/2000 上限**）；`coveredNeedKeys/missingNeedKeys` 按最终 `selected` 重算。
- 单测新增 4 例（`test/valve.test.mjs`）：6 谓词证书 + 极性缺口；2b 影子不改输出 + 2c 开关写回 + 成本不增拒绝 `budget_non_increase`；无义务占位卡拒绝 `empty_incumbent_needs_two_keywords`；候选不覆盖已选全部义务拒绝 `covers_all_obligations_of`。
- `test/retrieval.test.mjs` 默认配置断言更新为 `admissionReplace: true`。

---

## 3. 2.2 dev 四轮读数（主榜 797 题 / 分母 628）

| 轮次 | `admissionReplace` | any | all | tokens 中位 / P95 / max / mean | leak | degraded | 接受对 / 行 |
|---|---|---|---|---|---|---|---|
| `valve-probe-base`（基线） | 关（无替换） | 326/628 = **51.9%** | 159/628 = **25.3%** | 1967 / 1999 / 2000 / 1803.1 | 0 | 0 | — |
| `valve-probe-shadow`（首版影子，仅评估） | 影子（无输出变化） | — | — | 同基线（影子不改输出） | 0 | 0 | 1095 / 526（+5 / −3） |
| `valve-probe-shadow2`（最终规则影子） | 关（只记 `replacements`） | 51.9% | 25.3% | 1967 / 1999 / 2000 / 1803.1 | 0 | 0 | **544 / 283**（+3 / −0） |
| `valve-probe-after`（2c 启用） | 开 | 329/628 = **52.4%** | **160/628 = 25.5%** | **1964 / 1998** / 2000 / 1796.6 | **0** | **0** | 544 / 283 |

- `shadow2` 与 `base` 影子一致性：`shadow_identical_to_base.diffs = 0`（`tokens/used_turns/selected/evidence_hits/degraded/leak_turns/recent_turns` 全同）。
- `shadow2` 拒绝原因分布（`admission-eval.json` 口径：未准入候选取 `failed` 全部谓词多标；已准入但被约束拒绝的候选取首个阻塞码，另可加 `one_to_one`）：`polarity 5091`、`budget_non_increase 1518`、`empty_incumbent_needs_two_keywords 1224`、`cue 1507`、`needFill 935`、`covers_all_obligations_of 568`、`covers_strictly_more 327`、`one_to_one 204`、`incumbent_keyword_obligation 40`；candidates **10115**、admitted **4221**、accepted **544**（283 行；成对成本差合计 −7215）。
- `after` vs `base` 逐行对比（`bench-p2c/out/valve-probe-after/vs-base-delta.json`）：
  - **gained 3 / lost 0**；`used_turns` 变化的行 **277**；`tokens` 变化的行 **269**，净 token 变化 **−5136**。
  - `by_probe_type`：`implicit` 43.1%→43.7%、`regular` 52.8%→53.8%；`premise_twin`（92.9%）、`due_day`（79.1%）、`date_key`（70.4%）、`aggregate`（58.3%）、`time_twin`（50%）、`no_due_control`（14%）、`condition_*` 均不变。
- 三条新增命中的替换对（`admission-eval.json#positives`；同题所有接受对见该文件）：

| 题 | 类型 | 新增命中 turn | 直接带来命中的替换对（候选 ← 被换项） | 义务 | 成本 |
|---|---|---|---|---|---|
| `M01-G190/s2` | implicit | 3707 | `preference:12` ← `fact:388`（budget/rank） | `need:kw:高姐`+`need:time` / `need:time` | 37 ← 65 |
| `M01-G149/h` | regular | 3825 | `event:3825` ← `fact:202`（budget/rank） | `need:kw:老幺`+`need:kw:蒋叔`+`need:time` / `need:time` | 36 ← 37 |
| `M02-G130/e` | implicit | 4504 | `fact:4387` ← `fact:1038`（budget/rank） | `need:kw:收音`+`need:kw:音机` / 无义务 | 31 ← 38 |

> 说明：`M01-G190/s2` 与 `M01-G149/h` 同题有多对接受替换（分别 6 对 / 5 对），`M02-G130/e` 1 对；`M01-G190/s2` 新增命中 3707 来自 `preference:12` 的 `sourceTurns`。

---

## 4. 714 端到端复跑（子代理执行，全程未调模型 API）

- 执行：子代理 `e2e714-rerun` 在 `C:/Users/shaoz/Desktop/re-loom/bench-e2e-714/`：
  1. `cp out/packets.jsonl out/packets-prerun-r1225.jsonl`；
  2. `node bench-e2e-714/build_packets.mjs --capture` 重建 714 题产物；
  3. 复用基线作答 `cp out/capture-answers.jsonl out/capture-answers-r1225.jsonl`；
  4. `grade.py prepare`（生成 `out/capture-judge-input-r1225.jsonl`）；复用 `capture-reviews-r1225.jsonl`；
  5. `grade.py score --packets ... --reviews ... --out out/capture-scored-r1225.jsonl --summary out/capture-summary-r1225.json`。
- 结果：`out/packets.jsonl` sha256 `b9229a1a…3b5a`（与 `packets-capture.jsonl` 相同）、`capture-answers-r1225.jsonl` `50d485c3…`、`capture-judge-input-r1225.jsonl` 与基线同 sha、`capture-scored-r1225.jsonl` `7550f994…`（=基线 `capture-scored.jsonl`）、`capture-summary-r1225.json` 与基线 **完全相同** → **694/714（97.2%）持平**（P01 87/88、P12 78/79、P14 80/82、P16 115/123、P17 170/172、P20 164/170）。
- 原因（预期）：714 走的是生产插件面 `loom.promptSurface.memoryText(sid)` → `recallProductMemory` + `renderMemoryBlock`，**不经过** `selectEvidence` / `memoryContext.compile`；本轮改动只影响阀门，不影响 714 捕获产物，因此逐字节持平。714 的进步需要在产品面/召回面单独立项（相应方向已被冻结或待决策）。
- 未动 `snapshot/**`、`golden/**`、旧仓库；未运行 `answer_deepseek.py` / `judge_deepseek.py`，无模型 API 调用。

---

## 5. 文件清单（本轮）

源码工作树 `_pkg-build/p0a1/next-src-6d11c44/`（157 `.ts`；`dist/` 314 文件）：

| 文件 | 变更 |
|---|---|
| `src/application/context/card-match.ts` | **新增**：匹配原语（`layerRefKey/normalizeText/cardHaystack/cardMatchesKeyword/cardHasTime/cardIsDue/cardSatisfiesNeed/hasCue`） |
| `src/application/context/admission.ts` | **新增**：6 谓词证书、`obligationsOf`、`clusterConflicts`、`coverageRelation`、`ADMISSION_CERT_SCHEMA`、`POLARITY_GAP` |
| `src/application/context/select-evidence.ts` | **重写**：2a 证书挂 trace；2b 影子一对一受约束替换（含两条保守约束 `incumbent_keyword_obligation` / `empty_incumbent_needs_two_keywords` 与 `MIN_KEYWORD_OBLIGATIONS_FOR_EMPTY_INCUMBENT=2`）；2c 开关写回；`SelectEvidenceInput.admissionReplace?`；`SelectEvidenceResult.replacements` |
| `src/domain/evidence.ts` | 新增 `AdmissionPredicates`、`AdmissionCertificate`、`ReplacementDecision`；`ValveTraceEntry.admission?` |
| `src/application/use-cases/compile-context.ts` | 请求加 `admissionReplace?`、结果加 `replacements`、服务选项加 `admissionReplace?` 并传入 `selectEvidence` |
| `src/composition/config.ts` | `memoryContext.admissionReplace: z.boolean().default(true)` |
| `src/composition/container.ts` | 传 `admissionReplace: config.memoryContext.admissionReplace` |
| `test/valve.test.mjs` | 新增 4 用例（证书 6 谓词 + 极性缺口；2b/2c 与成本不增；无义务占位卡需 ≥2 关键词；`covers_all_obligations_of`）；共 344/344 |
| `test/retrieval.test.mjs` | 默认配置断言加 `admissionReplace: true` |
| `package.json` / `README.md` | 版本 0.3.0→**0.3.1**；README 计数（344/157/314）与 `memoryContext.admissionReplace` 配置说明 |

评测脚本（仓外，不入生产源码）：

| 文件 | 变更 |
|---|---|
| `bench-p2c/valve_probe.mjs` | `--replace`（`admissionReplace: true`）；行输出增 `recent_turns`、`replacements{candidates,admitted,accepted,reject_reasons,accepted_pairs}` |
| `bench-p2c/admission_eval.mjs` | **新增**：`--shadow --base --out`；汇总证书/替换/拒绝码；把 `accept_replace` 应用到 `used_turns` 重算命中，输出 positives/negatives 与影子一致性 |
| `bench-p2c/README.md` | 增补 valve_probe / admission_eval 用法与产物说明 |
| `bench-p2c/out/valve-probe-{base,shadow,shadow2,after}/` | 四轮产物（`main-dev-retrieval.jsonl` + `summary.json`；`after/vs-base-delta.json` 为紧凑差异） |
| `bench-p2c/out/admission-eval.json` | `shadow2` 的证书/替换评估（positives 3、negatives 0） |
| `bench-e2e-714/out/*-r1225.*` | 714 复跑产物（与基线逐字节同）；`packets-prerun-r1225.jsonl` 为复跑前备份 |

验证命令（均通过）：`node tools/build.mjs --check`、`node tools/build.mjs`、`node tools/architecture.mjs`（157/625/0）、`node tools/test.mjs`（344/344）、`node ../snapshot/verify.mjs --impl tools/snapshot-adapter-p6.mjs`（56/56 + search-sequences 11）、`node bench-p2c/valve_probe.mjs --out ... [--replace]`（四轮）、`node bench-p2c/admission_eval.mjs --shadow ... --base ...`、`--limit 24 --replace` 双跑确定性校验。

---

## 6. 方向 1 / 方向 3 的处置与理由

- **方向 1（可拒绝阀门决策影子：`risk` 字段 / 低中高风险 / `abstain`）**：未单独实现。理由：2b 已为每个候选给出可审计的 `decision: accept_replace | reject` 与 `rejectedBy`/`admission.failed`，本身即「可拒绝的阀门决策」；再叠一层从同一批信号（强度断层/缺需求/词类/簇集中度）拼出的风险启发式，没有证明基础，且会与证书谓词重叠、增加不可解释分支。按「避免反复重开」冻结。
- **方向 3（只追加存储下的状态裁决核查）**：未单独做。2a 把 `stateValid`（非 outdated、时间有限、from≤to）与 `conflictFree`（非 outdated、簇键非空）纳入证书，2b 只在证书 admit 且义务严格覆盖更多、成本不增时替换，已避免旧状态卡被新候选误换；`dedupe`/`mergeFlags` 的 OR 合并是否把旧 `sensitive/emotional` flag 污染到代表卡、`certainty: "outdated"` 是否覆盖「被新事实反转」而非仅过期，属于只追加语义核查，留待单独一轮（当前无证据表明其影响本轮 3 个新增/0 负向结论）。
- **冻结项**（保持不动）：向量/语义融合、全局摘要、多样性/冗余惩罚、堆 chunking/metadata、多查询+RRF、按复杂度动态扩深、加条件检索层。`R-08` 维持「官方 dev A/S 后才重开」；`R-09` 2000/2100 不变；`R-10` 默认不变。
- 后续可选（本次未做、未承诺）：方向 0 显示 pool_miss 59.4% 才是主矛盾，若负责人解冻，可按「词法 query 改写 / 字段权重」方向先做离线无密钥读数；纯词法改写未列入冻结清单，但需负责人确认后再动。2.2 官方 A/S 仍缺 `BENCH22_DEEPSEEK_KEY_FILE` 且按约定不调真实模型 API。

---

## 7. 交付包

- 因 `src/` 与 `dist/` 变化，重新打包为 `dsh-memory-loom-0.3.1.tgz`（319 文件 = `dist/` 314 + `package.json` + `README.md` + `LICENSE` + `cordis.patch.yml` + `ARCHITECTURE.md`；517,263 字节；sha256 `b5ee8a3ceb4ef52a33ac0a21c4c629eddb7bac1b7a0699eac1f805d4288f832a`）。详见 `PACKAGE_READY_2026-12-25.md`。
- 原 `dsh-memory-loom-0.3.0.tgz` 保留（对应 12-24 报告）；0.3.1 的 `BUILD_VERSION` 仍为 `0.2.79`（golden 快照兼容标识不变）。
- 解包冒烟（`_pkg-build/p0a1/p10-pkg-031/`）：导入 `dist/index.js` 导出 105 项、`name="memory-loom-next"`、`inject=["tools","systemPrompt"]`、`BUILD_VERSION="0.2.79"`；`createLoomNext(Config({storage:{mode:'sqlite-rw', path}}))` 建 v13 库（`user_version=13`、50 表、389,120 字节）；`config.memoryContext.admissionReplace=true`、`memoryContext.maxPromptTokens=2000`；`recordMessage` / `promptSurface.memoryText` / `protocolText` / `dispose` 均正常；包内无本机绝对路径（`Users/shaoz` / `Desktop/re-loom` / `dsh-memory-loom-work` 0 命中）。
