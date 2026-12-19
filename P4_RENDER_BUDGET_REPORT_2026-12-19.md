# P4 渲染与预算接产品面（八区预算逐字对齐 T2 / 提示块逐字对齐 T5）· 2026-12-19

> 批次：`P4`（P4-1 渲染/预算与产品面提示块；随后 P5/P6/P8）
> 依据：负责人 2026-12-19 指令「继续继续」（承接 P3-B 报告 §5「P4（下一批建议）：渲染与预算接产品面」）；`REFACTOR_MASTER_PLAN_2026-12-17.md` §3 P4 行；`VALVE_DESIGN_2026-12-18.md` §7
> 状态：**P4 在新源码工作树完成并验证**（`_pkg-build/p0a1/next-src-6d11c44`，未 commit/push 源码）；旧仓库、`snapshot/**`、`golden/**` 未改。官方 A/S 仍缺 `BENCH22_DEEPSEEK_KEY_FILE`。

---

## 0. 结论

1. **产品面提示面在新分层内完整落地，文本逐字对齐旧版快照**：
   - 八区记忆块渲染（`surface/protocol/memory-block.ts`）逐字移植旧 `render.ts` 的 `renderMemoryBlock`：偏好→计划→中性计划→今天到期→事实→事件→主观（印象/日记）→自述/`drill`；沿用旧 `estimateTokens` 尺子（`domain/prompt/tokens.ts#legacyEstimateTokens`，CJK×0.65 + latin/4 + other×0.25 向上取整）与 `clip`，预算顺序/`factCursor` 续装/`pushWhole` 硬顶/超限 `clip(hard*1.6)` 与旧实现同规则。**不替换**为新阀门的 `HeuristicTokenCounter`（R-09 另案；两把尺子并存并在架构文档标注）。
   - 旧 `recall()` 完整移植为 `application/use-cases/product-recall.ts`（489 行）+ `domain/recall/*` 纯函数（5 文件 935 行）+ `ProductRecallSource` 端口；`SqliteProductRecallStore`（1253 行）对齐旧 store 方法（`pinnedFacts/searchFacts/slotFacts/recentFacts/searchEvents/recentEvents/overduePlans/openPlans/recentPlans/turnsAfterAt/markPlanNudged/getImpression/recentDiary/recentPreferences/searchPreferences/clockRuleRows/currentNarrative/countFacts/l0Range/countL0/termDf/quotesOnDay` 含 `rememberDue` 回填、`due-scan:<id>` meta 游标、`trace`、`personaZones`/`personaOverlays`）。只读连接或 `dueReadOnly` 时写方法经 `#writesDisabled()` 静默跳过；缺表（v13 未建 persona/arc 等）按空降级。
   - 钩子索引 `domain/prompt/hook-index.ts`（575 行纯逻辑）+ `SqliteHookIndex`（416 行；`loom_docs/loom_links/loom_hooks`、`rebuild/render/residentRows/hasResident/refAlive/gc/...`；只读连接写抛 `DataCorruption`）。
   - 提示块文本：`protocol`（1384B，T5-PROMPT-01）、`index-protocol`（365B，T5-PROMPT-02）、`persona:<sid>`（333B，T5-PROMPT-03：基础区 `zone ASC` + overlay 覆盖）、`hooks:<sid>`（674B，T5-PROMPT-04：首渲染 `rebuild` 写 14 行、二次读驻留不重写）、`memory:<sid>`（T2-BLOCK-01..04、T5-PROMPT-05、T5-PREFIX-02）。`toolPrefix` 改写走 `renameToolNames`（17 后缀，默认 `memory_` 直返）。
   - 插件 `memory-loom-next`（`src/host/dsh/plugin.ts`）在 `apply` 中注册 2 个全局 section（`protocol` order 930、`index-protocol` order 935）与每会话 3 块（`persona` section order 10、`hooks` context order 895 `required:true`、`memory` context order 900 `required:true`），全部 `interpolate:false`；每个块经 `guard`（异常 warn + 降级空串）+ 统一 `renameToolNames`。宿主 `systemPrompt` 特性探测（缺失则只跳过注册，不让插件崩溃）；仍**不注册任何工具**（P6）。
   - 配置 `LoomConfig` 扩充：`storage.mode` 新增 `"sqlite-compat-rw"`（只打开已有库、不建/不迁移/不 DDL；快照 fixture 副本/兼容写用；生产旧库仍 `sqlite-readonly`、新库 `sqlite-rw`）、`timezone`、`toolPrefix`、`prompt{personaOrder 10, protocolOrder 930, memoryOrder 900, indexOrder 895}`、`retrieval` 26 键（含 `dueTodayFestive`、`layerPenalty`）、`decay`、`emotion`、`index`（旧 indexDefaults 8 键）；`validateLoomConfig` 校验 `storage.path`/时区/`hardCapTokens ≥ budgetTokens`/`toolPrefix`。
2. **验证全绿**：
   - `node tools/build.mjs` → **82 文件**构建通过；`node tools/build.mjs --check` 类型检查通过。
   - `node tools/test.mjs` → **162/162 pass / 0 fail**（14 个测试文件；新增 `test/prompt.test.mjs` 13 条）；Node 24.22.1 复跑同为 **162/162**。
   - `node tools/architecture.mjs` → **82 文件 / 320 依赖边 / 0 违规**（R1–R8）。
   - 新快照适配器 `tools/snapshot-adapter-p4.mjs` → T2/T5 **11/11 PASS**（`pass=11 allowed=0 allowed-pending=0 fail=0 pending=45`，逐字节比较 `output.txt`、`effects.json`、`result.json`）。
   - 旧库对照 `snapshot/verify.mjs --impl <旧仓库>/lib/index.js` → **56/56 pass / 0 allowed / 0 fail**（含 `prompt-surface.json` 与 `search-sequences.json` 11 例）；旧仓库 `git status --short` 干净（HEAD `cbe5ab8`）。
3. **明确仍差的功能**：本批只把提示块 + 渲染/预算接到产品面，**基本功能重构仍未完成**：17 工具与宿主工具注册/认证（P6）、ARC/人设/身份合并与 v13 新写 persona/arc 表（P5）、v1–v12 → v13 迁移切换与默认启用（P8）未做；官方 A/S 未跑（缺 key）。

---

## 1. 实现改动（新源码工作树 `_pkg-build/p0a1/next-src-6d11c44`，29 文件含架构文档）

### 1.1 新增模块（26）

| 文件 | 行数 | 内容 |
|---|---:|---|
| `src/domain/prompt/policy.ts` | 98 | `PromptRecallPolicy`（locale/retrieval/decay/emotion 切片）与 `DEFAULT_PROMPT_RECALL_POLICY`：budget 2000、hardCap 3000、subjectiveShare .25、maxItems 20、residentPreferences 3、maxPlans 3、planNudgeDays 2、diaryShare .4、minScore .05、conflictPenalty .85、unconfirmedBelow .6、relaxMatch true、relaxBelow 3、relaxPenalty .55、relaxMinOverlap .25、slotMax 12、slotSimilarity .85、toneHint true、eventBodyWeight 0、clockRules true、clockMax 2、dueToday true、dueTodayMax 2、dueTodayFestive true、layerPenalty{fact 0,event .04,subjective .02,l0 .15}；decay{d 1,sInitial 30,floor .02,expiryHalfLifeDays 45}；emotion{l1Weight .5,subjectiveWeight 1,boost .18}（与旧 `defaultEngineConfig` 切片逐键同默认）。 |
| `src/domain/prompt/recall-types.ts` | 174 | `PromptLocale`、事实/事件/印象/日记/偏好条目类型、`PlanItem`（含 `PlanPending`）、`NeutralPlanItem`、`DueQuote`、`RecallDrill`、`RecallBlockResult`（八区 + `drill/coldStart/degraded/drilled`）。 |
| `src/domain/prompt/tokens.ts` | 25 | 旧 `estimateTokens` 逐字移植为 `legacyEstimateTokens`；`clip(text, maxChars)`（超长截 `maxChars-1` trimEnd + `…`）。 |
| `src/domain/prompt/tool-names.ts` | 43 | `DEFAULT_TOOL_PREFIX="memory_"`、`TOOL_SUFFIXES`（17 个：search/write/forget/settle/resolve/profile/persona/identity/expand/pack/index/doctor/attribution/demo/handoff/episodes/import）、`TOOL_PREFIX_PATTERN`、`renameToolNames(text, prefix)`（默认前缀直接返回）。 |
| `src/domain/prompt/hook-index.ts` | 575 | 钩子索引纯逻辑：`HookIndexOptions/DEFAULT_HOOK_INDEX_OPTIONS`（hooksBudget 300、maxHooks 16、minHookScore .3、expandBudget 4000、maxCharsPerPack 60000、rebuildMinutes 5、coldDays 7、includeAssistant true、locale zh）、`parseRef/normalizeRef/planHookRebuild/expandFooter/sliceByTokens/rangeLines/renderHookIndexBlock`。 |
| `src/domain/recall/rows.ts` | 177 | 旧 store 行类型（Fact/Event/L0/Impression/Diary/Preference/ClockRule/Narrative/PlanBuckets/Turn/L0Recall/TraceEntry 等）。 |
| `src/domain/recall/text-match.ts` | 207 | `compileMatch/compileLooseMatch/containment/aliasHit/overlapHit/rowText/eventText/solidToken/isThinToken/DUE_ASK/DUE_INTENT/DONE_MARK/UNDONE_MARK/SETTLE_MAX_CHARS/CHAIN_SCAN/CHAIN_WINDOW/SAME_EVENT_OVERLAP` 等（`tokensOf` 复用 `domain/extraction.ts`）。 |
| `src/domain/recall/ranking.ts` | 253 | `strength/expiryFactor/finalScore/hasNegation/detectConflict/disagrees/scanContradictions/normalize/scoreFact` 等旧打分/冲突/归一化。 |
| `src/domain/recall/clock.ts` | 154 | `clockNumber/clockMinute/clockPointsIn/clockNoteOf`。 |
| `src/domain/recall/plans.ts` | 144 | `planItem/planNeutralItem/planOutcomesOf`。 |
| `src/application/ports/product-recall.ts` | 75 | `ProductRecallSource` 接口（方法名对齐旧 store）；`quotesOnDay(identityId, at, timeZone, limit, festive)`、`trace(entry)`。 |
| `src/application/ports/prompt-surface.ts` | 22 | `PromptSurface{protocolText, indexProtocolText, personaText, hooksText, memoryText}`。 |
| `src/application/use-cases/product-recall.ts` | 489 | `recallProductMemory(deps, input)`：逐行等价旧 `recall()`（候选→严格/宽松匹配→打分/冲突→计划/到期/事件/主观/自述 → 预算装箱）；非只读时 `markPlanNudged`；`quotesOnDay` 异常 `degraded=true`；`onAccess` 记录命中 fact id；末尾 `store.trace`。 |
| `src/infrastructure/storage/product-recall-store.ts` | 1253 | `SqliteProductRecallStore(connection, {dueReadOnly?})`：全部旧 store 读方法、`quotesOnDay`（持久化 + overlay 双路径、`rememberDue` 回填、`due-scan:<id>` meta 游标、`l0_due` 只读降级）、`personaZones`（`ORDER BY zone ASC`）/`personaOverlays`、`lastUserText`、时区解析；写方法 `#writesDisabled()` 时静默跳过；缺表按空/跳过降级。 |
| `src/infrastructure/storage/sqlite-hook-index.ts` | 416 | `SqliteHookIndex(connection, options, now)`：只读连接不跑 DDL；`rebuild/render/residentRows/hasResident/identityOf/refAlive/orphanDocs/gc/body/rangeText/pack/noteAccess`；写方法只读抛 `DataCorruption`。 |
| `src/surface/protocol/copy.ts` | 168 | 旧固定文案（`KIND_LABELS/ZONE_LABELS/SECTION/TONE`）逐字。 |
| `src/surface/protocol/time-format.ts` | 274 | 旧 `render.ts` + `time.ts` 本地日期函数（`startOfLocalDay/shortDate/anchorRelativeTime/dueLabel` 等）。 |
| `src/surface/protocol/memory-block.ts` | 350 | `renderPersona(zones, overlays, locale)`、`renderMemoryBlock(result, policy, timezone, now)`、`withTone/factLine/planNeutralItem/planNeutralLine/planLine`；八区顺序、空区省略、预算收缩与旧版一致。 |
| `src/surface/protocol/protocol.ts` | 34 | `renderProtocol(locale)`（zh/en 逐字）。 |
| `src/surface/protocol/index-protocol.ts` | 21 | `renderIndexProtocol(locale)`（zh 等于 T5-PROMPT-02）。 |
| `src/surface/protocol/hook-index.ts` | 15 | 再导出 `renderHookIndexBlock` 等。 |
| `src/composition/prompt-surface.ts` | 138 | `promptRecallPolicyOf`、`hookIndexOptionsOf`、`createPromptSurface({config,store,hookIndex,clock,writable})`；时区解析 `store.timezoneOfSession → clock.timeZoneOf → 部署时区(config.timezone/机器)`；`hooksText` 在可写且无驻留行时 `rebuild`；`memoryText` 取 `lastUserText` → `recallProductMemory` → `renderMemoryBlock` → `store.trace(render, tokens=legacyEstimateTokens, budget, lines)`。 |
| `test/prompt.test.mjs` | 354 | 13 用例：配置默认/校验；`toolPrefix` 17 后缀；旧估算器/clip；`renderPersona`（T5-PROMPT-03）；T5-PROMPT-01/02 全局块；T5-PROMPT-04 hooks 首建 14 行/二次不重写；T2-BLOCK-01（facts nudged + l0_due 3 行）；T2-BLOCK-02（产品表零变更、sessions 6）；T2-BLOCK-04（`id-lin` l0_due 2 行）；预算 200/200（T2-BLOCK-03）与 `loom_` 改名（T5-PREFIX-02）；只读模式文本逐字相同且库字节零改动 + hooks 降级空；`storage.mode=none` 产品面为 null；假 ctx `apply` 接线（2 全局 + 每会话 3 块、order/required/interpolate、改名、dispose 注销）。 |
| `tools/snapshot-adapter-p4.mjs` | 119 | 快照测试适配器（不入 `src`）：直接组装 `SqliteProductRecallStore` + `SqliteHookIndex` + `createPromptSurface`（同容器装配）并统一 `renameToolNames`；`dispose()` 同步关连接（不动 runner 与生产异步生命周期契约）；配置把旧键形状翻译为 `LoomConfig`，存储固定 `sqlite-compat-rw`（只写 runner 的临时 fixture 副本）。 |

### 1.2 修改模块（3 + 文档）

| 文件 | 改动 |
|---|---|
| `src/composition/config.ts` | 新增 `timezone`、`toolPrefix`、`prompt`、`retrieval`（26 键）、`decay`、`emotion`、`index` 切片与 `storage.mode="sqlite-compat-rw"`；导出 `validateLoomConfig`（storage.path 非空、时区合法、`hardCapTokens ≥ budgetTokens`、`toolPrefix` 正则）。 |
| `src/composition/container.ts` | 启动先 `validateLoomConfig`；`compatConnection` 支持 `sqlite-compat-rw` 可写打开已有库（`openExistingDatabase(readOnly:false, knownSchemaVersions: READABLE_SCHEMA_VERSIONS)`）；装配 `SqliteProductRecallStore`、`SqliteHookIndex`、`createPromptSurface` 并挂到 `LoomNext.promptSurface`（nil 存储为 null）；异常/`dispose` 关闭 `compatConnection` 并计入 `compatConnectionClosed`。 |
| `src/host/dsh/plugin.ts` | 重写为 P4 产品面入口：`name="memory-loom-next"`、`inject=[]`、`Config=LoomConfig`；`apply` 校验 → `createLoomNext` → `runtime.start`（失败 dispose 后 rethrow）→ 注册 2 全局块 + 监听 `agent/created`/`agent/disposed` + 可选 `agents.list()` 兜底加上已存在会话的 3 块；所有块 `interpolate:false`、`guard` 降级、`renameToolNames`；`ctx.effect` 注销全部块后 `void loom.dispose()`。不注册工具。 |
| `src/index.ts` | 导出 `validateLoomConfig`、`PromptSurface`、`recallProductMemory`。 |
| `ARCHITECTURE.md` | 标题/目录/集中点/§4 更新到 P4 后；补 `domain/prompt/*`、`domain/recall/*`、`surface/protocol/*`、`product-recall` 端口/用例、`SqliteProductRecallStore`、`SqliteHookIndex`、`composition/prompt-surface.ts`；标注两把渲染尺子并存；未实现项改为 P5/P6/P8。 |

> **关于 diff 归档**：本批开工前未另存 `P4_BASELINE_BEFORE_*.diff`（源码工作树本身不 commit/push，且 repo HEAD 仍是抽取初稿 `98f1f18`，不含 P1–P3 基线），故不生成易误导的「相对 HEAD」diff。本批字节状态统一以 `P4_FILES_2026-12-19.sha256` 与上表固定；未改旧仓库、`snapshot/**`、`golden/**`。

---

## 2. 阶段退出验收对照（`REFACTOR_MASTER_PLAN` §3 P4 行）

| 验收项 | 结果 | 证据 |
|---|---|---|
| 记忆块与快照 T2 逐字节相同（含标点与空行） | **PASS** | `T2-BLOCK-01`（1653B，含 nudged_at/l0_due 副作用）、`T2-BLOCK-02`（137B 仅自述区，产品表零变更）、`T2-BLOCK-03`（676B，预算 200/200）、`T2-BLOCK-04`（823B，`id-lin` l0_due 2 行）；`verify.mjs --only` 逐字节比 `output.txt`/`effects.json`/`result.json` |
| 提示词块（T5）逐字一致 | **PASS** | `T5-PROMPT-01`（1384B protocol）、`02`（365B index-protocol）、`03`（333B persona 含 overlay）、`04`（674B hooks，`loom_hooks` 14 行 `updated_at=1768449600000`）、`05`（memory）、`T5-PREFIX-01`（`toolPrefix:'loom_'` 协议改名）、`T5-PREFIX-02`（记忆块改名） |
| 不改文案/分区顺序/白名单 | 满足 | 未改 `snapshot/**`、`golden/**`；11 条 `allowed=0 allowed-pending=0` |
| 新源码分层与构建 | **PASS** | `tools/build.mjs --check` 通过；`tools/build.mjs` 82 文件；`tools/architecture.mjs` 82 文件/320 边/0 违规 |
| 单测覆盖 | **PASS** | `test/prompt.test.mjs` 13 条；全套 162/162（Node 22.23.4 与 24.22.1 各一次） |
| 旧库行为无回归 | **PASS** | 旧库 `lib/index.js` 快照 56/56；旧仓库 `git status` 干净 |

### 2.1 快照命令与输出摘要

```text
cd _pkg-build/p0a1
node snapshot/verify.mjs --impl next-src-6d11c44/tools/snapshot-adapter-p4.mjs \
  --only T2-BLOCK-01,T2-BLOCK-02,T2-BLOCK-03,T2-BLOCK-04,T5-PROMPT-01,T5-PROMPT-02,T5-PROMPT-03,T5-PROMPT-04,T5-PROMPT-05,T5-PREFIX-01,T5-PREFIX-02
→ PASS ×11；summary: pass=11 allowed=0 allowed-pending=0 fail=0 pending=45
→ fixture=7dcf2c302bf6e31da2c9848c7b54e9656641ab8d7d506636815744d23a43cf7f；allowlist=801086f0910e1f2837106248fe6d531441ee09f652e7fc89e0ef60c3ba303f3f

node snapshot/verify.mjs --impl <旧仓库>/lib/index.js
→ 56/56（含 prompt-surface.json、search-sequences.json 11 例）；fail=0
```

### 2.2 测试/构建数字

| 检查 | 命令 | 结果 |
|---|---|---|
| 构建 | `node tools/build.mjs` | 82 文件 |
| 类型检查 | `node tools/build.mjs --check` | ✓ 通过（未写产物） |
| 全套单测（Node 22.23.4） | `node tools/test.mjs` | 162/162（14 文件，1372ms） |
| 全套单测（Node 24.22.1） | `"C:/Program Files/nodejs/node.exe" tools/test.mjs` | 162/162（14 文件，1411ms） |
| 架构 | `node tools/architecture.mjs` | 82 文件 / 320 边 / 0 违规 |

---

## 3. 设计取舍与已知差异（记录在案）

1. **两把 token 尺子并存**：产品面渲染（`memory:<sid>`）为逐字节对齐快照，继续用旧 `estimateTokens`（`legacyEstimateTokens`）；新阀门（`compile-context` / `HeuristicTokenCounter`）保持独立，R-09 的 2100 硬顶不动。默认 `retrieval` 旧值 `budgetTokens=2000 / hardCapTokens=3000` 属产品面旧口径，与 R-09 阀门硬顶 2100 不冲突（两条路径未合并，P8 默认切换时再统一复核）；负责人「≤2150 不管」口径不变。
2. **`storage.mode="sqlite-compat-rw"`**：为快照/兼容写提供「只打开已有库、不建库/不迁移/不 DDL」的可写模式；`SqliteProductRecallStore` 在只读连接或 `dueReadOnly` 下静默跳过写且文本逐字不变（只读用例验证整库字节零改动）。生产旧库仍只读（G-02）；新写库仍 `sqlite-rw`（只 v13）。
3. **不移植 `ensureSession` 副作用**：旧插件取会话上下文可能建会话行；新 `memoryText` 改用 `store.lastUserText(identityId)`，不产生建会话写入（T2-BLOCK-02 产品表零变更依赖此点）。
4. **只读模式下 hooks 块为空**：无写权时不 `rebuild`（避免只读写失败），返回空字符串并由宿主过滤；可写模式首次渲染重建 14 行、二次读驻留不重写。
5. **v13 新写 schema 尚未建 persona/arc 表**：`personaZones`/`personaOverlays` 对缺表降级空/`[]`；`persona:<sid>` 在纯 v13 新库上为空串。属 P5。
6. **工具仍未注册**：`memory-loom-next` 不注册 17 个工具，`adapter.call` 一律 `SNAPSHOT_NO_TOOL`；工具文本（含 `renameToolNames`）与宿主认证属 P6。
7. **快照适配器 `dispose()` 同步**：仅测试适配器为配合 runner 同步 dispose + 立即删临时目录而同步关连接；生产 `LoomNext.dispose()` 保持 P0-C 异步生命周期（先停队列再关连接），未改契约。
8. **人设/印象/日记/自述读取沿用旧只读路径**：仅覆盖旧库已有数据与 overlay 读取；不生成新叙事/印象/日记（无模型生成，属 P5/P6 范围）。

---

## 4. 未做 / 下一步

- **P5（下一批建议）**：ARC 归档 + 人设/身份合并/删除、v13 新写 schema 的 persona/arc 表、`S-01`/`S-02` 结论落地（当前新库上 persona 块为空串的唯一原因）。
- **P6**：17 个 `memory_*` 工具（含 `memory_search/write/forget/settle/resolve/expand/pack/index/...`）与宿主认证/授权接线；补全 T1 快照面。
- **P8**：v1–v12 → v13 迁移与默认路径切换（同时统一两把 token 尺子与 2100/3000 口径）。
- 官方 dev 主榜/自然榜仍待 `BENCH22_DEEPSEEK_KEY_FILE`；`R-08` 维持有条件重开；`PR-02`/`S-09`/`S-11`/`S-12` 未决；采集 token 校准（网关 `usage.prompt_tokens`）。
- 未改旧仓库、`snapshot/**`、`golden/**`；源码工作树不 commit/push（仅本报告与清单归档到 `lingou-shao/my-misc-reloom`）。

---

## 5. 交付清单

- 新源码工作树 P4 改动（29 文件，哈希见 `P4_FILES_2026-12-19.sha256`）：
  - 新增：`src/domain/prompt/{policy,recall-types,tokens,tool-names,hook-index}.ts`、`src/domain/recall/{rows,text-match,ranking,clock,plans}.ts`、`src/application/ports/{product-recall,prompt-surface}.ts`、`src/application/use-cases/product-recall.ts`、`src/infrastructure/storage/{product-recall-store,sqlite-hook-index}.ts`、`src/surface/protocol/{copy,time-format,memory-block,protocol,index-protocol,hook-index}.ts`、`src/composition/prompt-surface.ts`、`test/prompt.test.mjs`、`tools/snapshot-adapter-p4.mjs`。
  - 修改：`src/composition/config.ts`、`src/composition/container.ts`、`src/host/dsh/plugin.ts`、`src/index.ts`、`ARCHITECTURE.md`。
- 根文档更新：`REFACTOR_MASTER_PLAN_2026-12-17.md`（v1.8）、`DECISION_REGISTER_2026-12-17.md`（P4 签字流水）、`VALVE_DESIGN_2026-12-18.md` §7、`.workbuddy/memory/2026-12-19.md`。
- 清单：`P4_FILES_2026-12-19.sha256`（本报告 + 根文档 + P4 源码文件 + 快照适配器 + 架构文档）。
