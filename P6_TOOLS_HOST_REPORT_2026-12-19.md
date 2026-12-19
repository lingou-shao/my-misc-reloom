# P6 工具注册 / 宿主认证 / L0 捕获 / testMode 闸门 —— 交付报告（2026-12-19）

> 范围：P6 主链路。把 17 个 `memory_*` 工具注册到宿主工具表（参数 schema/描述/返回文本统一 `toolPrefix` 改写，无 agent 会话拒绝）、宿主 `session/event` 的 L0 捕获与 `arc_l0` 链接、`testMode` 配置与 eval 只读闸门（复制隔离库 + 写类工具拒绝 + `memory_index` action 白名单）、`l0.maxCharsPerMessage` 脱敏/截断与 `surface/tools/*` 文本面接到新用例。
> 不含（后续）：`memory_import` 完整预览/确认/别名/忽略（`source/path/confirm/dismiss/aliases` 仍占位拒绝）、prompt health 提示（degradeNotice/intakeNotice）、eval 下宿主自动扫描、P8 v13 迁移与默认切换。

## 0. 结论

- **17 工具注册**：`surface/tools/schemas.ts` 固化旧版 17 个工具的 name/description/parameters（逐字，含 enum/items/required）；`composition/tool-service.ts` 按后缀分派到新用例与文本面；`host/dsh/plugin.ts` 用真实 `defineTool` 注册（输出 string 文本块）。未打开可写/兼容库（`toolService === null`）时不注册任何工具。
- **宿主认证与参数改写**：工具执行取 `exec.agent.id` 作会话身份；缺失 agent 抛 `memory-loom: this tool needs an agent session`。注册名、description、参数 description、返回文本与 eval 拒绝文案全部经 `renameToolNames(…, toolPrefix)`；`plugin.inject` 改为 `["tools","systemPrompt"]`（与旧版一致，真实 cordis 装配测试通过）。
- **宿主 L0 捕获**：`session/event` 在归档捕获（P5-B）之后按旧语义处理 `turn/start`（记 turn）、`request/context`（`noteRoute` 写 `sessions.last_provider/last_model`）、`compaction/start`（`PRAGMA wal_checkpoint(PASSIVE)`）、`user/message`（仅 `data.source.kind === "user"`）与 `assistant/message`；文本先 `redactSecrets` 再按 `l0.maxCharsPerMessage` 截断并附 `TRUNCATION_NOTE`，写 `l0`（`tokens`：长度 >8000 置空，否则 `indexText`）、`l0_due`（`rememberDue`）、会话计数与身份计数；`id > 0` 且归档可用时按 `(session_id, seq)` 写 `arc_l0`；访客按 `visitorPurgeHours` 写 `purge_at`；`tool` 来源不入 L0。`agent/turn-stopping` 触发 `completeTurn`（本轮 `turn_count += 1`）。
- **testMode**：`config.testMode{enabled=false, mode:"auto"|"eval"|"ingest", readOnly=true, path:""}`。`eval` 用 `VACUUM INTO` 复制到系统临时目录 `memory-loom-eval-*` 的 `loom.db` 并只读打开；`ingest` 空 path 建 `memory-loom-ingest-*` 一次性 v13 库（`opensNewDatabase` 映射 `storage.mode=sqlite-rw`），给定 path 自动建父目录；源库与产品库同文件通过 `realpath + dev/ino`（Windows 折大小写）识别并拒绝启动；工作副本在容器关闭连接后清理（目录/`loom.db`/`-wal`/`-shm`/`-journal`），启动失败同样清理。
- **eval 只读闸门**：白名单后缀 `search/expand/index/doctor/episodes/attribution` 放行，其余工具 `execute` 返回逐字拒绝文案；`memory_index` 只允许 `action="search"|"view"`（`view` 只读驻留不触发重建），其余 action 返回逐字拒绝文案；eval 下维护 tick 整段跳过。`memory_index` 内核新增 `readOnly` 选项（`view` 无驻留行时不 rebuild）。
- **验证**：构建 **133 源文件 / 266 产物**，`build --check` 通过；单测 **274/274**（21 文件；Node 22.23.4 与 24.22.1 各一次）；架构 **133 文件 / 517 边 / 0 违规**；快照适配器 `snapshot-adapter-p6.mjs` **56/56 PASS**（allowed=0 / fail=0）；旧库基线 **56/56**；旧仓库干净（HEAD `cbe5ab8`）；源码工作树 HEAD 仍 `98f1f18`（未 commit/push）。
- 未决不变：`S-01` 墓碑未签不引入；`R-08` 维持有条件重开（官方 A/S 仍缺 `BENCH22_DEEPSEEK_KEY_FILE`）；`R-09` 两把 token 尺子并存；宿主认证沿用旧口径（`exec.agent.id` → 会话身份回落 master，`PR-01` 留在宿主主体验证）。

## 1. 改动文件

### 新增（源码 7 个 + 测试/适配器 2 个）

| 文件 | 行数 | 职责 |
|---|---|---|
| `src/domain/message-text.ts` | 84 | 纯文本工具：`TRUNCATION_NOTE(kept,total)`、`redactSecrets`（私钥/`sk-`/`rk-`/`pk-`/`gh*_`/`AKIA`/`Bearer`/password/secret/token/api_key 赋值/手机号/身份证/卡号）、`storeText(text,maxChars)`、`textOfContent`（text 块 join `\n` 后 trim）、`L0_TOKENISE_LIMIT=8000` |
| `src/infrastructure/storage/test-workspace.ts` | 242 | `resolveTestWorkspace`：normal/eval/ingest 相位；`identifyPath`（realpath 祖先 + dev/ino + `foldPathCase`）、`sameDatabaseFile`/`sameFileRefusal`、`snapshotDatabaseTo`（`VACUUM INTO ?`）、`releaseDir`、`opensNewDatabase`、`cleanup` |
| `src/surface/tools/tool-gate.ts` | 64 | eval 只读纯函数：`TEST_READ_ONLY_SUFFIXES`、`testPhaseOf`（auto→readOnly:false 为 ingest，否则 eval）、`isEvalReadOnly`、`testReadAllowed`、`testReadOnlyRefusal`、`testIndexActionAllowed`、`testIndexRefusal`（拒绝文案逐字并过 `toolPrefix`） |
| `src/surface/tools/schemas.ts` | 233 | `ToolSpec`/`ToolParameterSpec`、`TOOL_SPECS`（17 个工具：search/write/forget/settle/resolve/profile/persona/identity/expand/pack/index/doctor/attribution/demo/import/handoff/episodes 的旧版描述与参数）、`toolSpecOf` |
| `src/application/ports/memory-capture.ts` | 59 | 捕获端口：`CaptureIdentityBinding`、`CaptureMessageInput`、`CaptureL0Insert`、`MemoryCaptureStore`（captureSession/openCaptureSession/insertL0/touchSession/touchIdentity/noteRoute/checkpoint）、`MemoryCapture` |
| `src/application/use-cases/memory-capture.ts` | 63 | `createMemoryCaptureService`：`recordMessage`（清洗截断→会话/时区→visitor purge_at→insertL0+tokens→touchSession/touchIdentity）、`noteRoute`、`completeTurn`（恒返 false）、`emergencyFlush` |
| `src/composition/tool-service.ts` | 220 | `createToolService`：按会话解析身份/时区/actor，后缀分派到 `searchMemory`/`writeFact`/`settlePlan`/`resolvePlanOutcome`/`runExpandTool`/`runIndexTool`/`runDoctorTool`/`runProfileTool`/`runAttributionTool`/`runEpisodesTool`/`runHandoffTool`/`runPackTool`/`runMemoryDemo`/`scanIntakeEntries`+`runImportTool`/`runAdminTool` |
| `test/p6-tools.test.mjs` | 462 | 10 个用例：schema 17 工具、闸门纯函数+改写、消息文本、真实 `apply` 注册 17 工具（`toolPrefix='loom_'` 全链路改写/无 agent 拒绝/管理·expand·demo·forget·persona lock）、宿主 L0 捕获（脱敏/截断/`tokens`/`arc_l0`/`arc_event`/route/turn/tool 不入 L0）、eval 源库不变+写拒绝+工作副本清理、eval 插件闸门（写拒绝/读放行/index action）、ingest 空 path 建 v13、eval 同文件拒绝 |
| `tools/snapshot-adapter-p6.mjs` | 373 | P6 快照适配器（17 工具文本面 + 宿主捕获 + testMode） |

### 修改

| 文件 | 改动 |
|---|---|
| `src/composition/config.ts` | 新增 `l0{maxCharsPerMessage=0}`、`testMode{enabled=false, mode="auto"|"eval"|"ingest", readOnly=true, path=""}` |
| `src/composition/container.ts` | `createLoomNext` 开头 `resolveTestWorkspace`；eval/ingest 映射存储模式（`opensNewDatabase ? "sqlite-rw" : "sqlite-compat-rw"`）；`path` 取工作副本路径并校验非空/非 `:memory:`；eval 时不解析日记镜像目录；可写连接装配 `memoryCapture`（复用 productStore 或新建）与 `toolService`；启动失败与 dispose 关闭连接后 `workspace.cleanup()`；`LoomNext` 增 `memoryCapture`/`toolService`/`testMode` |
| `src/infrastructure/storage/product-recall-store.ts` | 实现 `MemoryCaptureStore`：`captureSession`（LEFT JOIN identities 回落 master 角色）、`openCaptureSession`（写禁用跳过）、`insertL0`（INSERT + `rememberDue`）、`touchSession`、`touchIdentity`、`noteRoute`、`checkpoint`（PASSIVE） |
| `src/surface/tools/index-tool.ts` | `IndexToolContext` 增 `readOnly?: boolean`；`view` 无驻留行时 eval 只读不 rebuild |
| `src/host/dsh/plugin.ts` | `inject = ["tools","systemPrompt"]`；`session/event` 综合分支（归档捕获 → turn 跟踪/route/checkpoint → L0 捕获 → `arc_l0` 链接）、`agent/turn-stopping` 收尾；维护 tick 在 eval 跳过；17 工具经 `defineTool` 注册（`renameToolNames`/`renameParameterSpecs`、无 agent 拒绝、eval 写工具换拒绝执行、`memory_index` action 闸门、注册失败 dispose+记日志+抛出） |
| `test/plugin.test.mjs` | `inject` 断言改为 `["tools","systemPrompt"]`；末条改为 `storage.mode=none` 不注册工具 |
| `test/host-cordis.test.mjs` | 新增 `provideHost(ctx)`（提供 `tools`/`systemPrompt` 服务）供真实 cordis 测试使用 |
| `ARCHITECTURE.md` | 目录、容器/配置/插件说明、§4 P6 能力状态更新 |

## 2. 行为与设计要点

- **工具 schema 与注册**：`TOOL_SPECS` 顺序即旧版注册顺序；参数对象每属性 `{type, description, enum?, items?, required?: true}` 直接映射 `ParameterSchemaSpec`；`renameParameterSpecs` 改写参数 description（与旧 `renameParameters` 等价）。`defineTool` 的 `execute` 返回字符串，`output.render` 包成 `[{type:"text", text}]`；插件层注册前再对整个返回文本套一次 `renameToolNames`（文本面内部本身不改写）。
- **前缀改写覆盖面**：注册名、工具 description、参数 description、所有成功/失败返回文本、eval 拒绝文案（`testReadOnlyRefusal`/`testIndexRefusal` 内部调用 `renameToolNames`）。`toolPrefix=''` 时与默认 `memory_*` 文案逐字一致。
- **无 agent 会话**：`exec.agent?.id` 缺失或为 null 直接抛错，不进入 `toolService`；`toolService.run` 接受带前缀的注册名（截 `toolPrefix` 前缀再剥 `memory_`），未知后缀抛 `memory-loom: 未知工具 <name>`。
- **宿主捕获顺序**：先 `archive.captureEvent`（失败仅 warn，不进外层），再 `turn/start` → `request/context` → `compaction/start`；`config.capture=false` 或 `memoryCapture===null` 时不写 L0/`arc_l0`。`user/message` 仅当 `data.source?.kind === "user"`；`assistant/message` 取 `data.message.content` 与 `data.turn`；`textOfContent` 为空则忽略。`recordMessage` 先查会话（不存在则 `openCaptureSession`），时区回落顺序为已存会话→消息时区→配置/部署时区。清洗后为空返回 -1（不链接、不计数）。
- **截断与脱敏**：先 `redactSecrets`，再按 `maxCharsPerMessage > 0 && length > maxChars` 截前 `maxChars` 并追加 `\n…[已截断：原消息 ${total} 字，仅保留前 ${kept} 字。要留存全文请调大 l0.maxCharsPerMessage，或分段发送]`；`tokens` 在原文（清洗后）长度 >8000 时写空串。
- **testMode 相位**：`mode` 显式优先；`auto` 时 `readOnly === false` 视为 `ingest`，否则 `eval`；`enabled=false` 完全走正常路径（不复制、不清理、不改存储模式）。eval 强制只读打开工作副本（只读连接对写方法静默跳过/工具层直接拒绝），源库与产品库 sha256 不变；`resolveTestWorkspace` 校验 `path` 非空且存在，与 `storage.path` 指向同一文件（realpath + dev/ino + Windows 折大小写）时抛错拒绝启动。
- **清理时机**：`workspace.cleanup()` 在 `dispose` 关闭连接后执行（Windows 句柄占用会删不掉），`report.settled` 之外不清理；启动失败 catch 也清理。`releaseDir` 容忍文件缺失。
- **`memory_import`**：目前只做 `scanIntakeEntries` 后调用 `runImportTool` 的清单/占位路径；`source/path/confirm/dismiss/aliases` 的完整预览与确认仍返回“尚未移植”占位拒绝。
- **未迁入插件**：`prompt health`（`PROMPT_NOTICE_AFTER=3` 的 degradeNotice、`INTAKE_NOTICE_TURNS=3` 的 intakeNotice 与连续失败计数）；eval 下宿主自动扫描/intake 跳过（按设计）。

## 3. 验证记录

| 项目 | 命令 / 结果 |
|---|---|
| 构建 | `node tools/build.mjs` → 133 源文件 / 266 产物；`node tools/build.mjs --check` → ✓ |
| 单测（Node 22） | `node tools/test.mjs` → **274/274**（21 文件） |
| 单测（Node 24） | `"C:/Program Files/nodejs/node.exe" tools/test.mjs` → **274/274**（21 文件） |
| 架构 | `node tools/architecture.mjs` → 文件 133，依赖边 517，**0 违规** |
| 快照（P6 适配器） | `node snapshot/verify.mjs --impl next-src-6d11c44/tools/snapshot-adapter-p6.mjs` → **pass=56 allowed=0 allowed-pending=0 fail=0** |
| 旧库基线 | `node snapshot/verify.mjs --impl <旧仓库>/lib/index.js` → **56/56** |
| 空白检查 | `git -c core.whitespace=cr-at-eol diff --check` → ✓（工作树 CRLF） |
| 旧仓库 | `git status --short` 空，HEAD `cbe5ab8` |
| 未触碰 | `snapshot/**`、`golden/**`、旧仓库源码均未改；源码工作树 HEAD 仍 `98f1f18`（未 commit/push） |

## 4. 已知差异与未决

- **`memory_import` 剩余**：`source/path/confirm/dismiss/aliases` 完整预览/确认/别名落库/忽略与 `rebuildAliases` 未移植；当前非清单调用拒绝（占位）。
- **prompt health 未迁**：`degradeNotice`/`intakeNotice` 与连续失败计数尚未进入 `plugin.ts`/提示面。
- **eval 只读相**：跳过维护 tick 与自动扫描（旧版同）；`memory_profile` 在 eval 不展示日记目录；`memory_index view` 无驻留不 rebuild。
- **宿主认证**：仍按 `exec.agent.id` 取会话；`session` 记录缺失时身份回落 master（与旧版一致），未引入更严格认证（`PR-01` 留在宿主主体验证）。
- **导出面**：`src/index.ts` 尚未 re-export P6 新服务/类型（`createToolService`、`TOOL_SPECS`、闸门、`test-workspace`、`memory-capture`），测试直接 import `dist` 子路径；后续按需补。
- **依赖**：`test/p6-tools.test.mjs` 使用 `snapshot/fixture/base.db` 夹具（与既有 P4/P5 测试一致）。
- **约束/决策**：`S-01` 墓碑未签不引入；`R-08` 维持有条件重开（官方 A/S 仍缺 `BENCH22_DEEPSEEK_KEY_FILE`）；`R-09` 两把 token 尺子并存未合并。

## 5. 阶段退出对照

| 阶段项 | 状态 |
|---|---|
| 17 工具注册与参数 schema | 完成（`defineTool` 真实注册 + `toolPrefix` 全链路） |
| 宿主认证（agent 会话） | 完成（无 agent 拒绝；沿用旧口径） |
| 宿主 `session/event` L0 捕获与 `arc_l0` 链接 | 完成（脱敏/截断/`tokens`/visitor purge/route/checkpoint/turn-stopping） |
| `testMode` eval/ingest 与只读闸门 | 完成（隔离复制、同文件拒绝、写工具/索引 action 拒绝、清理） |
| 其余工具文本面接入 | 完成（search/write/settle/resolve/profile/attribution/episodes/handoff/pack/demo + persona/identity/forget/expand/index/doctor）；`memory_import` 仅清单路径 |
| 快照回归 | 56/56 PASS |
| 剩余 | `memory_import` 完整预览/确认/别名、prompt health、intake/backup/整合 tick、P8 迁移切换 |

## 6. 归档

- 报告：`P6_TOOLS_HOST_REPORT_2026-12-19.md`
- 哈希清单：`P6_FILES_2026-12-19.sha256`
- 源码工作树：`C:/Users/shaoz/Desktop/re-loom/_pkg-build/p0a1/next-src-6d11c44`（`git worktree`，HEAD `98f1f18`，本批未 commit/push 源码）
- 归档仓库：`C:/Users/shaoz/Documents/GitHub/my-misc-reloom`（本批 commit 见 git log）
