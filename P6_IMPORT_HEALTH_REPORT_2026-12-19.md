# P6 收尾：memory_import 完整链路 / prompt health / 可导入通知 —— 交付报告（2026-12-19）

> 范围：补齐 P6 剩余项。`memory_import` 完整清单→预览→确认写入→忽略→补别名（含 `rebuildAliases` 模型批量补别名与当日预算）；提示块健康（连续失败 3 次 `degradeNotice`、每会话最多 3 轮 `intakeNotice`、`memory_doctor` 的 prompt 块行）；`refreshIntake` 6 小时扫描节流与 meta（`intake.scan/scanAt/dismissed/imported`）；`src/index.ts` 导出。
> 不含（后续）：P8（v1–v12→v13 迁移、默认切换、两把 token 尺子统一）；宿主 LLM 流式桥（`ctx.get("llm")` → `LanguageModel`，当前仅 `overrides.llm` 注入用于测试/适配器）；backup 与整合 tick；官方 A/S（仍缺 `BENCH22_DEEPSEEK_KEY_FILE`）。

## 0. 结论

- **`memory_import` 全链路移植完成**（按旧 `lib/index.js` 18702–18833 逐分支、逐字文案）：
  - `domain/intake.ts`：外部记录归一（`normalizeIntakeRows` 过滤太短/密钥/过长截 400 字+`…`/已收回；`intakeKindOf` 映射未知时回落 `parseKind`，如「我习惯…」判 `preference`）、`planIntake`（现库 facts+preferences 文本与批内去重、旧计划降 `fact` 且 `wasPlan`、`detectDomain`/`readEmotion`）、`importedStability`、`intakeSpread`、`intakeCallEstimate`、`aliasBackfillPrompt`、`parseJsonReply`。
  - `application/ports/intake.ts`（139 行）：`IntakeMeta`、`IntakeConfig`、`IntakeStore extends FactWriteStore`、`AliasCompleter/AliasRebuildResult`、`IntakeWriteResult`、`MemoryIntake` 门面。
  - `application/use-cases/intake.ts`（425 行）：`intakeMetaOf`、`pendingIntakeOf`（扫描清单剔除 dismissed 与已导入指纹）、`refreshIntake`（非强制按 6h 节流；强制扫描写 `intake.scanAt`/`intake.scan`，异常保留旧值）、`planIntakeForStore`（facts 5000 条 + preferences 文本）、`writeIntake`（`ensureMaster`；instruction 先写 `attribution.defer.preference` 审计并 `deferred++`；`insertFact` source=`import:${plugin}`、tags `[domain,kind,plugin]`、confidence 0.6、evidence `importedFrom/importedAt/originalAt/wasPlan/externalId/promisor=unknown/promisorBasis=external_import`；外部 tags 经 `updateFactText` 进 `tags` 与 `tokens`；`preferences` 恒 0（D1-F3-R1）；写 `intake.import` 审计）、`recordImported`（按 path 记 `{at,fingerprint,rows,duplicates}`）、`dismissIntake`（`intake.dismissed` 去重追加 + `intake.dismiss` 审计）、`rebuildAliases`（`aliasCount<=0`→`disabled`；无 completer→`no-model`；`wanted = clamp(limit ?? 60, 1, 400)`；每批 12 条、`dailyCalls >= dailyLlmCalls`→`budget`；`withTimeout(itemTimeoutSeconds*1e3)` 超时/异常→`failed`；成功 `addUsage(… calls 1, input/prompt/3, output/3)`；`cleanAliases` + `updateFactAliases` 写 `filled`；最后统计缺别名剩余）、`createIntakeService`（注入 scan/entryAtPath/readSource/complete/timeZoneOf/identityTimezone，应用层不碰 IO）。
  - `infrastructure/storage/intake-scan.ts`（500 行）：完整只读源读取——`intakeFormatOf`/`intakePluginFor`、`scanIntakeEntries(dbPath)`（同目录/IDE 常见位置扫描 `memory*`/JSON/JSONL/SQLite，含 SQLite 候选表枚举与 `INTAKE_SKIP_TABLE`、`memories`/`facts` 文本列探测）、`readIntakeSource(entry, limit)`（JSON 数组/`{memories|facts|items}`/JSONL/纯文本行/`<due-scan>`/SQLite 多表，逐条保真与错误 note）、`intakeEntryAtPath`（读不到/非文件文案逐字）。
  - `infrastructure/storage/sqlite-fact-writer.ts`（381 行）：`SqliteFactWriteStore implements IntakeStore`——`getMeta/setMeta`、`ensureMaster`、`factTextsForIdentity`、`preferenceTexts`、`updateFactText`（保留旧 subject/attr/value 三元组并按 slot 更新、`tokens=indexText(text+tags)`、`alias_tokens` 同刷）、`updateFactAliases`、`factsMissingAliases/countFactsMissingAliases`、`dailyCalls/addUsage`（`usage_daily` upsert 累加）。
  - `infrastructure/storage/product-recall-store.ts`：新增 `sessionRoute`（读 `sessions.last_provider/last_model`）与 `firstSessionTimezone`（身份最近会话时区，补别名预算按该时区 `dayKey`）。
  - `surface/tools/import-tool.ts`（284 行）：`renderIntakeList`/`renderIntakePreview`（首行格式与大小/修改时间、按类型/领域 spread、跳过行、旧计划、要求进常驻区提示、检索别名与预算行、confirm/dismiss 提示）、`renderIntakeDone`（已导入计数/跳过重复/源文件未动/未补别名提示）、`renderAliasReport`（disabled/no-model/budget/failed/done/剩余）、`runImportTool`（裸调清单、`aliases===true && !hasSelector` 只补别名、`path` 解析与错误文案、`source` 越界、`dismiss`、`readSource` 失败、`total===0`、预览、全零 `accept` 的 why 列表、`write + recordImported + aliases` 拼接）。
  - 配置 `consolidation.itemTimeoutSeconds`（`z.natural().min(5).default(30)`）；容器注入 `complete`（仅 `overrides.llm` 存在时映射 `LanguageModel.complete`，否则 null→`no-model`）；`tool-service.ts` 的 `import` 分支接 `runImportTool`（`intake===null` 时无选择器仍走只读清单，带选择器抛只读错误）；`snapshot-adapter-p6.mjs` 装配 intake adapter 并接 `runImportTool`。
- **prompt health / 可导入通知**：
  - `application/use-cases/prompt-health.ts`（99 行）：`PROMPT_LABELS=(persona,hooks,memory)`、`PROMPT_NOTICE_AFTER=3`；`noteFailure` 计数、error `clip(…,160)`、`warnedAt` 60 秒限流；`noteSuccess` 清该 label；`degradeNotice` 取 `count` 最大者、names 按 label 顺序 `/` 拼接、中英文逐字（带前导 `\n\n`）；`clear`；同时实现 `DoctorPromptHealth.get`。
  - `application/use-cases/intake-notice.ts`（71 行）：`createIntakeNoticeTracker({pending, locale})`——过滤 `rows===null`；按 `${path}:${bytes}:${mtime}` 签名变更重置 `{turn, shown:1}`；同 turn 重复渲染不累加；`shown > 3` 静默；`detail` 编号与行数；`example` 单条为 `1`，多条为 `清单里的编号`；中英文逐字（带前导 `\n\n`）。
  - `host/dsh/plugin.ts`（608 行）：三块提示词统一经 `guardPrompt`（success 记成功并仅在 `memory` 块追加 `degradeNotice + intakeNotice`；failure 记失败并仅 `memory` 块吐降级文案去掉前导换行）；`agent/disposed` 清 `turns/promptHealth/intakeNotice`；`agent/turn-stopping` 缺失附着时兜底 `attachAgentFn`；维护 tick 在 `maintenance.maintain()` 后调 `memoryIntake.refresh()`（eval 已提前 return）；启动强制扫描 `refresh({force:true})` 并 `info` 记录文件 basename 列表；清理/维护日志字段不变。
  - `surface/tools/doctor.ts` + `composition/tool-service.ts`：`runDoctorTool({doctor, promptHealth})` → `diagnose(sessionId, {promptHealth})`，`memory_doctor` 显示 `本轮三块都读到了` / `label 连续 N 次（error）` 与 ≥3 次时维护者提示、未满 3 次时 `（未到 3 次，暂不告警）`。
  - `src/index.ts`（255 行）：补导出 intake/prompt-health/intake-notice 用例、类型与工厂。
- **验证**：构建 **137 源文件 / 274 产物**，`build --check` 通过；架构 **137 文件 / 541 边 / 0 违规**；单测 **285/285**（22 文件；Node 22.23.4 与 24.22.1 各一次；新增 `test/p6-import.test.mjs` 11 用例）；快照适配器 `snapshot-adapter-p6.mjs` **56/56 PASS**（allowed=0/fail=0）；旧库基线 **56/56**；旧仓库 `git status --short` 空（HEAD `cbe5ab8`）；源码工作树 HEAD 仍 `98f1f18`（未 commit/push）；`git -c core.whitespace=cr-at-eol diff --check` 无输出。
- 未决不变：`S-01` 墓碑未签不引入；`R-08` 维持有条件重开（官方 A/S 仍缺 `BENCH22_DEEPSEEK_KEY_FILE`）；`R-09` 两把 token 尺子并存；`PR-01` 宿主认证沿用 `exec.agent.id` 留宿主主体验证；P8 与宿主 LLM 桥未做。

## 1. 改动文件

### 新增

| 文件 | 行数 | 职责 |
|---|---|---|
| `src/application/ports/intake.ts` | 139 | 导入与别名端口：`IntakeMeta`/`IntakeConfig`/`IntakeStore`/`AliasCompleter`/`AliasRebuildInput/Result`/`IntakeWriteResult`/`MemoryIntake` |
| `src/application/use-cases/intake.ts` | 425 | 导入用例：meta/pending/refresh/plan/write/record/dismiss/`withTimeout`/`rebuildAliases`/`createIntakeService` |
| `src/application/use-cases/prompt-health.ts` | 99 | 三提示块连续失败计数、60 秒告警限流、降级文案（zh/en）、clean |
| `src/application/use-cases/intake-notice.ts` | 71 | 可导入通知计数：签名重置、每会话 3 轮上限、rows=null 跳过、zh/en 文案与工具调用示例 |
| `src/domain/intake.ts` | 434 | 外部记录归一/过滤/截断、kind 映射与 `parseKind` 回落、去重计划、旧计划降级、别名回填 prompt 与 JSON 解析 |
| `src/infrastructure/storage/intake-scan.ts` | 500 | 只读扫描与读取源文件（JSON/JSONL/纯文本/SQLite 多表候选）、路径条目构建与文案 |
| `src/infrastructure/storage/sqlite-fact-writer.ts` | 381 | `SqliteFactWriteStore implements IntakeStore`：meta/身份/文本/别名/缺别名查询/日用量 SQL |
| `src/surface/tools/import-tool.ts` | 284 | `memory_import` 完整文本面与分支（清单/预览/确认/忽略/别名报告） |
| `test/p6-import.test.mjs` | 693 | 11 个用例：全分支导入+DB 断言、dismiss/错误文案、空文件指纹、四种格式源只读、全零 accept、补别名五态+usage_daily、confirm+aliases、prompt health tracker、doctor prompt 块、intake notice tracker、插件集成（启动扫描+3 轮通知+前缀改写+dismiss） |

### 修改

| 文件 | 改动 |
|---|---|
| `src/domain/extraction.ts` | 抽取工具复用对齐（`indexText`/`containsSecret`/`parseKind` 等供导入链路调用） |
| `src/infrastructure/storage/product-recall-store.ts` | 新增 `sessionRoute`（last_provider/last_model）与 `firstSessionTimezone`（身份最近会话时区） |
| `src/composition/config.ts` | `consolidation` 增 `itemTimeoutSeconds`（min 5，默认 30） |
| `src/composition/tool-service.ts` | `intake`/`promptHealth` 注入、`import` 分支走 `runImportTool`（无 intake 时清单/只读拒绝）、`doctor` 传 `promptHealth` |
| `src/composition/container.ts` | 装配 `memoryIntake`/`promptHealth`/`intakeNotice`，`complete` 仅在 `overrides.llm` 时映射 `LanguageModel.complete`，导出三者 |
| `src/host/dsh/plugin.ts` | `guardPrompt` 三块接线、`turns` 上移、`attachAgentFn` 兜底 attach、`agent/disposed` 清理、维护 tick 调 `refreshIntake`、启动强制扫描与 info 日志 |
| `src/surface/tools/doctor.ts` | `DoctorToolContext.promptHealth` 透传到 `diagnose` |
| `src/index.ts` | re-export intake/prompt-health/intake-notice 用例、类型与工厂 |
| `tools/snapshot-adapter-p6.mjs` | 装配 intake adapter，`import` 分派接 `runImportTool` |
| `test/p6-import.test.mjs` | 测试修正：按旧语义对齐 `preference` 分类与 `writeIntake` audit facts=4、扫描节流下先裸调重扫、`degradeNotice/intakeNotice` 前导 `\n\n`、doctor prompt 行顺序与 `未到 3 次` 分支、告警限流测试时钟起点 1_000_000 |

## 2. 行为与设计要点

- **扫描节流**：与旧版一致，带 `source/path` 选择器的调用不重扫（`force:false`），裸调 `memory_import` 或维护 tick 到期才重扫；因此在 6 小时内改写源文件后，需要一次裸调才能看到新指纹（测试已覆盖并按旧语义断言）。
- **写入口径**：`writeIntake` 返回 `facts = accept.length - preferences` 且 `preferences` 恒 0（D1-F3-R1），故 `intake.import` 审计 `facts` 为全部写入条数（含 instruction 降级条与 preference 条）；预览行的「检索别名：这 N 条」N 为非 instruction 数量，而确认后「这 N 条还没有别名」N 为 `written.facts`。
- **别名补全**：仅当注入 `overrides.llm` 时可用；每批 12 条、`maxTokens 800`、`temperature 0`，请求透传 `signal`（`withTimeout` 控制 `itemTimeoutSeconds`）；`maxTokens` 与 prompt 首行「给下面 N 条记忆各补 3 个检索别名」由 `aliasBackfillPrompt` 生成；成功写 `aliases`、`alias_tokens` 与 `tokens`（含 tags），并按 `usage_daily` 累加 calls/input_tokens/output_tokens（按 prompt/3、reply/3 向上取整）。
- **提示块健康**：失败告警限流按 60 秒窗口（`now - warnedAt > 60_000`，真实纪元时钟下首次即告警）；`degradeNotice` 与 `intakeNotice` 自带前导 `\n\n`，失败路径去掉前导换行避免破坏空块拼接；`memory_doctor` 的 prompt 行按 `persona/hooks/memory` 顺序用 `；` 连接，`worstCount >= 3` 走 `bad` + 维护者提示，否则走 `info` + `（未到 3 次，暂不告警）`。
- **可导入通知**：签名含 path/bytes/mtime，文件集合变化重新计 3 轮并重置 `shown=1`；同一 turn 重复渲染不消耗次数；`rows === null`（读不出来）不在提示块提问，但仍留在 `memory_doctor` 与清单里。
- **eval 只读**：启动强制扫描与维护 tick 的 `refreshIntake` 均在 `evalReadOnly` 下跳过；工具层 `memory_import` 的只读语义沿用既有闸门/无 intake 分支。

## 3. 验证记录

| 项目 | 命令 / 结果 |
|---|---|
| 构建 | `node tools/build.mjs` → 274 产物；`node tools/build.mjs --check` → ✓ |
| 单测（Node 22） | `node tools/test.mjs` → **285/285**（22 文件，3.4s） |
| 单测（Node 24） | `"C:/Program Files/nodejs/node.exe" tools/test.mjs` → **285/285**（22 文件，3.9s） |
| 架构 | `node tools/architecture.mjs` → 文件 137，依赖边 541，**0 违规** |
| 快照（P6 适配器） | `node ../snapshot/verify.mjs --impl tools/snapshot-adapter-p6.mjs` → **pass=56 allowed=0 allowed-pending=0 fail=0** |
| 旧库基线 | `node ../snapshot/verify.mjs --impl <旧仓库>/lib/index.js` → **56/56** |
| 空白检查 | `git -c core.whitespace=cr-at-eol diff --check`（源码工作树）→ 无输出 |
| 旧仓库 | `git status --short` 空，HEAD `cbe5ab8` |
| 未触碰 | `snapshot/**`、`golden/**`、旧仓库源码；源码工作树 HEAD 仍 `98f1f18`（未 commit/push） |

## 4. 已知差异与未决

- **未做**：P8（v1–v12→v13 迁移与默认切换、两把 token 尺子统一）；宿主 LLM 流式桥（`ctx.get("llm")` → `LanguageModel`，当前补别名仅在测试/适配器注入 `overrides.llm` 时可用，真实宿主默认 `no-model` 文案）；backup 与整合 tick；官方 A/S 读数（缺 `BENCH22_DEEPSEEK_KEY_FILE`）；`S-01` 墓碑未签不引入；`R-08` 有条件重开；`PR-01` 宿主认证留在宿主主体验证。
- **`memory_import` 边界**：`scanIntakeEntries` 的路径集合与旧版一致（按旧 `scanIntake` 移植）；`intake.imported`/`intake.scan` 损坏时回落空对象/空数组；`recordImported` 的 `setMeta` 异常按旧版吞掉不影响已写入事实（写库先于记录指纹）。
- **测试/实现未发现额外缺陷**：本轮 11 条测试初跑 5 条失败均为测试期望错误（分类/审计计数口径、扫描节流前置裸调、前导换行、doctor 行聚合、时钟起点），修正断言后全绿；未改实现逻辑。
