# P1 只读存储兼容层与模块化基础 · 实施报告（2026-12-17）

> 批次：`P1`（含 `P1-1` 只读连接/版本闸门、`P1-2` `MemoryRepository` 读取路径，以及用户要求的模块化架构基线）
> 依据：`REFACTOR_MASTER_PLAN_2026-12-17.md`、`P0_BEHAVIOR_SNAPSHOT_SPEC_2026-12-17.md`、`FULL_REWRITE_ENGINEERING_PRINCIPLES_2026-12-13.md`；本轮负责人指令「开始重构吧……按职责分块，入口只做装配；核心逻辑、存储、检索、工具、协议、时间处理分开；类型定义、配置 schema、错误码要集中」。
> 状态：**等待独立复审**；未 commit、未 push、未 reset、未 stash；旧仓库与快照金标准未改动。

## 0. 与计划顺序的偏差声明

`P0-2`（冻结金标准 v1 + `G-03` 白名单签认）**尚未完成**：`allowlist.json` 6 条仍为待签草稿，`golden/` 仍为 `candidate`。本轮按负责人「开始重构」的直接指令先落地 `P1` 存储只读层，未签白名单不作任何放行，快照校验仍为 56/56 自身一致（0 allowed）。

## 1. 目标架构落地

新增 `next-src-6d11c44/ARCHITECTURE.md`，把用户要求的职责分离写成可机器检查的结构（`tools/architecture.mjs` 扩展为 R1–R8）：

| 职责 | 目录/文件 | 状态 |
|---|---|---|
| 核心逻辑（纯业务） | `src/domain/`：`types.ts`、`ids.ts`、`access.ts`、`errors.ts` | `memory.ts` 更名为 `types.ts` 作为领域类型唯一来源；`errors.ts` 新增冻结常量表 `ERROR_CODES`，`LoomErrorCode` 由它推导；`index.ts` 导出 `ERROR_CODES` |
| 存储（SQLite 唯一出口） | `src/infrastructure/storage/` | 旧 `infrastructure/sqlite/connection.ts` 迁入并增强；新增 `schema.ts`、`rows.ts`、`sqlite-memory-repository.ts`、`sqlite-session-ownership.ts` |
| 时间处理 | `src/infrastructure/time/system-clock.ts` | 保持独立；业务时区/农历/相对时间解析留待 P4（`ARCHITECTURE.md` 明确标为未实现，不建空壳） |
| 检索 | `src/infrastructure/retrieval/` | **未实现**（P2）；当前仅有 `application/ports/keyword-index.ts` 等端口契约 |
| 工具 / 协议 | `src/surface/tools/`、`src/surface/protocol/` | **未实现**（P6）；依赖层位已加入架构检查（`surface` 不得直接依赖 `infrastructure`） |
| 配置 schema | `src/composition/config.ts` | 唯一 schema 文件；R8 机器规则：只有该文件可 import `@deepseek-ai/schemastery` |
| 装配 | `src/composition/container.ts` | 唯一 DI 装配点；`sqlite-readonly` 模式接线真实只读仓储与会话归属；构造失败关闭已打开连接 |
| 入口 | `src/host/dsh/plugin.ts`、`src/index.ts` | 未改；入口保持纯装配/公开导出面 |

新增机器规则（`tools/architecture.mjs`）：

- R1 依赖方向扩展为 `domain ← application ← infrastructure ← surface ← composition ← host`；
- R4 扩展为 `infrastructure` 不得依赖 `surface` / `host`；
- R7 只有 `src/infrastructure/storage/` 可以 import `node:sqlite`；
- R8 只有 `src/composition/config.ts` 可以 import `@deepseek-ai/schemastery`；
- `test/architecture.test.mjs` 新增 R7/R8 拦截测试（临时目录注入违规 import 必须报错）。

## 2. P1 功能与语义

### 2.1 只读连接与版本闸门（P1-1）

- `infrastructure/storage/schema.ts`：`SCHEMA_VERSION = 12`、`MIN_READABLE_SCHEMA_VERSION = 1`、`READABLE_SCHEMA_VERSIONS = [1..12]`、表首次出现版本表、`readStorageSchema(db, userVersion)` 结构画像（表/列探测与缓存，标识符白名单校验）。
- `infrastructure/storage/connection.ts`（原样增强）：
  - 绝不创建库、绝不迁移、绝不设置 `journal_mode`；
  - `knownSchemaVersions` 传入 `READABLE_SCHEMA_VERSIONS` 时接受 v1–v12，拒绝 v0/v13；
  - 只读连接额外执行 `PRAGMA query_only = ON`（连接本地设置，不写库）。
- `composition/container.ts`：`storage.mode=sqlite-readonly` 时以 `READABLE_SCHEMA_VERSIONS` 打开只读连接，装配 `SqliteMemoryRepository` 与 `SqliteSessionOwnership`；打开后任何装配异常关闭连接再抛出。`storage.mode=none` 仍使用 `Unimplemented*` 默认实现（fail closed 不变）。

### 2.2 读取路径（P1-2）

- `SqliteMemoryRepository`（实现 `MemoryRepository` 读方法，`appendTurn` 仍抛 `NotImplementedYet`）：
  - 构造只接受 `readOnly: true` 连接；
  - 读取授权集中：scope 必须可信；scope 带 `sessionId` 时必须等于目标会话；`sessions.identity_id` 查真实归属后走 `mayRead`；缺会话与无权统一 `Unauthorized`（不泄露存在性）；查询同时带 `session_id` + 归属 `identity_id` 双约束（混合会话不返回外身份行）；
  - `recentTurns`：`id` 倒序取 `limit` 条后翻回正序；`limit=0` 返回 `[]`；非整数/负数抛 `DataCorruption`；
  - `turnsBetween`：严格完整性——区间内每个 id 必须存在且每一行都属于目标会话与归属身份；缺行、越界、反向、非整数端点、混入外会话/外身份行一律 `DataCorruption`，错误细节不暴露他人行；
  - `countTurns`：按会话+归属身份计数；
  - `countLayer`：`l0→l0`、`fact→facts`、`event→events`、`archive→arc_event`、`doc→loom_docs`，`WHERE identity_id = scope.identityId`；旧版本缺表返回 0；派生层 `vector`/`keyword` 抛 `NotImplementedYet`（避免 0 被误读为索引不落后）；
  - `health`：实际执行 `SELECT 1` 并报告只读/schema 版本/表数量；异常时 `ok:false`。
- `SqliteSessionOwnership`：只读查询 `sessions.identity_id`；会话不存在返回 `null`；非法空归属抛 `DataCorruption`。
- `rows.ts`：`l0` 行 → `RawTurn` 严格校验映射（字段与旧版 `store.ts#l0From` 一一对应：`id→seq`、`created_at→at`、`timezone→timeZone`）；角色仅接受 `user|assistant|tool`，其它值抛损坏而不静默回落；`sessions.identity_id` 非空校验。
- 端口注释更新：`application/ports/memory-repository.ts` 写明上述读取口径与各层计数口径（备注：该注释避免出现 `infrastructure/` 字样，以满足既有 ports 测试的边界断言）。

### 2.3 旧 schema 兼容边界（本批已做 / 未做）

- 已做：v1–v12 只读打开闸门；缺表计数返回 0；`readStorageSchema` 可判定缺列（如 v7 的 `facts.alias_tokens`、`aliases`）。
- 未做（后续读取路径落地时按同一规则补）：`facts`/`events`/`preferences`/`identities` 等表尚无领域读取方法与行映射；旧版 `ensureColumn` 的缺列默认值补齐目前只在 `l0`（列自 v1 稳定）实际消费；`loom_*` 表在更旧库中的存在性按画像处理。

## 3. 验证结果（实际执行）

环境：Windows Git Bash；Node v22.23.4（默认 `node`）与 v24.22.1（`C:/Program Files/nodejs/node.exe`）。工作树 `next-src-6d11c44`，HEAD 仍 `98f1f1876091cb9ca16c358bdffa1cfdb6eef1fc`。

| 项 | 命令 | 结果 |
|---|---|---|
| 类型检查 | `node tools/build.mjs --check` | 通过（未写产物） |
| 测试（Node 22） | `node tools/test.mjs` | **81/81 通过**（8 个文件，1002ms；原 73 + 新增存储/架构 8） |
| 测试（Node 24） | `"/c/Program Files/nodejs/node.exe" tools/test.mjs` | **81/81 通过**（8 个文件，951ms） |
| 架构检查 | `node tools/architecture.mjs` | 文件 36，依赖边 136，✓ 0 违规 |
| 空白检查 | `git diff --check` | 通过（exit 0） |
| 回放校验 | 基线 diff + 本批 diff 应用到 `git archive HEAD` 临时树后 `diff -rq` | `REPLAY_IDENTICAL_TO_WORKTREE` |
| 快照自验（旧版自身） | `node snapshot/verify.mjs --impl <old>/lib/index.js` | `pass=56 allowed=0 allowed-pending=0 fail=0` exit 0（旧版与快照未改动） |
| 快照文件完整性 | `sha256sum -c P0_S1_SNAPSHOT_FILES_2026-12-17.sha256` | 188 文件全部 `OK`（0 条失败） |
| 旧仓库 | `git status --short` / `git rev-parse HEAD` | 无改动；HEAD `cbe5ab806a13e4fe2d61ef8b8295aa0c6d4e37ba` |
| 旧版 bundle 哈希 | sha256 `lib/index.js` | `8deddd2b9cf6bc6bc0c436b977b4d9a509d4a77c7796bee3dad83ca4e66af462`（不变） |
| fixture 哈希 | sha256 `snapshot/fixture/base.db` | `7dcf2c302bf6e31da2c9848c7b54e9656641ab8d7d506636815744d23a43cf7f`（不变，401,408 字节） |

新增测试覆盖（`test/storage.test.mjs`，7 条）：

1. v1–v12 逐个接受；v0/v13 拒绝且文件字节不变；缺失库拒绝且不创建；
2. 只读连接 `query_only=1`，INSERT/CREATE/`PRAGMA user_version` 写均被驱动拒绝，fixture 副本与原件字节不变；
3. fixture 上 `recentTurns`/`turnsBetween` 逐字段断言（含原始文本、时间戳、时区）、`countTurns`、`countLayer` 五类表层计数、派生层拒绝、`health`、`appendTurn` 未实现；
4. 身份隔离：跨区段混合行/越界/反向/非整数、非 master 跨会话、带 session scope 跨会话、伪造 scope、缺失会话统一拒绝；混合会话只返回归属身份的两行；`ownerOf` 正确与不存在返回 null；
5. 合成 v7 旧库（缺表/缺列）：只读打开、画像判断、l0 读取、缺表计数 0、health 正常；
6. `createLoomNext` 在 `sqlite-readonly` 下接线真实仓储/归属查询，`dispose()` 后连接关闭且库文件保留；
7. v13 未来库装配直接 `data-corruption` 拒绝，文件字节不变。

`test/architecture.test.mjs` 新增第 6 条：临时目录注入 `infrastructure/not-storage` 的 `node:sqlite` import 命中 R7、`application` 的 schemastery import 命中 R8。

## 4. 变更清单（相对开工基线，21 文件，+1054 / −74）

- 新增：`ARCHITECTURE.md`、`src/infrastructure/storage/{rows,schema,sqlite-memory-repository,sqlite-session-ownership}.ts`、`test/storage.test.mjs`；
- 重命名/迁移：`src/domain/memory.ts → src/domain/types.ts`；`src/infrastructure/sqlite/connection.ts → src/infrastructure/storage/connection.ts`（并加 `query_only`）；
- 修改：`src/domain/errors.ts`（集中错误码）、`src/index.ts`（导出 `ERROR_CODES`）、`src/composition/container.ts`（只读仓储/归属装配）、`src/application/ports/memory-repository.ts`（读取契约口径）、其余 5 个文件仅更新 `domain/memory.js → domain/types.js` 引用、`tools/architecture.mjs`（R1–R8）、`test/architecture.test.mjs`、`test/sqlite.test.mjs`（新路径）。

完整增量 diff：`P1_FINAL_DIFF_2026-12-17.diff`；开工基线：`P1_BASELINE_BEFORE_2026-12-17.diff`（2001 行，相对 HEAD 的既有累计 diff）；文件哈希：`P1_FILES_2026-12-17.sha256`。

## 5. 未完成 / 风险 / 待决

- **P0-2 未完成**：金标准仍为 `candidate`；`G-03` 6 条白名单（T1-EXP-09 跨身份展开、T1-EXP-02~05、T1-SRCH-07）未签认，未放行任何差异；`snapshot/adapters/next.mjs` 仍为占位，未做新旧工具输出对拍。
- **写入路径未实现**：`appendTurn` 仍抛 `NotImplementedYet`；`recordTurn` 用例真实写入未接线（P3）；`PR-03`/`PR-04` 原子性与幂等缺口仍在。
- **P1 读取面范围有限**：仅 `l0` 与会话归属；`facts`/`events`/`preferences`/人设/归档等表的领域读取与旧版缺列兼容映射尚未实现，不能声称「整个旧库读取等价」。
- **`turnsBetween` 严格性取舍**：区间内混入其他会话/身份行即 `DataCorruption` 拒绝（不返回短数组、不泄露他人行）；若后续阶段需要跨交错 id 的合法区间，应按决定登记调整规则并补测试，不得静默放宽。
- **检索/工具/协议/时间策略**：仍为端口契约或占位，按 P2/P4/P6 排期；当前无 `KeywordIndex`/`Ranker` 实现，`recall` 仍 `NotImplementedYet`。
- **旧仓库只读**：`G-02` 继续有效；整个 P1 流程未打开旧库写连接（只读测试用 fixture 副本），旧仓库工作区干净。
- **快照白名单/新期望**：本批没有新增/修改 `cases.json`、`golden/`、`allowlist.json`；后续实现若产生有意差异必须走 `G-03` 签认。
