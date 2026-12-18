# P2-A 记忆上下文编译器（阀门核心）实施报告 · 2026-12-18

> 批次：`P2-A`（阀门纯逻辑 + 端口 + 单测；**未接宿主/数据库/配置**）
> 依据：`VALVE_DESIGN_2026-12-18.md`、`REFACTOR_MASTER_PLAN_2026-12-17.md`（v1.2）、`DECISION_REGISTER_2026-12-17.md`（`R-08`/`R-09`/`R-10`）
> 负责人指令（2026-12-18）：以打过 `Ornn8/chat-memory-benchmark` 2.2 的 qwen-base（最朴素向量 + 重排 RAG）为目标；插件内部逻辑可重写；长期记忆注入预算 **≤ 2100 token**；按建议先执行、最后由负责人验收。
> 状态：**等待验收**。未 commit / 未 push / 未 reset / 未 stash；未改旧仓库、`snapshot/**`、`golden/`（仍 `candidate`）、配置 schema、容器装配。

---

## 0. 结论

旧版的核心问题不是「检索不到」，而是召回之后**没有选择/压缩/打包/渲染层**：常驻块 + 搜索行 + 前 2 条展开直接拼接，预算被重复表示占满，回答模型又**没有工具**（`Retrieval.prompt` 是唯一记忆来源）。本轮把这个「阀门」做成新版的一等公民：

```
问题 + now + scope
 → QueryPlan（关键词/时间/到期/聚合需求）
 → 并行 RecallChannel[]（lexical / structuredDue / entityAggregate / recent / 可选 semantic）
 → EvidenceCard 物化（簇去重、sourceTurns 合并、压缩陈述）
 → selectEvidence（风险门 → 需求保底 → 预算装箱）
 → renderMemoryContext（固定段序模板 + 最终预算守卫 ≤ maxPromptTokens）
 → CompiledMemoryContext { text, tokens, selected, trace, covered/missing, usedTurns, degraded }
```

本轮交付的是这条链路的**纯逻辑实现与端口契约**（可独立测试、确定性、可审计），真实通道/证据读取/基准适配器按计划在 P2-B/P2-C 落地。

---

## 1. 交付清单

全部位于 `_pkg-build/p0a1/next-src-6d11c44/`（工作树头 `98f1f18`，相对 P2 开始前基线新增/修改 13 个文件）：

| 文件 | 类型 | 行数 | 职责 |
|---|---|---:|---|
| `src/domain/evidence.ts` | 新增 | 105 | 领域类型唯一来源：`EvidenceCard`/`QueryPlan`/`QueryNeed`/`ValveTraceEntry` 等 |
| `src/domain/errors.ts` | 修改 | — | `ERROR_CODES.invalidArgument` + `InvalidArgument` 错误类 |
| `src/application/ports/recall-channel.ts` | 新增 | 37 | 统一召回端口：入参带 `AccessScope`+`QueryPlan`，出参仅 `ref + score`（不返文本、不自行授权） |
| `src/application/ports/evidence-reader.ts` | 新增 | 20 | 证据读取端口：候选 ref → 证据卡；可见最近轮次 |
| `src/application/ports/token-counter.ts` | 新增 | 10 | token 估算端口（选择与渲染共用同一把尺子） |
| `src/application/context/plan-query.ts` | 新增 | 93 | 问题需求分析（`keywordsOf`/`planQuery`）：CJK 二元组 + 拉丁/数字词、时间/聚合/到期标志 |
| `src/application/context/select-evidence.ts` | 新增 | 498 | 选择与打包：同簇去重 → 过期/风险门 → 需求保底 → 贪心装箱；输出 `selected + trace + covered/missing` |
| `src/application/context/render-memory.ts` | 新增 | 294 | 固定模板渲染（开场 + 使用规则 + 5 个固定段）+ 最终预算守卫 |
| `src/application/use-cases/compile-context.ts` | 新增 | 365 | 用例编排：可信 scope 校验 → 并行召回（单通道失败降级）→ 信号合并 → 物化（只收请求过的 ref）→ 最近对话 30% 份额 → 选择 → 渲染 → 汇总 `usedTurns` |
| `src/infrastructure/tokens/heuristic-token-counter.ts` | 新增 | 60 | 保守上界 token 估算（CJK 1 字=1；ASCII 3 字符=1；换行=1） |
| `src/index.ts` | 修改 | — | 导出新用例/证据类型/端口类型与 `InvalidArgument` |
| `ARCHITECTURE.md` | 修改 | — | 目录树、能力状态、P2 拆分（P2-B 未实现项如实标注） |
| `test/valve.test.mjs` | 新增 | 747 | 16 个单测（覆盖上述全部模块） |

仓外文档（`C:\Users\shaoz\Desktop\re-loom\`）：`VALVE_DESIGN_2026-12-18.md`（设计，已补交付核对）、`P2_BASELINE_BEFORE_2026-12-18.diff`、`P2_FINAL_DIFF_2026-12-18.diff`、`P2_FILES_2026-12-18.sha256`、`LEGACY_VALVE_NOTES_2026-12-18.md`、`BENCH22_CONTRACT_NOTES_2026-12-18.md`、本报告。

---

## 2. 关键实现与约束落位

### 2.1 选择与打包（`selectEvidence`）

- **确定性**：输入先按 `layerRefKey`（`layer:id`）稳定排序；同簇代表卡按 `kind 优先级 → 确定性 → salience → 短文本 → ref 键`；候选按（分数降序，ref 键升序）；trace 按流水线阶段。单测用乱序输入验证输出逐字节相同。
- **评分**（0..~1.3）：`0.40*通道归一强度 + 0.35*关键词命中比例 + 0.10*salience + kind 权重 + 确定性修正 + flags（pinned/dueToday/overdue/unresolved）`。通道强度由编排层在**通道内**按名次归一（`1 - rank/len`），跨通道取最大、通道名去重累加，避免 BM25/RRF 分数不可比的问题。
- **同簇去重**：同一 `clusterKey` 只留一张代表卡；成员 `sourceTurns`（升序去重）、`topics`、`flags` 合并到代表卡，重复成员写 trace `duplicate-cluster`。这样 `F/E/P/L` 同一事件不再重复占预算，诊断/`used_turns` 仍完整。
- **风险门**：`sensitive || emotional` 且卡片文本/主题词不含任何当前问题关键词 → `risk-gate-no-cue`，**任何路径（含需求保底、pinned）都不放行**；有直接 cue 才可入选。
- **需求保底**：按 `plan.needs` 顺序（关键词 → `time` → `due`），每个尚未覆盖的需求选一张最高分且装得下的满足卡（`reason: need:<key>`）；装不下记 `missingNeedKeys`。
- **贪心装箱**：剩余候选按分数尝试；低于阈值记 `below-threshold`（聚合题阈值 `0.08`，其它 `0.2`），装不下记 `budget` 并继续尝试更小卡；`usedTokens = maxTokens - remaining`。
- **预过滤**：`outdated` 直接剔除（`outdated`）；空文本剔除（`empty-text`）；`costOf` 返回非有限/负数抛 `InvalidArgument`。

### 2.2 渲染与预算（`renderMemoryContext`）

- 固定开场 + `【使用规则】`（「只在与当前这句话相关时自然提及记忆…不确定或只记得一部分就直接说拿不准，不要编造」）。
- 段序固定：`【当前对话】` → `【到期与约定】`（plan / dueToday / overdue / 有 dueAt）→ `【关于用户的记忆】`（fact/preference/profile）→ `【过往经历】`（event/summary）→ `【资料或原话】`（doc/quote）。空段省略。
- 行格式：`- [MM-DD] 文本（截止 MM-DD）` / `（已过期）` / `（今天到期）` / `（未确认）`；跨年带年份；区间 `[MM-DD~MM-DD]`；**不输出分数、通道、ID**。时区默认 `Asia/Shanghai`（可用 `Intl.DateTimeFormat`，无 `node:` 依赖，可被 `tools/architecture.mjs` 检查）。
- **最终预算守卫**：逐条试装，`counter.estimate(全文) <= maxPromptTokens`，装不下记 `omitted (render-budget)`；最近对话从新到旧挑、按时间顺序展示、旧轮先淘汰；固定开场本身都装不下时输出空串（0 token）并全部记 omitted。选择阶段使用的成本函数与渲染是**同一个 `formatCardLine`**，避免两套格式导致预算漂移。

### 2.3 编排（`compileMemoryContext`）

- 校验顺序：`isTrustedScope(scope)`（不可信 → `Unauthorized`）→ `sessionId/query/now/maxPromptTokens/recentLimit/limitPerChannel/timeZone`（非法 → `InvalidArgument`）→ 预算必须容纳固定开场。
- `Promise.all` 并行召回；单通道抛错记 `degraded: channel:<name>:<ErrorCode|Name>`，不中断；无返回文本，只收 `ref + score`。
- `loadCards` 只接受**请求过的 ref**（防越权返回/重复），读取异常记 `degraded: reader:...` 并降级为空证据；`recentTurns` 异常记 `degraded: recent:...`。
- 预算：`最近对话 ≤ (maxPromptTokens - 开场) * 30%`；选择预算 = `maxPromptTokens - 开场 - 最近对话预留 - 24`（余量）。
- 输出 `usedTurns` = 真正渲染进提示词的证据卡 `sourceTurns` ∪ 实际渲染的最近轮次 `turn`（升序去重）——基准适配器应只把它填入 `Retrieval.used_turns`，不参会触发 2.2 的泄漏判定（`used_turns > visible_until`）。
- `coveredNeedKeys/missingNeedKeys` 按**实际渲染进提示词**的卡重算，避免「选中但被预算剔除」虚报覆盖。
- 全程纯读：不写库、不写审计、不读墙钟（`now` 由调用方给）、无随机数。

### 2.4 一处实测修正（不是凭印象）

`planQuery` 初版虚词字表包含 `过 / 会 / 能 / 还 / 个`。单测实测发现 `keywordsOf('我对什么过敏')` 返回**空数组**（`过` 被当虚词，`过敏` 被误杀），导致「过敏」类问题没有关键词需求、风险门也会误拦。已把虚词字表收窄为不会稳定出现在实词内部的字（同步在 `VALVE_DESIGN` §4.3 A 标注），现 `keywordsOf('我对什么过敏') = ['过敏']`，并有单测锁定。二元组切片对「明天下午」仍会产生「天下」这类噪声词（保留为已知局限，P2-C 读数再看是否加词表）。

---

## 3. 对 `VALVE_DESIGN §2` 的一处口径修订（依据调研）

- 旧审计把 `due_day` 110 题全 0 归因于 `duePrecision` 不落库；`LEGACY_VALVE_NOTES_2026-12-18.md` 核对旧代码后确认：`updateFactDue` 从不写 `evidence.duePrecision`（影响 `settle(accept)`/`reconcileDue='fill'`/`memory_write` 合并后的精度标签），**但日期列本身仍正确**。
- 因此 `due_day` 全 0 至少有两层原因：(1) 日期证据没有到达模型（旧适配器无到期通道/无最近对话/名额被占）；(2) 精度标签缺失影响到期窗口与呈现。**P2-B 到期通道直接按日期列扫描，不依赖 `duePrecision`**；`P3` 再修写入侧精度落库。避免把多因问题说成单因。

---

## 4. 调研输入已归档（供 P2-B / P2-C 使用）

- `LEGACY_VALVE_NOTES_2026-12-18.md`（114 行）：旧 `memoryBlock` 来源与裁剪、`memory_search` FTS 权重/pool/严格放宽、`memory_expand` 引用解析与 4000 token 分页、`l0_due`/`dueWindowsOf`/`quotesOnDay`、`updateFactDue` 不写 `duePrecision`、旧 2.2 适配器只拼常驻块+搜索+前 2 条展开且无最近轮次、`REF_TURNS` 并集口径、v12 查询陷阱清单。
- `BENCH22_CONTRACT_NOTES_2026-12-18.md`（108 行）：2.2 commit `bf16944` 契约核对——`ingest/retrieve/mark/rewind/begin_tail`；答题提示词 = `Retrieval.prompt + 【现在】+ 用户：问题`（自然榜加 CHAT_NOTE），**无 system 消息、无工具**；`used_turns > cutoff/seq` 记泄漏；`C` = ingest/retrieve 调用 + 记忆文本（按 flash 输入价），答题/判分不计入 C；自然榜 `R/P` 公式、克制 ≥70%、编造 ≤5%；qwen-base 参照实现（10 轮分块 embedding + char/bigram BM25 → RRF k=60 pool 40 → rerank top10 + 最近 6 轮；sealed1 参照 48.7：42.5/47.4/52.5）；本地 dev 数据位置 `dsh-memory-loom-work\cmb-2.2\benchmark-2.2`（仅 dev，无 sealed/tests，本地 `natural.py` 比上游少 `evaluator=True`）。
- 对 P2-B/P2-C 的直接含义：① 适配器必须把「最近对话 / 自然榜 tail 与 tier B 已生成回复」纳入渲染（旧适配器完全没做）；② `used_turns` 只能来自真实渲染内容，不能像 `REF_TURNS` 那样把检索命中的来源轮也并进去（会虚增到达率并可能触发泄漏）；③ 管好 `/chat/completions` 与记忆文本成本。

---

## 5. 验证记录

环境：Windows，`node v22.23.4`（默认）与 `node v24.22.1`（`C:\Program Files\nodejs\node.exe`）；工作目录 `_pkg-build/p0a1/next-src-6d11c44`。

| 检查 | Node 22 | Node 24 |
|---|---|---|
| `node tools/build.mjs --check`（类型检查） | ✓ 通过 | ✓ 通过 |
| `node tools/test.mjs`（先构建再 `node --test`） | ✓ **97/97**（9 个测试文件；P2-A 新增 16 个） | ✓ **97/97** |
| `node tools/architecture.mjs`（R1–R8） | ✓ 45 文件 / 171 条依赖边 / 0 违规 | ✓ 同左 |

- 快照回归：`node snapshot/verify.mjs --impl "C:/Users/shaoz/Documents/GitHub/dsh-memory-loom/lib/index.js"` → `pass=56 allowed=0 fail=0`，`prompt-surface.json`、`search-sequences.json` 均 PASS；`snapshot/**`、`golden/**` 未改。
- 变更范围：基线（2026-12-18 19:27）之后被触碰的受管文件仅 12 个（见 §1）；另修改 `ARCHITECTURE.md`、更新总计划/决策登记/设计文档。旧仓库 `C:\Users\shaoz\Documents\GitHub\dsh-memory-loom` 未写入。
- Diff 自检：`P2_FINAL_DIFF_2026-12-18.diff`（13 文件，2427 行）由「基线状态 vs 当前工作树」生成；将其应用到重建的基线树后与当前树 `git diff --no-index --stat` 为空（逐字节一致）；`errors.ts` 基线 blob 哈希与基线 diff 的 `index 1b3625c` 核对一致；`index.ts` 基线取 `git archive HEAD` + 基线 diff 应用结果（`index 93266c5`）。

### 单测清单（`test/valve.test.mjs`，16 个）

token 估算；`planQuery`（关键词/标志/需求，含「过敏」回归）；同簇去重与 `sourceTurns/flags/topics` 合并；风险门（无 cue 拦 / 有 cue 放行）；需求保底压过排名 + 装不下记 missing；`outdated` 剔除与预算跳过过大卡选更小卡；聚合低阈值 + 输入乱序确定性；渲染模板/段序/日期/到期/未确认/不暴露 ID 与分数/跨年；最近对话新→旧挑选与时间序展示、单轮截断；渲染最终预算守卫（逐条试装、`render-budget`、超小预算空串）；今天到期后缀；编译编排（并行通道、单通道失败降级、忽略未请求卡、`usedTurns` 合并、trace、需求覆盖）；编译确定性；参数校验/不可信 scope/预算硬顶/读取降级/关闭最近对话；最近对话 30% 份额；`cardSatisfiesNeed` 时间/到期/关键词。

---

## 6. 已知缺口与风险（诚实登记）

1. **未接线**：没有任何真实 `RecallChannel`/`EvidenceReader`（P2-B），也不在容器/配置/宿主里（P2-B 加 `memoryContext.maxPromptTokens` 等并保持默认 fail-closed）。当前对产品行为零影响，golden 不受影响。
2. **语义鸿沟未验证**：纯词法 + 结构化能否胜过 qwen-base 的 embedding+rerank 未知；按 `R-08` 先跑无向量 dev 读数再决定是否接入 semantic 通道（调用成本计入 C）。
3. **token 估算未校准**：`HeuristicTokenCounter` 是保守上界（未拿到 flash 真实 tokenizer）；后续用网关 `usage.prompt_tokens` 离线校准，只换实现不改选择/渲染逻辑。
4. **关键词是二元组启发式**：有切片噪声（如「天下」）与同义/改写盲区；噪声需求缺失只记 trace；是否加停用词表/同义词/语义层由 P2-C 读数决定。
5. **风险门/评分权重/阈值是手工先验**（`0.40/0.35/0.10`、`0.2/0.08`、30% 最近份额、24 token 余量）：目前只有单元测试保证行为一致，没有真实语料读数；P2-C 开发集只按分类整体调，不针对单题。
6. **旧库读取策略未定**：P2-B 需决定 v12 的哪些表映射到哪些 `EvidenceKind`（facts/events/preferences/identities/impressions/narrative/diary/loom_docs；`memoryBlock` 里的人设/日记/叙事是否进上下文编译器），以及 `sourceTurns` 如何从 `source_ids/l0_from..l0_to/source_l0` 反查且不越出 `visible_until`。
7. **基准费用**：P2-C 本地跑 dev 前需先算价目、设调用上限（formal 有 ¥50 上限）；自然榜本地副本缺上游 `evaluator=True`，跑自然读数需注意成本口径或取上游代码核对。
8. **局部风格**：`renderMemoryContext` 对每条卡重新拼接全文做估算（O(n²) 字符串，但预算内通常仅十余条，可接受）；后续若批量大再优化为增量估算。

---

## 7. 下一批（P2-B）建议开工点

1. `infrastructure/storage/evidence-reader.ts`：只读 v12（复用 `openExistingDatabase`/版本闸门/行校验），按 `scope` 过滤；`loadCards(refs)` 物化 fact/event/preference/l0/doc 等为 `EvidenceCard`（压缩陈述、`time`、`certainty`、`sourceTurns`、`clusterKey`、`flags`）；`recentTurns(scope, sessionId, limit)` 取可见最近轮次（不依赖会话已存在）。
2. `infrastructure/retrieval/` 四个基础通道：
   - `lexical`：FTS5 BM25（facts/events/preferences/l0 按层查询、结果转 ref+score；分词与 FTS 表达式编译集中在此层）；
   - `structuredDue`：按 `now` 扫到期/逾期/今天到期（直接读日期列，不依赖 `duePrecision`），始终执行；
   - `entityAggregate`：识别实体/别名，拉取该实体全部相关条目（聚合题全量列出，短行压缩）；
   - `recent`：复用 `EvidenceReader.recentTurns`（或由适配器显式传入"当前可见轮次边界"，确保 tail/现场回复可见）。
3. `composition/config.ts` 增 `memoryContext.maxPromptTokens`（默认 2000，硬顶校验 ≤2100）、`includeRecent/recentLimit` 等；`container.ts` 装配 `compileMemoryContext` 依赖；仍不改变宿主旧路径。
4. 单测：每通道 ref/score/身份过滤、reader 只读与 `sourceTurns` 映射、`usedTurns` 不超过可见上界、预算接线。
5. 之后 `P2-C`：仓外基准适配器（`ingest` 用旧引擎建 v12 库作阶段 A），先跑 dev 读数（三榜 A/S、X/H/Y/N0/Z、到达率、due_day、aggregate、implicit、token 中位/P95、C），再按 `R-08` 决定语义通道；P3 再上新写入 + `duePrecision` 修复（阶段 B）。

---

## 8. 交付物（`C:\Users\shaoz\Desktop\re-loom\`）

- `P2_A_VALVE_CORE_REPORT_2026-12-18.md`（本报告）
- `P2_FINAL_DIFF_2026-12-18.diff`（相对 `P2_BASELINE_BEFORE_2026-12-18.diff` 的最终差异，13 文件）
- `P2_BASELINE_BEFORE_2026-12-18.diff`（P2 开始前基线，未改）
- `P2_FILES_2026-12-18.sha256`（全部 P2 交付/改动文件与调研笔记的 SHA-256 清单）
- `VALVE_DESIGN_2026-12-18.md`、`LEGACY_VALVE_NOTES_2026-12-18.md`、`BENCH22_CONTRACT_NOTES_2026-12-18.md`
