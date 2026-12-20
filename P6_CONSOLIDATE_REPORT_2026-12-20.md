# P6 整合 tick（旧 `consolidate` 全链路）—— 交付报告（2026-12-20）

> 范围：补齐 P6 剩余的**整合 tick**——旧 `engine/consolidate.ts` + `MemoryEngine#consolidate` + `engine/segment.ts` 的完整移植：动态分片（`segmentTurns`）、模型/规则抽取与批量抽取、近邻冲突判定、写入合并/更新/取代/新建（`applyCandidate`）、事件落库与 `event_facts`、印象 grounding + 播种、日记日上限、自我叙事阈值重写、预算/模型/判断降级、单次运行时长截止、异常死信/追踪/降级事件、到期会话判定，以及在维护 tick / `turn-stopping` / 容器中的接线。
> 不含（后续）：P8 v1–v12→v13 迁移与默认切换、两把 token 尺子统一；日记文件镜像（旧 `syncDiary`/`diaryRoot`/`renderDiaryDay`）与 `rebuildAliases` 的 tick 接线；官方 A/S 仍缺 `BENCH22_DEEPSEEK_KEY_FILE`。

## 0. 结论

- **领域纯函数**：新增 `domain/consolidate.ts`（765 行：`EXTRACT_SYSTEM`/`JUDGE_SYSTEM` 提示词、规则抽取 `extractRules`、`extractPrompt`/`extractBatchPrompt`/`judgePrompt`、`slotFromModel`、`topicAnchor`、`blendEmotion`、`quoteMatches`、`locateSpeakers`/`attributionOf`/`quoteEvidence`、`extractionFromJson`、`parseJsonReply`/`parseJsonLines`、`toTurnUnits`、`correctionMarker`、`reconcileDue`、`worseReason`/`DEGRADE_LABEL`/`isUserSaid` 及全部类型）。新增 `domain/segment.ts`（323 行：`segmentTurns` 动态 bound / 硬边界 `hard-gap`/`hard-topic`/`soft-emotion` / 绝对上限 / 二级分片 `secondary-topic`/`secondary-emotion` / 贪婪合并与相邻合并 / 段聚合）。
- **端口与存储**：新增 `application/ports/consolidation.ts`（254 行：`ConsolidationStore`/`MemoryConsolidation` 及会话、身份、事实行、搜索命中、事实插入/状态补丁、事件、印象、叙事、事件行等类型）。新增 `infrastructure/storage/sqlite-consolidation-store.ts`（707 行：旧 SQL 语义逐条实现——`sessionsDue`/`pendingL0`/`markL0Consolidated`/`assignL0Event`/`resetSessionCounters`/`insertEvent`（正文按 `bodyLimit/bodyMaxCover/bodyMinGain` 决定是否落 `body`、`event_facts` 关联）、`recentEventLengths`/`recentEvents`/`eventCount`、`insertPreference`、`getImpression`/`upsertImpression`、`countDiaryOn`/`addDiary`、`currentNarrative`/`insertNarrative`（版本号++、归档旧的、保留最近 3 版）、`audit`/`trace`/`deadLetter`、`dailyCalls`/`addUsage`、`factsForIdentity`/`searchFacts`/`slotHead`、`insertFact`/`updateFactText`/`updateFactAliases`/`addFactAliases`/`updateFactState`/`updateFactDue`/`markAccessed`/`addEdge`）。
- **用例**：新增 `application/use-cases/consolidation.ts`（1067 行：`createConsolidationService`（`consolidate`/`dueSessions`/`dueForSession`/`timezoneOf`，`inFlight` 防重入、自动 `ensureSession`、身份缺省回退 `master`）、`consolidateSession`（旧 `MemoryEngine#consolidate` 主循环）、`applyCandidate`（偏好区 + duplicate/update/contradicts/unrelated 全分支）、`extractWithModel`/`extractBatchWithModel`/`findNeighbours`/`judgeWithModel`/`extractionWithRules`/`seedImpression`/`reviseNarrative`，单次调用 `withTimeout` abort 超时）。
- **接线**：`composition/config.ts` 增 `consolidation{enabled=true, provider="", model="", triggerTokens=20000, idleMinutes=5, maxRunSeconds=180(≥10), itemTimeoutSeconds=30(≥5), dailyLlmCalls=200, sampleK=20(≥3), sampleM=100, coldStartFacts=50, diaryPerDay=3(≤10), narrativeEvidence=12, retries=2(≤10), aliasCount=3(≤6), batchSize=8(≤12), dlqItems=20, dlqDays=7}` 与 `segmentation{gapMinutes=30, hardTopicJaccard=.12, softSalience=.7, softDelta=.25, microTopicJaccard=.3, microSalience=.55, minSecondary=5(≥2)}`，校验 `maxRunSeconds > itemTimeoutSeconds`（否则抛 `memory-loom-next: consolidation.maxRunSeconds must exceed itemTimeoutSeconds`）；`composition/container.ts` 在可写连接装配 `memoryConsolidation`（`consolidation.enabled` 时）并导出，`memoryCapture` 注入 `isDue`（会话存在、有 `pendingL0`、`tokenCount >= triggerTokens`）；`memory-capture` 端口/用例 `completeTurn` 返回 `isDue`；`host/dsh/plugin.ts` 维护 tick 顺序 maintain → intake refresh → backup → index rebuild → 整合 tick（`dueSessions` 逐个 `consolidate`，`degradeReasons.budget>0` 时按日一次 warn，包括配置提示文案；异常只 warn 不中断），`agent/turn-stopping` 在 `completeTurn` 返回 true 时 `requestTick()`；`index.ts` 导出整合公开面。
- **测试**：新增 `test/p6-consolidate.test.mjs`（2415 行，24 用例），覆盖配置默认值/schema 边界/校验文案、领域纯函数、分片、提示词、抽取解析、写候选全分支（偏好区/duplicate/shift/refine/fill/update/contradicts/槽位冲突/新建/visitor）、规则路径、仅助手行、模型路径（请求形状与用量、叙事、印象、日记）、预算/模型/判断降级、叙事阈值与日记上限、批量预取/缺段回退/整批失败、`maxRunSeconds` 截止（保留 `token_count`）、段异常死信/追踪/降级事件、印象拒收与播种、`dueSessions`/`dueForSession`/并发防重入/自动建会话、`topicAnchor`、插件 tick 端到端/禁用/配额 warn 每日一次/turn-stopping/eval 相跳过、容器 `completeTurn`。
- **验证**：构建 **149 源文件 / 298 产物**，`build --check` 通过；架构 **149 文件 / 596 边 / 0 违规**；单测 **313/313**（24 文件；Node 22.23.4 与 24.22.1 各一次）；快照适配器 `snapshot-adapter-p6.mjs` **56/56 PASS**（allowed=0/fail=0）；旧库基线 **56/56**；旧仓库 `git status --short` 空；源码工作树未 commit/push（HEAD 仍 `98f1f18`）；`git -c core.whitespace=cr-at-eol diff --check` 无输出。
- 未决不变：`S-01` 墓碑未签不引入；`R-08` 维持有条件重开；`R-09` 两把 token 尺子并存；`PR-01` 宿主认证留宿主主体验证。

## 1. 改动文件

### 新增

| 文件 | 行数 | 职责 |
|---|---|---|
| `src/domain/consolidate.ts` | 765 | 整合纯逻辑：提示词/规则抽取/模型响应解析/槽位/话题锚/情绪混合/引语匹配/发言归属/证据标注/分片输入构造/纠正标记/到期对账/降级原因 |
| `src/domain/segment.ts` | 323 | 动态分片：`segmentTurns`（采样中位数 bound、硬/软边界、绝对上限、二级分片、贪婪合并、段聚合） |
| `src/application/ports/consolidation.ts` | 254 | 整合端口：`ConsolidationStore`、`MemoryConsolidation` 及全部数据行/补丁类型 |
| `src/application/use-cases/consolidation.ts` | 1067 | 整合用例：服务门面、主循环、模型/规则抽取与批量、冲突判断、写候选、印象/日记/叙事、死信/追踪 |
| `src/infrastructure/storage/sqlite-consolidation-store.ts` | 707 | `SqliteConsolidationStore`：整合所需全部 SQL（会话/事实/事件/印象/叙事/日记/审计/trace/DLQ/用量） |
| `test/p6-consolidate.test.mjs` | 2415 | 24 个集成/单元用例（见 §3） |

### 修改

| 文件 | 变更 |
|---|---|
| `src/composition/config.ts` | 增 `consolidation`（19 键）与 `segmentation`（7 键）schema 及 `maxRunSeconds > itemTimeoutSeconds` 校验（288 行） |
| `src/composition/container.ts` | 可写连接装配 `SqliteConsolidationStore` / `createConsolidationService`（`consolidation.enabled`）、导出 `LoomNext.memoryConsolidation`（否则 null）；`memoryCapture` 注入 `isDue`；`maintenance` 配置透传不变（683 行） |
| `src/application/ports/memory-capture.ts` | `completeTurn` 返回 `boolean`（是否到期需整合）；新增 `isDue?` 依赖（59 行） |
| `src/application/use-cases/memory-capture.ts` | `completeTurn`：`touchSession(..., true)` 后返回 `options.isDue?.(sessionId) ?? false`（64 行） |
| `src/host/dsh/plugin.ts` | 维护 tick 增整合段（`dueSessions` 循环 + 配额 warn 每日一次 + 异常 warn）；维护 tick 改 async 并保存 `requestTick`；`agent/turn-stopping` 到期触发；`setInterval` 使用 async tick（701 行） |
| `src/index.ts` | 导出整合用例/端口/领域公开面（339 行） |

## 2. 行为与设计要点

### 2.1 动态分片（`segmentTurns`）

- 输入：`toTurnUnits` 按 turn 聚桶（空文本跳过；仅保留 user 非空轮；`text="用户：…\n助手：…"`、`readEmotion` 按 user 行、`domain=detectDomain(text).domain`）。
- 动态 bound：取近期事件长度 `recentSegmentTurns.slice(-sampleK)`；样本不足（总轮数 `< sampleM` 或近期 `< 3`）时使用 `minSecondary` 下限并给出原因；否则 `bound = max(minSecondary, round(median))`。
- 硬边界：`gap > gapMinutes*60_000` → `hard-gap`；领域切换且话题 Jaccard `< hardTopicJaccard` → `hard-topic`；当前 salience ≥ `softSalience` 且差值 ≥ `softDelta` → `soft-emotion`；距上次边界 `>= bound*2` → `absolute`。
- 二级分片：自 `cursor+2` 起当 `index-cursor >= bound*2`（`absolute`）或话题漂移（`secondary-topic`，Jaccard `< microTopicJaccard`）或情绪尖峰（`secondary-emotion`，salience ≥ `microSalience` 且差值 ≥ .15）切开；块内超 `bound` 时按 `coherence*.6 + arc*.4` 贪婪合并；相邻次级段 `score > .75` 合并。
- 段聚合：`salience=max`；`valence/arousal` 按 `0.3+salience` 加权平均；`domain` 取非 `other` 多数；`l0From/l0To/turnFrom/turnTo/startedAt/endedAt/text`。

### 2.2 模型提示词、解析与用量

- 请求形状：`{system, prompt, maxTokens, temperature:0, provider?, model?}`；抽取 `maxTokens=1200`（`EXTRACT_SYSTEM`）、批量 `min(1200*段数, 6000)`、判断 `600`（`JUDGE_SYSTEM`）、叙事 `500`；路由取会话 `lastProvider/lastModel`（非空才带）。
- 解析：`parseJsonReply`（围栏/首 `{` 到末 `}`）、`parseJsonLines`（逐行去围栏与尾逗号，支持单对象/平衡括号多对象）；`extractionFromJson` 过滤文本 4–240 字、密钥、可配置 `requireQuote`（引语≥4 且 `quoteMatches!==false`）、最多 10 条；情绪 `blendEmotion`（模型 salience ×.75 + 规则 ×.25，valence/arousal 模型给则替）；标题 32 字、摘要 200 字。
- 用量：每次模型成功调用 `recordUsage(id, 1, ceil(prompt/3), ceil(reply/3))` → `usage_daily` 累加；`canUseLlm` 以 `dailyCalls < dailyLlmCalls` 为准（按身份首会话时区当日）。

### 2.3 批量预取与回退

- `batchSize = clamp(floor(batchSize), 1, 12)`；当 `batchSize > 1` 且剩余段 `>1` 且未尝试过当前 cursor 时预取一批（最多 `batchSize` 段）。
- 整批成功：一次请求返回按 `seg` 编号的 JSON 行，逐段抽取结果再落写候选/事件；`batchCalls=1`、`batchSegments=段数`。
- 批缺段：缺失段回退为单段抽取；整批抛错：记 `batchAttempts`、随后逐段走 `extractWithModel ?? extractionWithRules` 回退；`batchMissing`/`batchCalls`/`batchSegments` 汇总进报告与审计。

### 2.4 降级与错误

- `extractWithModel` 返回 null/失败且 `llm` 存在 → 规则抽取并 `degraded=true` + `worseReason`（`budget` 优先于 `model`）。
- 判断：无模型结果且有事实且 `llm` 存在 → `judgeWithRules` 并 `worseReason`（`budget`/`judge`）。
- 叙事：模型叙事失败也走降级原因；`DEGRADE_LABEL` 与 `degradeReasons` 聚合。
- `maxRunSeconds`：滑窗循环前检查墙钟，超时 push `"达到单次整合时长上限，剩余片段留待下次"` 并 break；已处理部分照常提交（l0 标记、`consolidated_through`），未处理段保留；`resetSessionCounters` 在 `deferred` 时**保留 `token_count`**（`keepTokens=true`），全部完成才清零。
- 段内异常：`errors.push(msg)`、`degraded=true`、写 `deadLetter("consolidate-retry", payload, msg, now, dedupeKey="retry:<session>:<l0From>")`、写 `trace(operation="consolidate", error)`，并尽力插入降级事件（规则标题/摘要，无 `event_facts`），继续后续段。

### 2.5 写候选（`applyCandidate`）

- 偏好区：`instruction|preference` 或 `looksInstructional`；若引语归属为 `user` → `insertPreference` + `preference.write` 审计，返回 `{action:"created", id:-1}`；否则记 `attribution.defer.preference` 审计并把 `preference` 降为 `fact`。
- 判定：`judgeAgainst`（规则/模型给出 `duplicate|update|contradicts|unrelated` 与目标）以及修订目标 `findRevisionTarget`。
- `duplicate`：置信度取大、`boostedStability`、证据合并并 `lastSeen=now`、`sources` 去重追加、到期对账（`refine|shift && due` 记 `pendingDue`，`fill` 直接 `updateFactDue`）、`markAccessed`、`addFactAliases`。
- `update`：稳定度 `boostedStability(…, boost*1.5)`、`updateFactText`（标签、salience、base）、证据合并（`ttlPhrase/duePrecision`、归属字段）、`quoteEvidence` 校验、`previousPromisor` 变化时写 `promisorReplaced` 与 `attribution.rewrite` 审计、无命中行删归属键、到期对账/补全、`markAccessed`。
- `contradicts`：新建事实后加 `SUPERSEDES` 边；纠正标记或无法修订时旧事实标 `disputed`（weight .3）+ `CONTRADICTS` 边，否则旧事实标 `superseded`（`supersededBy`，weight .5）；槽位冲突同受该分支约束。
- `unrelated`：新建 fact（来源 `dialogue`、`tags=[domain, kind]`、`salience/base/stability/stabilityMax`、`ttl/expiresAt/dueFrom`、`sourceIds=[l0From,l0To]`、`evidence`、`aliases`、`slot`、`fromVisitor=identity.role==="visitor"`）。
- 印象/日记/叙事：印象 grounding 仅在 `locateSpeakers` 归属 `user` 时 `upsertImpression`（置信度 `min(.95, prev*.7+.3*.6+.05)`、`observations+1`）并 `impression.write` 审计，否则 `impression.refuse`；无印象时按偏好/关系事实播种（`seedImpression`，置信度 .35、`observations=1`，仅当日首次不存在时）；日记受 `diaryPerDay` 上限；叙事仅在 `fromModel && evidence >= narrativeEvidence && (无旧叙事 || 证据增量 >= narrativeEvidence)` 时重写（回复去空白后 ≤20 字丢弃，否则截 1200），旧版归档、保留最近 3 版。
- 事件：每段先写事件（`title/summary/domain/aliases/l0From..l0To/turnFrom..turnTo/salience/valence/arousal`，正文是否落 `body` 按 `bodyLimit/bodyMaxCover/bodyMinGain`），再 `insertEvent`、`assignL0Event`、`event_facts` 关联；审计 `memory.consolidate` 记录完整统计。

### 2.6 服务门面、容器与插件

- `createConsolidationService`：`consolidate(sessionId)` 重入时返回 `undefined`；会话不存在时 `ensureSession`（identity 缺省 `master`，时区 null）；身份缺失抛 `memory-loom-next: consolidation identity is missing`；`dueSessions()` 查 `sessionsDue(now, triggerTokens, idleMinutes)`（有未整合 l0 且 token 达阈值或空闲超时，按 `last_active_at` 升序最多 20）；`dueForSession` 判断存在 + 有 pendingL0 + token ≥ 阈值；`timezoneOf` 回退到部署时区。
- 容器：仅可写连接（`sqlite-rw`/`sqlite-compat-rw`）且 `consolidation.enabled` 装配；`memoryCapture.isDue` 复用同一 `consolidationStore` 判断（存在会话、`pendingL0(sessionId,1)` 非空、`tokenCount ≥ triggerTokens`）。
- 插件：`tickMaintenance` 为 `async`，顺序 maintain → intake refresh → backup → index rebuild → 整合；`evalReadOnly` 或 `ticking` 时整拍跳过；整合段遍历 `dueSessions()`，单会话异常只 `logger.warn("consolidation failed for ...")`；若报告 `degradeReasons.budget > 0`，按 `dayKey(now, timezoneOf(sessionId))` 每自然日只 warn 一次（文案含配额耗尽提示与 `memory_doctor` 指引）；`agent/turn-stopping` 调 `capture.completeTurn(sid)`，返回 true 时 `requestTick()`；定时器与 `requestTick` 均 `void tickMaintenance()`。

## 3. 验证记录

| 项 | 命令 | 结果 |
|---|---|---|
| 构建 | `node tools/build.mjs` / `node tools/build.mjs --check` | 149 源文件 / 298 产物；`--check` ✓（类型检查通过，未写产物） |
| 单测（Node 22.23.4） | `node tools/test.mjs` | **313/313**（24 文件，约 3.4s） |
| 单测（Node 24.22.1） | `"C:/Program Files/nodejs/node.exe" tools/test.mjs` | **313/313**（24 文件，约 3.0s） |
| 架构 | `node tools/architecture.mjs` | 文件 149，依赖边 596，**0 违规** |
| 快照（P6 适配器） | `node ../snapshot/verify.mjs --impl tools/snapshot-adapter-p6.mjs` | **pass=56 allowed=0 allowed-pending=0 fail=0** |
| 旧库基线 | `node ../snapshot/verify.mjs --impl <旧仓库>/lib/index.js` | **56/56** |
| 空白检查 | `git -c core.whitespace=cr-at-eol diff --check` | 无输出 |
| 旧仓库 | `git status --short` | 空（HEAD `cbe5ab8` 未改） |

### 新增测试用例（`test/p6-consolidate.test.mjs`，24 个）

1. 配置默认值逐键校验 + schema 边界（`maxRunSeconds ≥10`、`itemTimeoutSeconds ≥5`、`sampleK ≥3`、`diaryPerDay ≤10`、`retries ≤10`、`aliasCount ≤6`、`batchSize ≤12`、`minSecondary ≥2`）+ `validateLoomConfig` 报错文案。
2. `toTurnUnits`（领域识别/轮聚合）、`correctionMarker`、`reconcileDue`、`worseReason`、`DEGRADE_LABEL`、`isUserSaid`。
3. `segmentTurns`：空输入、样本不足/样本足/中位数取 bound、硬边界四类、二级分片与合并。
4. `parseJsonReply`/`parseJsonLines` 形态、`extractPrompt`/`extractBatchPrompt`/`judgePrompt` 文本。
5. `quoteMatches`、`locateSpeakers` 全部状态（`user`/`assistant`/`mixed`/`no_rows`/`no_quote`/`unlocated`/`partial`）、`attributionOf`、`quoteEvidence`、`extractionFromJson` 全分支、`slotFromModel`、`blendEmotion`。
6. 偏好区：instruction+user → preferences + `preference.write`；非用户引语 → 降级 fact + `attribution.defer.preference`；user 引语 preference 正常新建。
7. duplicate 及到期对账：合并/访问计数/stability；shift → `pendingDue.relation="shift"`；fill 直接更新 `expiresAt/dueFrom`；refine → `pendingDue.relation="refine"`。
8. update：文本/标签/salience/置信度/证据归属/引语校验/`promisorReplaced`/`attribution.rewrite` 审计。
9. contradicts：纠正标记 → `disputed` + `CONTRADICTS`/`SUPERSEDES` 边；普通矛盾 → `superseded` + `SUPERSEDES`；槽位冲突。
10. unrelated 新建（别名/证据/稳定度/标签）+ visitor 身份（`fromVisitor=true`、无引语归属）。
11. 规则路径端到端：报告字段、fact/event 行、`event_facts`、l0 标记、会话计数重置、审计 detail；二次调用全 0 不重复审计。
12. 仅助手行会话：l0 标记整合、报告全 0、不写审计。
13. 模型路径：路由 `provider/model` 透传、3 次请求 `maxTokens=[1200,600,500]`、提示词段落、fact/event/aliases/impression/diary/narrative（旧版归档、保留版本）、`usage_daily` 累计。
14. 降级：`dailyLlmCalls=0` 不调模型走规则并计 `budget`；模型全抛错计 `model` 且不产生 errors；抽取成功/判断抛错计 `judge`。
15. 叙事阈值：默认 12 证据不足时不发叙事请求；`narrativeEvidence=1` 但回复过短不插；`diaryPerDay=3` 已满不再追加。
16. 批量：整批命中（1 次批量请求）、批缺段回退单段、整批抛错回退逐段；统计字段正确。
17. `maxRunSeconds` 截止：超时错误、已处理段提交且 `token_count` 保留、`consolidated_through` 停在前段；第二次运行处理剩余段并清零 `token_count`。
18. 段异常：`insertEvent` 抛错 → errors/degraded、死信行 (`consolidate-retry`, `dead`, `attempts=0`, `dedupe_key`, `next_at`, payload)、trace 行、降级事件无 `event_facts`、l0 仍标记。
19. 印象拒收与播种：模型印象引语指向助手 → `impression.refuse` 且不改印象；无印象时用用户偏好事实播种（置信度 .35、`observations=1`）。
20. 服务门面：`dueSessions`/`dueForSession`/`timezoneOf`、并发防重入返回 `undefined`、自动 `ensureSession`。
21. `topicAnchor` 取最近用户轮锚点。
22. 插件 tick 端到端：两会话均整合、事件与审计、会话计数清零；禁用 `consolidation.enabled=false` 时跳过且容器 `memoryConsolidation===null`。
23. 配额 warn 每日一次（跨日重置/同日第二次不重复）、`turn-stopping` 到期触发、容器装配、eval 相 tick 跳过（无 snapshot 日志与 maintenance failed）。
24. 容器 `completeTurn` 的 `isDue`：达阈值返回 true、未达返回 false、`timezoneOf` 回退。

## 4. 已知差异与未决

- **未做**：日记文件镜像（旧 `syncDiary`/`diaryRoot`/`renderDiaryDay`）与 `diaryMirror.error` 告警未移植（数据库内 `diary` 正常写入）；`rebuildAliases` 仅保留在 import 链路，未在维护 tick 中调用（与旧版一致）；P8 v1–v12→v13 迁移与默认切换、两把 token 尺子统一；官方 A/S 仍缺 `BENCH22_DEEPSEEK_KEY_FILE`。
- **eval 相跳过方式**：新插件以 `evalReadOnly` 提前返回跳过整拍维护（旧版靠 `consolidation.enabled=false` 配置）；行为等价，测试覆盖。
- **契约约束**：`S-01` 墓碑未签不引入；`R-08` 维持有条件重开；`R-09` 两把 token 尺子并存（长期记忆注入硬顶 ≤2100）；`PR-01` 宿主认证留宿主主体验证。
- **归档**：`P6_CONSOLIDATE_FILES_2026-12-20.sha256`；同步更新 `ARCHITECTURE.md`、`REFACTOR_MASTER_PLAN`（v1.15）、`DECISION_REGISTER` 签字流水、`.workbuddy/memory/2026-12-20.md`，推送 `lingou-shao/my-misc-reloom`。
