# 02 旧版对外面清单（8 类 / 35 个子面）

口径：只要"插件外部"能观察到的东西都算对外面——模型能看到的工具与提示文本、宿主能收到的事件订阅、部署方填的配置键、库里落下的表、磁盘上留下的文件。
参数细节见 `02a_TOOL_SURFACE_RAW.md`（脚本自动提取，含权限守卫原文）。

---

## A. 工具面：17 个（`src/tools.ts`，`buildTools()` 返回数组，`registerTools` 于 1773 行注册）

| # | 工具 | 参数 | 读写 | 主要引擎入口 | 权限门 |
|---|---|---|---|---|---|
| T1 | `memory_search` | query*, identity, limit | 读 | `engine.searchFor` | 跨身份需 master + `privacy.masterCrossIdentity` |
| T2 | `memory_write` | text*, kind, pinned, tags, aliases | 写 | `engine.writeFact` | — |
| T3 | `memory_forget` | id, ref, permanent | 写 | `engine.forget` / `forgetPreference` | — |
| T4 | `memory_settle` | id*, accept* | 写 | `engine.settle` | 主体归属校验（未确认则拒） |
| T5 | `memory_resolve` | id*, outcome*, note | 写 | `engine.resolve` | 主体归属校验（未确认则拒） |
| T6 | `memory_profile` | — | 读 | `engine.profile` / `diaryMirror` | — |
| T7 | `memory_persona` | action*, zone, text, confirm, overlay | 读写 | `writePersona` / `lockPersona` / `store` | master |
| T8 | `memory_identity` | action*, name, evidence, claimId, identityId, keepFacts | 读写 | `exportData` / `erase` / `store` | claim 在 master 之前；erase 等需 master |
| T9 | `memory_expand` | ref*, offset | 读 | `index.body` / `arc02Body` / `noteAccess` | — |
| T10 | `memory_pack` | title*, text*, ref | 写 | `engine.identityOf` + 包体落库 | — |
| T11 | `memory_index` | action*, query, ref | 读写 | `engine.identityOf` + HookIndex | 读 `(identityId)` |
| T12 | `memory_doctor` | — | 读 | `diagnose(deps, sessionId)` | — |
| T13 | `memory_attribution` | — | 读 | `store.attributionReport` | 读 `actor.id` |
| T14 | `memory_demo` | — | 隔离写 | `runDemo(deps)`（一次性内存库） | — |
| T15 | `memory_import` | source, path, confirm, dismiss, aliases, limit | 写 | `refreshIntake` / `rebuildAliases`（**调模型**） | master |
| T16 | `memory_handoff` | — | 读 | `composeHandoff(deps, sessionId, actor)` | — |
| T17 | `memory_episodes` | query, days, limit | 读 | `store` / `diaryMirror` / `archiveVerify`（块内 871 行） | — |

> 工具名可被 `config.toolPrefix` 改写（`tools.ts:48-80` 的 `renameParameters` + `renameToolNames`），
> 默认 `memory_`。改名后描述文本里的互相引用也一起改——**这是迁移时最容易漏的一处**。

## B. 提示与上下文面：5 个块（`src/index.ts`）

| # | 名称 | 类型 | order | 行 |
|---|---|---|---|---|
| P1 | `memory-loom:protocol` | 全局 section | `prompt.protocolOrder` | 154 |
| P2 | `memory-loom:index-protocol` | 全局 section | `protocolOrder + 5` | 160 |
| P3 | `memory-loom:persona:{sessionId}` | 会话 section | `prompt.personaOrder` | 307 |
| P4 | `memory-loom:hooks:{sessionId}` | 会话 **context**（`required: true`） | `prompt.indexOrder` | 313 |
| P5 | `memory-loom:memory:{sessionId}` | 会话 **context**（`required: true`） | `prompt.memoryOrder` | 325 |

P4/P5 的 `text()` 有降级契约：抛异常 → 返回空块 + `degradeNotice` / `intakeNotice`，
并记录连续失败次数给 `memory_doctor` 读（`index.ts:293-305`、`175-190`）。
**空块会被宿主过滤，所以"没记忆"必须靠附加 notice 告诉模型，不能静默。**

## C. 宿主事件与生命周期：4 个订阅

| # | 事件 | 作用 | 行 |
|---|---|---|---|
| E1 | `agent/created` | 给会话挂 P3–P5 三个块，登记 `agentDisposers` | 341 |
| E2 | `agent/disposed` | 摘掉三块 | 366 |
| E3 | `session/event` | 逐事件捕获 → L0 原话写入（含 compaction 四键的本地加宽类型） | 374 |
| E4 | `agent/turn-stopping` | 维护任务（整合/衰减/日记等）的触发点 | 549 |

## D. 配置面：1 个 schema，132 个叶，15 个组

顶部标量：`path`(必填) / `ownerName` / `locale` / `timezone` / `capture` / `toolPrefix` / `maintenanceIntervalSeconds`。
组：`archive` `arc02` `testMode` `l0` `consolidation` `segmentation` `decay` `emotion`
`retrieval`（**42 键 + 4 个 `weights.*` 子键**）`roles` `backup` `privacy` `prompt` `diary` `index`。

## E. 服务注入：3 处

- `inject = ["tools", "systemPrompt"]`（`index.ts:12`）——缺任一，`apply` 不跑。
- `ctx.get("agents", false)`（`index.ts:355`）——**软依赖**，拿不到就少一条路径，不报错。
- `registerTools(ctx, …)`（`index.ts:596`）——注册前逐个探测重名（15 个一次探完，`index.ts:74-80`）。

## F. 数据面：33 个对象 + 版本号

28 张实表（`src/` 全域提取）：`arc_event arc_l0 arc_ref arc_tool audit diary event_facts events facts
identities identity_claims impressions jobs l0 l0_due loom_docs loom_hooks loom_links memory_edges meta
narrative persona_history persona_overlays persona_zones preferences sessions traces usage_daily`

5 张虚拟表：`events_fts facts_fts l0_fts l0_vocab preferences_fts`
（后 3 张 `loom_*` 在 `src/index-layer.ts` 建，不在 `engine/db.ts`——**迁移时按文件找表会漏**。）

- `PRAGMA user_version = 12`（`engine/db.ts:2`），迁移为顺序 `if (current < N)` 11 步。
- `journal_mode = WAL`、`synchronous = NORMAL`、`foreign_keys = ON`、`busy_timeout = 5000`（`db.ts:573-581`）。
- 打开顺序硬约束：先读 `user_version` 再动 `journal_mode`（`db.ts:565-567`）。

## G. 文件与外部产物：5 类

| # | 产物 | 说明 |
|---|---|---|
| F1 | `config.path` 指向的 `.db` + `-wal` + `-shm` | 唯一权威存储 |
| F2 | `config.backup` 目标 | 备份/导出（`engine/backup.ts`，87 行） |
| F3 | 日记镜像（`engine/diary-mirror.ts`，58 行） | 库外可读文本，`memory_profile` 会读 |
| F4 | `testMode` 工作区（`src/testmode.ts`，408 行） | 切库路径 + 临时目录，Windows 上须先关库再删 |
| F5 | 导入源（第三方记忆文件）+ 导出 JSON | `refreshIntake` 扫描，`exportData` 产出 |

## H. 可观测面：1 组诊断信号

`diagnose()` 检查：库连接、库文件、WAL、journal 模式、`integrity_check`、各表计数、最近一次召回、
**P1/P3/P5 三块各自的连续失败计数**。归因统计另有"因主体未确认被拒绝的 settle/resolve 次数"。
