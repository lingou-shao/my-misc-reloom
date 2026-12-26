# 全插件重写 · 总计划（v1，2026-12-17）

> 作用：本文件是「接下来做什么、按什么顺序、每一批怎么验收」的唯一入口。
> 配套：`DECISION_REGISTER_2026-12-17.md`（统一决策表）、`P0_BEHAVIOR_SNAPSHOT_SPEC_2026-12-17.md`（P0 行为快照规格）。
> 依据：`FULL_REWRITE_FEASIBILITY_AUDIT_2026-12-12.md`（下称「审计」）、`FULL_REWRITE_ENGINEERING_PRINCIPLES_2026-12-13.md`（下称「原则」）、`L0_SECURITY_REMEDIATION_DESIGN_2026-12-12_REV2_2.md`、`B1_PREFLIGHT_*.md`、P0-A1 / P0-B / P0-C 报告与证据归档。
> 本轮只新增文档，不改代码、不改旧仓库、不改工作树。

---

## 0. 基线与命名

| 项 | 值 |
|---|---|
| 旧版仓库 | `C:\Users\shaoz\Documents\GitHub\dsh-memory-loom`，分支 `feat/testmode-port-01`，内容提交 `6d11c44`（本地 HEAD `cbe5ab8` 仅追加 `next/` 骨架，`lib/`、`src/` 未改），`lib/index.js` sha256 `8deddd2b9cf6bc6bc0c436b977b4d9a509d4a77c7796bee3dad83ca4e66af462` |
| 新版骨架 / 证据仓库 | `lingou-shao/my-misc-reloom`，源码快照 `next-src-6d11c44/` @ `98f1f1876091cb9ca16c358bdffa1cfdb6eef1fc`；`main` 上证据提交到 `87201a4a35722f0bd2c208576d4cceb4e7b11ede` |
| 工作树 | `C:\Users\shaoz\Desktop\re-loom\_pkg-build\p0a1\next-src-6d11c44`；相对 `98f1f18` 累计多批源码改动（P8-2 切换/回滚/尺子统一 + 714 端到端修复后：155 源文件 / 310 产物、单测 340/340（28 文件）、依赖边 616 / 0 违规）；`package.json`、`node_modules/`、`dist/` 为本地测试环境项，不入 diff |
| 源码纪律 | 未 commit / push / merge 源码；旧仓库与 `next/` 骨架不动；证据只经 GitHub Git Data API 归档到 `my-misc-reloom` |
| 测试环境 | Node v22.23.4（默认 `node`）与 v24.22.1（`C:\Program Files\nodejs\node.exe`）；工作树内 `node tools/test.mjs`（先 build 再 `node:test`） |

**命名说明（解决编号冲突）**

- 阶段代号 `P0`–`P8` 沿用审计 §15。
- 历史加固批次 `P0-A1`、`P0-B`、`P0-C` 沿用既有归档名；前缀 `P0-` 是历史命名，**不代表**审计的「P0 特征化」已经完成。
- 新批次统一 `阶段-序号`：`P0-1`、`P0-2`、`P1-1`…；报告命名 `<批次>_<主题>_REPORT_<日期>.md`，diff 命名 `<批次>_BASELINE_BEFORE_<日期>.diff` / `<批次>_FINAL_DIFF_<日期>.diff`，未跟踪测试快照命名 `<批次>_BASELINE_<文件>_<日期>.mjs`（沿用 P0-C 归档格式）。

---

## 1. 当前状态（2026-12-17）

### 1.1 已落地（本地工作树，未 push 源码）

| 批次 | 内容 | 报告 | 归档 / 验证 |
|---|---|---|---|
| `P0-A1`（含定向修订） | 可信 `AccessScope` 品牌签发、`contextAuthorizer` 默认拒绝、`SessionOwnership` 检查、拒绝审计与 `withAuditCause` | `P0_A1_SECURITY_REPORT_2026-12-15.md`、`P0_A1_REVISION_REPORT_2026-12-15.md` | 当时 56/56 |
| `P0-B` | `redactLogFields` 共享脱敏、宿主 logger 包装、队列 `onError` 不输出原文 | `P0_B_LOGGING_PRIVACY_REPORT_2026-12-16.md` | `my-misc-reloom` commit `ed77cc8`；当时 64/64 |
| `P0-C` | `TaskQueue.close()` 返回 `QueueCloseReport`、超时不伪报 `settled`、未收尾不关 SQLite 并可重试；`SENSITIVE_LOG_KEYS` 内部化、错误 name/code 安全 token | `P0_C_LIFECYCLE_REPORT_2026-12-17.md` | `my-misc-reloom` commit `87201a4`；**73/73**（7 个测试文件，Node 22/24）；`build --check` 通过；architecture 32 文件 / 113 边 / 0 违规；回放 `REPLAY_IDENTICAL_TO_WORKTREE` |

### 1.2 骨架现有能力

- 真 ESM 分层 `domain ← application ← infrastructure ← composition ← host`，`tools/architecture.mjs` 机器检查 R1–R6。
- `src/application/ports/`：10 个端口契约（`MemoryRepository`、`KeywordIndex`、`EmbeddingProvider`、`VectorIndex`、`LanguageModel`、`Ranker`、`TaskQueue`、`Clock`、`AuditSink`、`Authorizer`）外加 `logger` 适配接口。
- 已实现：`recordTurn` 用例、`InMemoryTaskQueue`、`ConsoleLogger`/`InMemoryAudit`、只读 `sqlite/connection.ts`、`SystemClock`、`host/dsh/plugin.ts` 与 logger adapter。
- 仅契约 / 占位抛错：`recall` 用例；仓储、关键词、向量、融合、检索编排、Embedding、LLM、工具注册均未实现（抛 `NotImplementedYet` / `Unavailable`）。

### 1.3 尚未开始

- P0 行为快照（金标准）及其 fixture、录制/回放工具。
- P1 存储兼容层（只读打开 v1–v12、`MemoryRepository` 读取路径）。
- P2 词法检索、P3 写入与整理、P4 渲染与预算、P5 归档与人设/身份、P6 工具与宿主、P8 v13 迁移与切换。
- P7 向量通道：按 `R-01` 暂缓，不排期。
- 生产接入前置条件（见 §6）。

---

## 2. 已锁定决策（摘要）

完整表见 `DECISION_REGISTER_2026-12-17.md`（共 40 条：已定 3、部分已定 2、暂缓 4、待定 24、记录 6、已关闭 1）。

| 编号 | 决策 | 日期 |
|---|---|---|
| `G-01` | 主线先做 **P0 行为快照**（`P0-1` 工具与 fixture → `P0-2` 金标准冻结与白名单）；P0 完成后再排后续 | 2026-12-17 |
| `G-02` | **旧库写连接**：v13 迁移前一律只读；写连接只在 `P8` 迁移窗口按迁移流程短暂开放 | 2026-12-17 |
| `A-01` | 同一 session **不允许换绑 identity**；改属只能经 merge 或显式迁移 | 2026-12-17 |
| `R-01` | 向量 / Embedding 通道**整体暂缓**，P0–P6 不排期；只保留端口契约与 `UnconfiguredEmbedding` 失败行为 | 2026-12-17 |

待定项里会卡住后续阶段的关键条目：`G-03`（快照白名单签认，卡 `P0-2`）、`S-04`（`eventBodyWeight` 生产值，卡 P2 等价）、`S-05`（42 个 `retrieval.*` 键）、`R-06`（工具命名）、`E-06`（Windows CI）。它们在对应批次开工前必须签字，不能用「默认值」冒充决定。

---

## 3. 阶段路线与门禁

总原则：

1. 前一阶段退出验收未通过，不进入下一阶段；不得以「先写实现、后补判据」跳过门禁（审计 §15 明言「没有 P0 快照之前不要动存储层」）。
2. 除 `P8` 外，任何批次不得对旧库开写连接、不得执行 DDL 或迁移、不得改 `user_version`。
3. 变化的是实现，契约与外部可观察输出以快照 + 决策（含白名单）为准；内部结构、文件、算法可自由替换。

| 阶段 | 目标 | 前置 | 主要批次（建议） | 退出验收 | 本阶段禁止 |
|---|---|---|---|---|---|
| **P0 特征化（当前）** | 把旧版外部可观察行为固化为可重复金标准 | 无（旧版只读即可） | `P0-1` 工具/fixture/录制回放；`P0-2` 金标准冻结 + 白名单签认 | 见 `P0_BEHAVIOR_SNAPSHOT_SPEC_2026-12-17.md` §6：≥40 条工具输入覆盖 17 工具；两次录制字节一致；旧版自身 verify 0 差异；白名单有决定编号；证据归档 | 不改旧版 `src/`/`lib/`；不改 `next-src/src`；不写旧库 |
| **P1 存储兼容层（只读）** | 新版能只读打开 v1–v12 并原样读 | `P0-2` 通过；`E-06` 若采纳则 CI 已加 Windows | `P1-1` 只读连接与版本闸门（v1–v12）；`P1-2` `MemoryRepository` 读取路径 | 同一库新旧读取行逐字段相同；快照中不涉及写入的用例（T1 读类、T2）通过；architecture 0 违规；双 Node 全绿 | 写连接、DDL、迁移、改 `user_version` |
| **P2 词法检索移植** | 同分词器、同 bm25 权重 | P1 通过 | `P2-1` 分词器与版本；`P2-2` `KeywordIndex` + 检索打分 | 审计的 40 条查询排序完全一致、`minScore` 分档一致；快照 `memory_search`/`memory_expand` 逐字一致 | 不得「顺手优化」分词器或权重（分词器即数据格式）；不改 schema |
| **P3 写入与整理移植** | 段/抽取/判定/置换链与整理用例 | P1、P2 通过；`PR-03`/`PR-04`（写入原子性/幂等）有方案；`S-09` 若涉及混合 session 需结论 | `P3-1` 写入路径与幂等/条件写；`P3-2` `consolidate` 等 | `d1*` / `archive-01` 全绿；DLQ 行为一致；快照写类用例在**新库/临时副本**上输出与副作用 dump 一致 | 写旧库（`G-02`）；旧库 schema 上做新语义写入 |
| **P4 渲染与预算** | 八区预算渲染 | P2、P3 通过 | `P4-1` `render` 模块与预算装配 | 记忆块逐字文本与快照 T2 逐字节相同（含标点与空行）；提示词块（T5）逐字一致 | 改文案/分区顺序而不走白名单 |
| **P5 归档与人设/身份** | ARC + persona + merge/erase | P3、P4 通过；`S-01`（墓碑）、`S-02`（S10）有结论 | `P5-1` ARC；`P5-2` 人设/身份/合并/删除 | `arc02` / `archive-01` / `b0a-*` 全绿；快照对应用例通过；`E-10` 等记录项有测试 | 在未签前假设有墓碑；宣称 `loom_docs` 已隔离 |
| **P6 工具与宿主** | 17 工具 + 5 提示块 + 钩子 + 宿主接线 | P4、P5 通过；`R-06`、`R-07`、`A-02`、`A-03`、`PR-01` 有结论 | `P6-1` 17 工具与提示块；`P6-2` 宿主认证与转接 | 17 工具返回逐字一致（含 `toolPrefix` 改写）；快照 T1–T5 全部通过（白名单内差异除外）；默认拒绝仍成立 | 以工具参数作为授权主体；回落 master |
| **P7 向量通道（可选）** | `vector` + 融合 | `R-01` 重新拍板后另立计划 | 不排期 | 若将来启用：off 零差异；on 在真实库有量化收益 | 当前阶段不得提前实现/排期 |
| **P8 切换** | v13 迁移 + 回滚包 | P1–P6 完成；`S-03`、`E-01`、`E-07` 有结论 | `P8-1` 迁移器 + `--dry-run`；`P8-2` 切换与回滚演练 | 迁移前后工具输出一致（同一快照用例在迁移后库上重放）；回滚 < 5 分钟；强制迁移前快照；双平台 CI 通过 | 未做快照/dry-run 不得开写连接；`user_version` 只在此阶段变更 |

补充约束：

- **写连接边界**（`G-02`）：P0–P7 任何批次只允许只读打开旧库或用户库；写测试只用「新 schema 临时库」或「fixture 副本」，且测试后删除；快照录制亦然（见规格 §2）。
- **阶段交接记录**：每个阶段结束时在该阶段最后一批报告里写「阶段退出对照表」（逐条列验收项与结果），证据归档后修改本文件 §9 变更记录。

---

## 4. 批次执行规范（固化 P0-A1/B/C 的做法）

1. **固定工作树**：所有源码/测试改动在 `_pkg-build/p0a1/next-src-6d11c44`（新工具可放工作树根 `snapshot/` 等独立目录，见 §5）。开工先记录 HEAD；不 commit、不 push、不 reset、不 stash、不改历史。
2. **开工快照**：每批开始时保存当时工作树相对 HEAD 的累计 diff 作为 `<批次>_BASELINE_BEFORE_<日期>.diff`；若有未跟踪测试文件，另存 `<批次>_BASELINE_<文件名>_<日期>.mjs`。本批最终 diff 一律**相对该基线**，不是相对 HEAD。
3. **改动白名单**：批次卡列明允许修改/新增的文件；白名单外文件不改。长期禁止：旧仓库 `src/`/`parts/`/`lib/`/`test/`、`next-src/tsconfig.json`、schema/迁移（P8 前）、未经签字的依赖新增（`package.json` 仅作为本地环境项，不进 diff）。
4. **真实输出**：报告里的测试数字、命令输出必须是实际执行结果；未跑的写「未运行」，未覆盖的写「未覆盖」，不得用「预期通过」代替。
5. **全量验证命令**（在 `next-src-6d11c44` 下；Node 22 默认，Node 24 用完整路径）：

   | 项 | 命令 | 通过标准 |
   |---|---|---|
   | 类型检查 | `node tools/build.mjs --check` | 通过，未写产物 |
   | 测试 | `node tools/test.mjs`（Node 22.23.4 与 24.22.1 各一次） | 全绿，报告记录用例总数 |
   | 架构 | `node tools/architecture.mjs` | 0 违规，记录文件/边数 |
   | 空白检查 | `git diff --check` | 通过 |
   | 回放 | 见下 | `REPLAY_IDENTICAL_TO_WORKTREE` |

   回放口径（Windows 上必须关掉 autocrlf，否则字节不一致）：

   ```bash
   tmp=/tmp/replay-<batch>; mkdir -p "$tmp/base"
   (cd _pkg-build/p0a1 && git archive HEAD next-src-6d11c44 | tar -x -C "$tmp/base")
   (cd "$tmp/base" && git -c core.autocrlf=false apply <BASELINE>.diff \
     && cp <BASELINE_UNTRACKED> next-src-6d11c44/test/<file> \
     && git -c core.autocrlf=false apply <FINAL>.diff)
   diff -rq --exclude=node_modules --exclude=package.json --exclude=dist \
     "$tmp/base/next-src-6d11c44" _pkg-build/p0a1/next-src-6d11c44
   ```

6. **变异验证**：涉及安全/生命周期/授权守卫的批次，临时反转或移除守卫，确认对应用例变红后还原，报告如实记录。
7. **交付物**：实施报告（修改文件及原因、测试结果、已实现/已测试/仅契约/未实现/剩余风险、验证输出摘要）、基线 diff、最终 diff、新增未跟踪测试快照（若有）。报告结论写「等待独立复审」或复审结论，不自行宣称已合并。
8. **归档**：按负责人指示，将报告与 diff/快照通过 GitHub Git Data API 归档到 `lingou-shao/my-misc-reloom` 根目录（不推送源码）；归档后逐文件比对远端 blob SHA-256 与本地，确认其他条目未变动。

---

## 5. 下一批卡：`P0-1`（行为快照工具与 fixture）

| 项 | 内容 |
|---|---|
| 目标 | 搭好行为快照录制/回放工具与固定 v12 fixture，产出首版金标准候选；不改产品代码 |
| 规格 | 完全按 `P0_BEHAVIOR_SNAPSHOT_SPEC_2026-12-17.md` |
| 允许新增 | 工作树根 `snapshot/**`（`README.md`、`record.mjs`、`verify.mjs`、`adapters/`、`lib/`、`cases/`、`fixture/`、`golden/` 候选、`allowlist.json` 草稿）；可在其中自建 `package.json` 或直接使用 `.mjs` |
| 禁止 | 修改 `next-src-6d11c44/src/**`、`test/**`、`tsconfig.json`；修改旧仓库任何文件；对旧库/用户库写入；把真实用户数据带进 fixture |
| 验收 | ① `node snapshot/record.mjs` 连跑两次输出字节一致；② T1 固定输入 ≥40 条且 17 个工具全部覆盖；T2 ≥3 场景、T5 5 块 + `toolPrefix` 改写样例；③ `manifest.json` 记录 fixture sha256、旧版 `lib/index.js` sha256、固定时钟/时区、Node 版本与各用例输出 sha256；④ `node snapshot/verify.mjs --impl <旧版 lib/index.js>` 0 差异；⑤ 白名单草稿（每条带决定编号或「待签」）提交负责人（`G-03`）；⑥ Node 22.23.4 与 24.22.1 均执行 |
| 交付物 | `P0_S1_SNAPSHOT_TOOLING_REPORT_<日期>.md`、基线/最终 diff（若仅新增目录，写明新增文件清单与哈希）、`snapshot/` 下用例/金标准候选；按指示归档 |
| 后续 | `P0-2`：冻结金标准 v1、签认白名单、并入回归入口；通过后进 `P1-1`（除非负责人另下安全收口指令，`G-04`） |

风险提示（写入 `P0-1` 报告）：fixture 过小会造成「假等价」；旧版输出若含未固定时间/路径/排序，必须先修 fixture 或标 `unstable`，不得静默归一化；快照只是回归底线，不是全覆盖证明（审计 §10.4 的缺口见规格 §9）。

---

## 6. 生产接入前置条件与风险登记

来源：P0-A1 定向修订报告 §5、P0-B §6、P0-C §6、审计 §9/§16、原则 §14。

| 编号 | 事项 | 影响批次 / 触发 | 状态 |
|---|---|---|---|
| `PR-01` | 宿主真实认证来源（`HostAuthContext` 由 Host Adapter 从宿主已认证上下文构造，不读工具参数） | P6 宿主接线、生产上线 | 未开始 |
| `PR-02` | 真实 `SessionOwnership` 数据源（当前默认 `refusingSessionOwnership`） | P3 写入、P6 工具 | 未开始 |
| `PR-03` | `ownerOf → appendTurn` 非原子（TOCTOU）；会话归属可经 merge 改变 | P3 写入路径：需事务或条件写（expected owner） | 未解决（已特征化测试） |
| `PR-04` | `appendTurn` 无幂等键；写后审计失败或调用方重试会重复追加 | P3：写入 + 审计同事务，或幂等键/`(sessionId, seq)` 唯一约束 | 未解决（已特征化测试） |
| `PR-05` | 审计落盘方式未定（当前内存环 256；审计失败语义已在 P0-A1 处理） | `R-07`；生产接入前出方案 | 待定 |
| `PR-06` | `host/dsh/plugin.ts` 的 disposer 仍是 `void loom.dispose()` 单次调用，不等待不重试 | 宿主接线 / 销毁流程；未退出任务期间连接保持打开 | 未解决（P0-C §6.1） |
| `PR-07` | `TaskQueue.close()` 返回值由 `Promise<void>` 变为 `Promise<QueueCloseReport>` | 任何自定义队列实现需同步返回报告；P6 前检查 | 已记录（接口变更） |
| `PR-08` | Promise 无法强杀不响应 `AbortSignal` 的任务；只能报 `settled=false` 并保留资源；`stop()` 最坏约 `2 × drainTimeoutMs`（默认约 10s） | 宿主销毁策略 / P6 接线 | 已记录 |
| `PR-09` | 日志脱敏依赖字段名命中敏感键；未命中键的自由文本靠调用方约定；异常 name/code 含空格/非 ASCII 会被省略或回退 | 所有新模块接入日志时 | 已记录（设计取舍） |
| `PR-10` | 同进程深层 import 仍可触达 `issueAccessScope`；`WeakSet` 不是密码学隔离，真正信任边界是 Host Adapter | 打包/公开导出审查、P6 | 已记录 |
| `PR-11` | Windows 未进 CI（旧仓库 CI 仅 ubuntu）；本机双 Node 已跑过 | `E-06`；建议 P1 前解决 | 待定 |
| `PR-12` | 快照覆盖不到的旧功能（农历/节气/节日、钟点规矩、日记镜像、快照备份、孤儿 gc、人设分区锁、混合身份整合、forget 全生命周期、导入、Windows 行为） | 审计 §10.4；各阶段单测补，不得以快照通过代替 | 未覆盖（明确登记） |

---

## 7. 文档地图

| 文档 | 作用 |
|---|---|
| `REFACTOR_MASTER_PLAN_2026-12-17.md` | 本文件：阶段顺序、门禁、批次规范、风险登记 |
| `DECISION_REGISTER_2026-12-17.md` | 40 条统一决策及旧编号对照；未签项的默认值 |
| `P0_BEHAVIOR_SNAPSHOT_SPEC_2026-12-17.md` | P0-1/P0-2 的输入、输出、存储格式、验收、白名单与更新协议 |
| `FULL_REWRITE_FEASIBILITY_AUDIT_2026-12-12.md` | 旧版事实/兼容矩阵/P0–P8 原始阶段表/未决 D1–D12 |
| `FULL_REWRITE_ENGINEERING_PRINCIPLES_2026-12-13.md` | 模块边界、接口、依赖规则、扩展演练、原则决策 D-M1–D-M7 |
| `L0_SECURITY_REMEDIATION_DESIGN_2026-12-12_REV2_2.md`、`B1_PREFLIGHT_*` | 旧版 L0 安全修复设计与开工前审查（独立工作流，非新版 P0–P8 主线） |
| `P0_A1_*`、`P0_B_*`、`P0_C_*` | 已完成加固批次的报告与 diff；证据见 `my-misc-reloom` |

---

## 8. 计划变更规则

1. 阶段顺序、退出验收、白名单政策变化，必须改本文件并在 §9 追加一行（日期、版本、变更、依据决策编号）。
2. 未签决策采用「建议」时，批次报告必须写明「本批使用了 `X-xx` 的默认值及理由」，不能写成已签字。
3. 与审计/原则冲突时，以本文件（更新更晚）为准，并在变更记录写出被替代的原文位置。
4. 新发现但未决的问题：先登记到 `DECISION_REGISTER` 或 §6，不得在代码里用手工约定绕过。

---

## 9. 变更记录

| 日期 | 版本 | 变更 | 依据 |
|---|---|---|---|
| 2026-12-17 | v1 | 建立总计划；确认 `G-01`（先行为快照）、`G-02`（v13 迁移前只读）、`A-01`（不允许换绑）、`R-01`（向量暂缓）；补齐 P0-1 批次卡与执行规范 | 本次对话确认；P0-A1/B/C 报告 |
| 2026-12-17 | v1.1 | 负责人指令提前启动重构：`P1` 先落地只读存储兼容层（v1–v12 闸门、L0 只读仓储、会话归属）与模块化基础（类型/错误码/配置 schema 集中、R1–R8 架构检查）；`P0-2` 冻结与 `G-03` 白名单签认仍未完成，`golden/` 保持 `candidate`，未签差异不放行 | 负责人 2026-12-17 对话指令「开始重构吧…」；`P1_STORAGE_READONLY_REPORT_2026-12-17.md` |
| 2026-12-18 | v1.2 | 目标对齐「打过 `Ornn8/chat-memory-benchmark` 2.2 的 qwen-base」；`P2-A` 交付记忆上下文编译器阀门纯逻辑（`planQuery`/`selectEvidence`/`renderMemoryContext`/`compileMemoryContext` + 3 端口 + 保守 token 估算 + 单测）；登记 `R-08`（语义通道按 dev 读数有条件重开）、`R-09`（整段记忆注入硬顶 ≤ 2100 token）、`R-10`（敏感/情绪风险门 + 固定使用规则）；`P2` 细分为 P2-A（本轮）/P2-B（v12 只读证据读取 + 词法/到期/实体聚合/最近对话通道 + 配置接线）/P2-C（基准适配器与 dev 读数），`P3` 含 `duePrecision` 修复；未改旧仓库、`snapshot/**` 与 `golden/`（仍 `candidate`） | 负责人 2026-12-18 目标与约束（≤2100 token；内部逻辑可重写；授权按建议执行）；`VALVE_DESIGN_2026-12-18.md`；`P2_A_VALVE_CORE_REPORT_2026-12-18.md`；`LEGACY_VALVE_NOTES_2026-12-18.md`；`BENCH22_CONTRACT_NOTES_2026-12-18.md` |
| 2026-12-18 | v1.3 | `P2-B` 交付 v12 只读证据读取器 + 三通道（`lexical`/`due`/`entity`；最近对话由 `EvidenceReader.recentTurns` 进编译用例）+ `memoryContext` 配置与容器/服务接线（默认 2000、schema 与装配双重硬顶 2100；无库 `Unavailable` fail-closed）+ 单测；实现细节修正：关键词虚词表去掉 `看`（「看房」不再被误杀）、实体扫描匹配计数与 LIMIT 移入 SQL（高 id 命中不再被截断）；`P2-C` 基准适配器与 dev 读数仍未开始，`R-08` 语义通道维持有条件重开 | 负责人 2026-12-18 指令「接着下一批次」；`P2_B_VALVE_CHANNELS_REPORT_2026-12-18.md` |
| 2026-12-18 | v1.4 | `P2-C` 交付仓外 `bench-p2c/` 阶段 A 适配器（`loom-valve`：旧引擎写入 + 新阀门 `memoryContext.compile` 只读检索；`turn` 连续断言；`used_turns` 只取编译结果；快照回退复用 `work-live.db`）+ 自检 12/12 + 官方 dev 泄漏哨兵 0/24 + 无密钥离线 dev 检索面读数（主榜 797 题：token 中位 1752/P95 1996，`evidence_turns` 进入提示词 any 42.8%/all 19.7%，`degraded=0`、泄漏 0；自然 tier A 76 题：X `needed_memory_reached` 16.7%、X4 7.7%）；定位 `due_day` 2.3% 根因（到期窗口在 `l0_due`，P2-B `due` 通道只看 `facts` 日期列）与 implicit/X 语义缺口；**官方 A/S 读数被本机缺 `BENCH22_DEEPSEEK_KEY_FILE` 阻塞**；`R-08` 维持有条件重开；未改生产源码/旧仓库/`snapshot/**`/`golden/**` | 负责人 2026-12-18 指令「继续做继续做，每次做完记得上传git」；`P2_C_BENCH_ADAPTER_REPORT_2026-12-18.md` |
| 2026-12-18 | v1.5 | `P2-D` 交付仓外 `bench-p2d/` 无密钥模拟端到端（官方 runner/natural 采集 + 确定性摘录读者 / 子代理真模型答题 + 子代理按官方 `judge.md`/`natural_judge.md` 判分 + 24 题盲复核与分歧裁定 + 官方 summarize 记账）；模拟口径 dev 抽样 240 题：pass 30/240（裁定后，初判 32）、M01 A 14.47/S 18.90、M02 A 8.51/S 14.51；自然 95 探针 A 6.96/S 12.96；composite S 14.83、A 9.22（**非官方 A/S，不可对外比较**）；盲复核一致 22/24（91.7%），分歧 2 题采用复核；读者标定 24 题：确定性摘录 10/24（41.7%）vs 子代理真模型 12/24（50.0%），量化读者造成约 8pp 量级低估；负责人澄清「注入极限约 2100，不超过 2150 都可以不管」→ `R-09` 顶格 1950–2000 的 297/797 题不再处理（默认仍 2000、硬顶 2100）；`R-08` 仍维持有条件重开；**明确进度：基本功能重构未完成，当前阶段 A（旧引擎写 + 新阀门读），P3/P4/P5/P6/P8 未做**；未改生产源码/旧仓库/`snapshot/**`/`golden/**` | 负责人 2026-12-18 指令（模拟端到端、token 顶格不管、问进度）；`P2_D_SIM_E2E_REPORT_2026-12-18.md` |
| 2026-12-19 | v1.6 | `P3-A` 到期通道修正：`due` 通道接 `l0_due` 当期原话（普通/节日窗口、本人当前会话、未 purge、120 天内、最多 12 条）并停止主动推送已过期事实；`selectEvidence` 新增 `dueToday` 保底（不看关键词，最多 6 张，装不下记 `due-today-budget`）；`EvidenceReader` 对窗口含 now 的 `l0` 原话升格 dueToday 卡（独立簇 `l0due:<id>`），缺 `duePrecision` 按窗口宽度兜底（day/month/year）；离线 dev（非官方口径）：`due_day` hit_any 2.3%→79.1%（34/43）、hit_all 0→25.6%；主榜 overall any 42.8→50.2/all 19.7→23.1；自然 tier A X reached 16.7→50.0%（5→15/30）、X4 7.7→76.9%（1→10/13）；token 中位 1752→1932、最大 2000（>2100 0）；官方 A/S 仍缺 `BENCH22_DEEPSEEK_KEY_FILE`；`R-08` 维持有条件重开；**P3-B 写入/整理重写未做，基本功能重构仍未完成**；未改旧仓库/`snapshot/**`/`golden/**` | 负责人 2026-12-19 指令「好的，继续做」；`P3_A_DUE_CHANNEL_REPORT_2026-12-19.md` |
| 2026-12-19 | v1.7 | `P3-B` 写入链路重写：v13 新写 schema（`facts.due_precision` 独立列 CHECK 六值、`l0.dedupe_key TEXT UNIQUE`、`l0.role` 含 `tool`、`facts.ttl` 含 `festival`；只建 v13/拒 v1–v12 旧库不改盘）；`domain/temporal.ts`（1276 行，旧时间/农历/节日/到期规则移植并 18,886 组对拍零差异）与 `domain/extraction.ts`（868 行，旧规则抽取移植）；`MemoryWriter` 端口 + `ingestTurn` 用例 + `SqliteMemoryWriter`（单事务：会话归属/首建 A-01、L0 `dedupe_key` 幂等 PR-04、`l0_due` 双窗口、每轮事件、facts 合并 `tokenJaccard≥0.85`/新增、instruction→preferences、**`duePrecision` 列与 evidence 同写同更新**）；`storage.mode='sqlite-rw'` 读写双连接装配（`appendTurn` 主键幂等 + 事务内条件归属 PR-03）；`EvidenceReader` 读侧精度列优先；阶段 B 桥 `valve_bridge_stageb.mjs`。验证：构建 120 文件、单测 **149/149**、架构 60 文件/258 边/0 违规、快照 56/56、自检 12/12、哨兵 0/24、旧仓库未改。离线 dev（非官方）：主榜 any 50.2→51.9%（315→326/628）、all 23.1→25.3%（145→159/628）、implicit any 40.0→43.1/all 13.9→18.0（+15/−4）；自然 tier A X reached 50.0% 持平（15/30）、X4 76.9% 持平、Z 7.1→14.3%（+1）、Y 28.6%（失 1 得 1）、H 66.7% 持平、`terms_absent` 诊断 40→41 题（非判分）；token 主榜中位 1932→1967/max 2000/>2100 0（≥1950 383→435，按负责人 ≤2150 不压缩）、自然中位 1851→1969/max 1999；`R-08` 维持有条件重开；**P4/P5/P6/P8 未做，产品面默认路径未接，基本功能重构仍未完成**；未改旧仓库/`snapshot/**`/`golden/**` | 负责人 2026-12-19 指令「好，继续下一步」；`P3_B_WRITE_PIPELINE_REPORT_2026-12-19.md` |
| 2026-12-19 | v1.8 | `P4` 渲染与预算接产品面：`domain/prompt/*`（策略默认与旧 `defaultEngineConfig` 切片逐键一致、旧 `estimateTokens`/`clip` 逐字、17 工具后缀 `renameToolNames`、HookIndex 纯逻辑）、`domain/recall/*`（旧 recall 纯函数 5 文件）、`ProductRecallSource` + `recallProductMemory`（旧 `recall()` 逐行等价）、`SqliteProductRecallStore`（只读/兼容写；`quotesOnDay`+`rememberDue`、`<due-scan>` 游标、persona zones/overlays；只读静默跳过写）、`SqliteHookIndex`（`loom_docs/loom_links/loom_hooks`）、`surface/protocol/*`（八区预算渲染 + protocol/index-protocol/persona/hooks 文本）、`composition/prompt-surface.ts`；`LoomConfig` 增 `storage.mode='sqlite-compat-rw'`（只开已有库、不建/不迁移/不 DDL）、`timezone`/`toolPrefix`/`prompt`/`retrieval`(26 键)/`decay`/`emotion`/`index` 与 `validateLoomConfig`；插件 `memory-loom-next` 注册全局 `protocol`(930)/`index-protocol`(935) 与会话 `persona`(10)/`hooks`(895,required)/`memory`(900,required)，全 `interpolate:false` + guard 降级 + `renameToolNames`，仍不注册工具。验证：构建 82 文件、`build --check` 通过、单测 **162/162**（14 文件；Node 22.23.4 与 24.22.1）、架构 82 文件/320 边/0 违规、新快照适配器 T2/T5 **11/11 逐字节 PASS**（allowed=0/fail=0）、旧库 56/56、旧仓库干净。两把 token 尺子并存（产品面旧 2000/3000 口径，R-09 阀门 2100 另案不合并）；`R-08` 维持有条件重开；**P5/P6/P8 未做，基本功能重构仍未完成**；未改旧仓库/`snapshot/**`/`golden/**` | 负责人 2026-12-19 指令「继续继续」；`P4_RENDER_BUDGET_REPORT_2026-12-19.md` |
| 2026-12-19 | v1.9 | `P5-A` 人设/身份/删除管理（先落 T1 可验证部分）：`domain/persona.ts`（五区默认值、800 字上限、新建权/锁定/证据/confirmUnlock 规则）、`application/ports/memory-admin.ts`、`application/use-cases/memory-admin.ts`（seed/personaView/writePersona/lockPersona/claimIdentity/reviewClaim/mergeIdentities/erase/forgetFact/forgetPreference/listIdentities/claims/personaOverlays/personaHistory/getSession，savepoint 原子+audit）、`infrastructure/storage/sqlite-memory-admin.ts`（v13 补齐 v12 其余同名表 `narrative/impressions/diary/persona_zones/persona_overlays/persona_history/identity_claims/audit/usage_daily/jobs/traces/arc_event/arc_tool/arc_l0/arc_ref` 及索引；`moveIdentityLayers` 覆盖 l0/facts/events/arc_event/arc_tool/arc_l0/arc_ref + overlays，冲突 overlay 显式 DELETE 计 `overlaysDropped` 修 E-10；`SqliteMemoryAdminStore` 拒绝只读连接）、`surface/tools/admin-p5.ts`（`memory_persona`/`memory_identity`/`memory_forget` 文本面；`export` 分支未开放）、`composition/config.ts` 增 `ownerName`/`roles{visitorPurgeHours,pendingDeleteDays,promotionVisits,demotionDays}`、容器在 `sqlite-compat-rw`/`sqlite-rw` 装配 `memoryAdmin` 并 `seed()`；`tools/snapshot-adapter-p5.mjs`。验证：构建 174 文件、`build --check` 通过、单测 **196/196**（16 文件；Node 22.23.4 与 24.22.1）、架构 87 文件/333 边/0 违规、新适配器 T1 管理 7 条 + T2/T5 11 条 **18/18 逐字节 PASS**、旧库 56/56、旧仓库干净。**P5-B 未做**：ARC02 受限接管 `ctx.compaction`、归档事件写入 `arc_event/arc_tool/arc_l0/arc_ref`、`memory_expand` 取回、钩子索引 rebuild/gc、维护 tick/降级过期清理、`memory_identity export`、归档验证/访客 purge 编排；`S-01` 墓碑未签不引入；`R-08` 维持有条件重开；P6/P8 未做，基本功能重构仍未完成；未改旧仓库/`snapshot/**`/`golden/**` | 负责人 2026-12-19 指令「继续」；`P5_A_ADMIN_REPORT_2026-12-19.md` |
| 2026-12-19 | v1.10 | `P5-B` 归档核心 / ARC-02 受限接管 / `memory_expand`：`domain/archive.ts`（JSON 保真损失扫描、exact/truncated/unserializable、摘要材料、逐行渲染、checkpoint 识别）、`domain/arc02.ts`（scan/tool delta/配对计数/指针文案/引用解析）、`application/ports+use-cases/memory-archive.ts`（captureEvent 归属+工具配对+冲突/不可序列化审计+savepoint、linkArchive、verify、exportSession、expandRef、refStats）、`sqlite-memory-archive.ts`（arc_event/arc_tool/arc_l0/arc_ref/audit + node:crypto sha256）、`ports+use-cases/arc02.ts` + `sqlite-arc02-store.ts` + `host/dsh/arc02.ts`（安全前缀 plan 全拒绝分支、unload 先落 arc_ref 再 compaction/*+`surfaceOp.replace` 指针、失败 invalid+尽力关锁、延迟一拍 provide/occupied/状态与 report）、`surface/tools/expand.ts`（memory_expand：A 走归档、E/F/P/D/L/T 走钩子索引，页脚/分页复用）、`config.ts` 增 capture/archive/arc02（默认与旧逐键一致）、容器装配 `memoryArchive`/`arc02`、插件 `session/event` 归档捕获 + `registerArc02`；`tools/snapshot-adapter-p5b.mjs`。验证：构建 97 源文件、`build --check` 通过、单测 **261/261**（19 文件；Node 22.23.4/24.22.1）、架构 97 文件/365 边/0 违规、快照已支持 **28/28**（新增 T1-EXP-01..10 逐字节 10/10；P5-A 7 + P4 11 无回归）、旧库 56/56、旧仓库干净。未做（P5-C/P6）：memory_doctor/memory_index、钩子索引 rebuild/gc、维护 tick/访客到期清理、memory_identity export、宿主 L0 捕获与 arc_l0 链接、17 工具注册；`S-01` 墓碑未签不引入；`R-08` 维持有条件重开；未改旧仓库/`snapshot/**`/`golden/**` | 负责人 2026-12-19 指令「继续」；`P5_B_ARCHIVE_ARC02_REPORT_2026-12-19.md` |
| 2026-12-19 | v1.11 | `P5-C` 诊断/索引/维护 tick/身份导出：`domain/diagnostics.ts`+`domain/maintenance.ts`、`application/ports/{diagnostics,maintenance}.ts`、`use-cases/{diagnose,product-stamps,maintenance}.ts`、`infrastructure/storage/{sqlite-doctor-store,sqlite-maintenance-store}.ts`+`fs/doctor-environment.ts`、`surface/tools/{doctor,index-tool}.ts`、`sqlite-hook-index.ts` 增 search/promote/countHooks/distinctIndexedIdentities；`memory_identity export` 开放（`ExportData` 旧行形状+授权+clip）；`config.ts` 增 maintenanceIntervalSeconds/consolidation/diary/decay.retrievalBoost；容器装配 `memoryDoctor`（任意可读库）与 `maintenance`（可写连接），插件装维护定时器与索引重建；清理清 stale `arc_ref`。验证：构建 109 源文件/218 产物、`build --check` 通过、单测 **264/264**（20 文件；Node 22.23.4/24.22.1）、架构 109 文件/411 边/0 违规、快照已支持 **31/31** PASS（新增 T1-DOC-01、T1-INDEX-01/02 逐字节 3/3 + 原 28 无回归）、旧库 56/56、旧仓库干净。未做（P6/P8）：17 工具注册/schema/宿主认证/testMode 闸门、宿主 L0 捕获与 `arc_l0` 链接、其余工具文本面、intake/backup/整合 tick、v13 迁移切换；`S-01` 墓碑未签不引入；`R-08` 维持有条件重开；未改旧仓库/`snapshot/**`/`golden/**` | 负责人 2026-12-19 指令「继续」；`P5_C_DOCTOR_INDEX_MAINT_REPORT_2026-12-19.md` |
| 2026-12-19 | v1.12 | `P6` 17 工具注册/宿主认证/L0 捕获/testMode 闸门：`domain/message-text.ts`（redactSecrets/storeText/TRUNCATION_NOTE/textOfContent）、`surface/tools/{schemas,tool-gate}.ts`（17 工具描述与参数 schema 逐字、eval 只读白名单与拒绝文案）、`application/ports+use-cases/memory-capture.ts`（recordMessage/noteRoute/completeTurn/emergencyFlush）、`infrastructure/storage/test-workspace.ts`（normal/eval/ingest 工作区、VACUUM INTO 隔离副本、同文件拒绝、关闭后清理）、`composition/tool-service.ts`（按后缀分派 17 工具到新用例/文本面）、`config.ts` 增 `l0.maxCharsPerMessage`/`testMode{enabled,mode,readOnly,path}`；`SqliteProductRecallStore` 实现 `MemoryCaptureStore`；`surface/tools/index-tool.ts` 增 `readOnly`（eval view 无驻留不 rebuild）；插件 `inject=[tools,systemPrompt]`，经 `defineTool` 注册 17 工具（`toolPrefix` 全链路改写、无 agent 拒绝、eval 写类工具返回拒绝文案、`memory_index` action 白名单、注册失败 dispose），`session/event` 接 `turn/start`/`request/context`/`compaction/start`/`user|assistant message`（脱敏+截断→`l0`/`l0_due`/`arc_l0`/计数，visitor purge_at），`agent/turn-stopping` 收尾，eval 跳过维护 tick；容器导出 `memoryCapture`/`toolService`/`testMode`。验证：构建 133 源文件/266 产物、`build --check` 通过、单测 **274/274**（21 文件；Node 22.23.4/24.22.1）、架构 133 文件/517 边/0 违规、快照适配器 `snapshot-adapter-p6.mjs` **56/56 PASS**（allowed=0/fail=0）、旧库 56/56、旧仓库干净。剩余：`memory_import` 完整预览/确认/别名/忽略、prompt health 提示（degradeNotice/intakeNotice）、eval 自动扫描、intake/backup/整合 tick、P8 v13 迁移切换；`S-01` 墓碑未签不引入；`R-08` 维持有条件重开（官方 A/S 仍缺 `BENCH22_DEEPSEEK_KEY_FILE`）；`R-09` 两把 token 尺子并存；未改旧仓库/`snapshot/**`/`golden/**` | 负责人 2026-12-19 指令「继续」；`P6_TOOLS_HOST_REPORT_2026-12-19.md` |
| 2026-12-19 | v1.13 | `P6 收尾` `memory_import` 完整链路 / prompt health / 可导入通知 + `refreshIntake` 6h 节流：`domain/intake.ts`（外部记录归一/过滤/截断/kind 回落/去重计划/旧计划降 fact/别名回填 prompt/解析）、`application/ports+use-cases/intake.ts`（`IntakeStore`/`MemoryIntake`、meta/pending/refresh/plan/writeIntake（instruction 审计降级、外部 tags 进 tokens、D1-F3-R1 preferences 恒 0、`intake.import` 审计）/recordImported/dismissIntake/`rebuildAliases`（批量 12、预算/超时/失败/usage_daily）/`createIntakeService`）、`use-cases/{prompt-health,intake-notice}.ts`（连续失败 3 次降级文案、60s 告警限流、每会话 3 轮通知、签名重置）、`infrastructure/storage/{intake-scan,sqlite-fact-writer}.ts`（JSON/JSONL/文本/SQLite 只读扫读、路径错误文案；导入 SQL/日用量/别名/文本更新）、`surface/tools/import-tool.ts`（清单/预览/确认/忽略/别名报告全分支逐字）、`product-recall-store.ts` 增 `sessionRoute`/`firstSessionTimezone`、`config.ts` 增 `consolidation.itemTimeoutSeconds=30`、容器装配 `memoryIntake`/`promptHealth`/`intakeNotice`（complete 仅 overrides.llm）、`plugin.ts` 三块 `guardPrompt`（仅 memory 块追加降级+导入通知）、`agent/disposed` 清理、`agent/turn-stopping` 兜底 attach、维护 tick `refreshIntake`、启动强制扫描 info 日志、`tool-service.ts` doctor 传 `promptHealth`/import 接 `runImportTool`、`surface/tools/doctor.ts` 透传、`index.ts` 补导出、`snapshot-adapter-p6.mjs` 装配 intake。验证：构建 137 源文件/274 产物、`build --check` 通过、单测 **285/285**（22 文件；Node 22.23.4/24.22.1；新增 `test/p6-import.test.mjs` 11 用例）、架构 137 文件/541 边/0 违规、快照适配器 **56/56 PASS**（allowed=0/fail=0）、旧库 56/56、旧仓库干净。剩余：P8 v13 迁移/默认切换与两把 token 尺子统一、宿主 LLM 流式桥（真实宿主补别名默认 no-model）、backup/整合 tick、官方 A/S（缺 `BENCH22_DEEPSEEK_KEY_FILE`）；`S-01` 墓碑未签不引入；`R-08` 维持有条件重开；`R-09` 两把 token 尺子并存；`PR-01` 宿主认证留宿主主体验证；未改旧仓库/`snapshot/**`/`golden/**` | 负责人 2026-12-19 指令「继续」；`P6_IMPORT_HEALTH_REPORT_2026-12-19.md` |
| 2026-12-20 | v1.14 | `P6 补尾` 滚动快照备份 / 宿主 LLM 桥：`domain/backup.ts`（`SNAPSHOT_PATTERN`/`snapshotFileName`/`snapshotNames`/`snapshotsToPrune`）、`application/ports+use-cases/backup.ts`（`BackupStore`/`BackupFiles`/`MemoryBackup`、`createBackupService`：空库跳过、`backup.lastAt` 仅目录有快照时可信、`everyHours` 节流、目录被删立刻补、同分钟同名只记时间、成功写入后修剪最新 `keep` 份逐文件容错）、`infrastructure/storage/sqlite-backup.ts`（`l0+facts+events` 计数/meta upsert/`VACUUM INTO`）、`infrastructure/fs/backup-files.ts`（目录解析/列表/最新 mtime/建目录/删除）、`infrastructure/llm/host-llm-bridge.ts` + `composition/host-llm.ts`（宿主 `listProviders/listModels/stream` → `LanguageModel`：请求/配置/自动发现路由、失败 provider 跳过与缓存、流式拼接、error/aborted/空文本抛 `Unavailable`、health/available）、`CompletionRequest` 增 `provider?/model?` 并由容器补别名透传；`config.ts` 增 `consolidation.provider/model=""` 与 `backup{enabled=true,keep=7,everyHours=24,dir=""}`；容器可写连接且启用时装配并导出 `memoryBackup`；插件 `apply` 构造宿主 LLM 桥传入容器、维护 tick 在 intake refresh 后拍快照并记日志（eval 提前返回跳过）；`index.ts` 补导出；单测 `test/p6-backup-bridge.test.mjs`（4 用例）。验证：构建 144 源文件/288 产物、`build --check` 通过、单测 **289/289**（23 文件；Node 22.23.4/24.22.1）、架构 144 文件/563 边/0 违规、快照适配器 **56/56 PASS**、旧库 56/56、旧仓库干净。剩余：整合 tick（旧 `consolidate` 模型抽取/摘要/日记/叙事/印象）、P8 v13 迁移/默认切换与两把 token 尺子统一、官方 A/S（缺 `BENCH22_DEEPSEEK_KEY_FILE`）；`S-01` 墓碑未签不引入；`R-08` 维持有条件重开；`R-09` 两把 token 尺子并存；`PR-01` 宿主认证留宿主主体验证；未改旧仓库/`snapshot/**`/`golden/**` | 负责人 2026-12-20 指令「继续继续」；`P6_BACKUP_LLM_REPORT_2026-12-20.md` |
| 2026-12-20 | v1.15 | `P6 整合 tick`（旧 `consolidate` 全链路）：`domain/consolidate.ts`（765 行：`EXTRACT_SYSTEM`/`JUDGE_SYSTEM`、`extractRules`/`extractPrompt`/`extractBatchPrompt`/`judgePrompt`、`parseJsonReply`/`parseJsonLines`、`slotFromModel`、`topicAnchor`、`blendEmotion`、`quoteMatches`、`locateSpeakers`/`attributionOf`/`quoteEvidence`、`extractionFromJson`、`toTurnUnits`、`correctionMarker`、`reconcileDue`、`worseReason`/`DEGRADE_LABEL`/`isUserSaid`）与 `domain/segment.ts`（323 行：`segmentTurns` 动态 bound/硬边界/二级分片/贪婪合并/段聚合）；`application/ports/consolidation.ts`（254 行：`ConsolidationStore`/`MemoryConsolidation` 及行与补丁类型）；`application/use-cases/consolidation.ts`（1067 行：`createConsolidationService` 防重入/自动 `ensureSession`/身份回退 `master`、`consolidateSession` 规则/模型抽取、批量预取与缺段回退、近邻判断、`maxRunSeconds` 截止保留 `token_count`、异常死信/`trace`/降级事件、`applyCandidate` 偏好区/duplicate/update/contradicts/unrelated、印象 grounding+播种、日记日上限、叙事阈值重写、预算/模型/判断降级）；`infrastructure/storage/sqlite-consolidation-store.ts`（707 行：整合 SQL 适配，含 `sessionsDue`/`pendingL0`/`insertEvent` body 判定+`event_facts`/叙事版本归档保留 3 版/`deadLetter`/`audit`/`trace`/`usage_daily`/事实与别名/边）；`composition/config.ts` 补齐 `consolidation` 19 键与 `segmentation` 7 键默认、schema 边界与 `maxRunSeconds>itemTimeoutSeconds` 校验；`container.ts` 可写连接且启用时装配/导出 `memoryConsolidation`、`memoryCapture.isDue`；`memory-capture` 端口/用例 `completeTurn` 返回是否到期；`host/dsh/plugin.ts` 维护 tick 顺序 maintain→intake refresh→backup→index rebuild→整合（错误只 warn、`degradeReasons.budget>0` 按日一次配额 warn）、tick 改 async 并保存 `requestTick`、`agent/turn-stopping` 触发；`index.ts` 导出整合公开面。验证：构建 149 源文件/298 产物、`build --check` 通过、单测 **313/313**（24 文件；Node 22.23.4 与 24.22.1 各一次；新增 `test/p6-consolidate.test.mjs` 2415 行 24 用例）、架构 149 文件/596 边/0 违规、快照适配器 `snapshot-adapter-p6.mjs` **56/56 PASS**、旧库 56/56、旧仓库干净、`git diff --check` 无输出。剩余：P8 v1–v12→v13 迁移/默认切换与两把 token 尺子统一；日记文件镜像（`syncDiary`/`diaryRoot`/`renderDiaryDay`）未移植、`rebuildAliases` 仅 import 链路；官方 A/S（缺 `BENCH22_DEEPSEEK_KEY_FILE`）；`S-01` 墓碑未签不引入；`R-08` 维持有条件重开；`R-09` 两把 token 尺子并存；`PR-01` 宿主认证留宿主主体验证；未改旧仓库/`snapshot/**`/`golden/**` | 负责人 2026-12-20 指令「继续」；`P6_CONSOLIDATE_REPORT_2026-12-20.md` |
| 2026-12-20 | v1.16 | `P6 日记镜像`（旧 `diary-mirror`/`syncDiary`）：`domain/diary-mirror.ts`（70 行：`renderDiaryDay`/`clockIn` 逐字移植——按身份分组、部署时区 `HH:MM`、无效时区回落本机时钟、zh/en 标题页脚）、`application/ports/diary-mirror.ts`（37 行：`DiaryMirrorStore`/`DiaryMirrorFiles`/`MemoryDiaryMirror`）、`application/use-cases/diary-mirror.ts`（66 行：`createDiaryMirrorService` 按天 `行数:最后createdAt` stamp 节流、limit≥1、查询/写盘失败记录 error 且下次成功清空、不抛出）、`infrastructure/fs/diary-mirror-files.ts`（21 行）、`infrastructure/storage/sqlite-diary-mirror-store.ts`（52 行：`recentDiaryDays` / `diaryOnDay` LEFT JOIN identities COALESCE 名称）；`composition/config.ts` 增 `diary.mirrorDays=14(≤365)`；`container.ts` 可写连接且 `diary.mirror` 且非 eval 相时装配/导出 `memoryDiaryMirror`（目录按库目录解析复用 `resolveDiaryMirrorRoot`；否则 null），`dispose()` 关连接前 `sync(1)`；`host/dsh/plugin.ts` apply 末尾 `sync(mirrorDays)` + info `diary mirror at <root> (<n> day file(s) written)`，维护 tick 整合后 `sync(2)` 且同一错误只 warn 一次，eval 相跳过；`index.ts` 导出日记镜像公开面；单测 `test/p6-diary-mirror.test.mjs`（600 行 10 用例：渲染/目录解析/节流与错误恢复/配置默认与上限/存储/容器装配边界/dispose 回写/插件启动与 tick/写失败 warn 一次恢复）。验证：构建 154 源文件/308 产物、`build --check` 通过、单测 **323/323**（25 文件；Node 22.23.4 与 24.22.1 各一次）、架构 154 文件/610 边/0 违规、快照适配器 **56/56 PASS**、旧库 56/56、旧仓库干净（HEAD `cbe5ab8` 未改）。剩余：P8 v1–v12→v13 迁移/默认切换与两把 token 尺子统一；官方 A/S（缺 `BENCH22_DEEPSEEK_KEY_FILE`）；`rebuildAliases` 仅 import 链路（与旧版一致）；`S-01` 墓碑未签不引入；`R-08` 维持有条件重开；`R-09` 两把 token 尺子并存；`PR-01` 宿主认证留宿主主体验证；未改旧仓库/`snapshot/**`/`golden/**` | 负责人 2026-12-20 指令「继续」；`P6_DIARY_MIRROR_REPORT_2026-12-20.md` |
| 2026-12-20 | v1.17 | `P8-1 迁移器`（旧库 v1–v12→v13）：`infrastructure/storage/v13-migrator.ts`（580 行：`planV13Migration` 只读计划/重建表与索引差异/附加表保留/精度回填计数/quick_check+foreign_key_check 警告；`migrateV13` 强制迁移前快照 `VACUUM INTO`、临时库单事务 v13 DDL+逐表复制+精度回填+FTS rebuild、行数/完整性/外键校验、原子替换与快照回滚；`readSnapshotVersion`）、`write-schema.ts` 增 `facts_slot` 索引并导出 `applyWriteSchema`、`index.ts` 导出迁移 API；单测 331/331（26 文件，新增 `test/p8-migrate.test.mjs` 8 用例）、架构 155 文件/613 边/0 违规、快照 56/56 PASS、旧库 56/56、迁移后重放 56 用例状态全同且输出 55/56 逐字节同（doctor 显示 v13/文件大小）；剩余 P8-2 默认切换/回滚演练、两把 token 尺子统一；`S-01` 墓碑未签不引入；`R-08` 维持有条件重开（官方 A/S 仍缺 `BENCH22_DEEPSEEK_KEY_FILE`）；`R-09` 两把尺子并存；`PR-01` 宿主认证留主体验证 | 负责人 2026-12-20「好的，继续」+ `P8_MIGRATION_REPORT_2026-12-20.md` |
| 2026-12-20 | v1.18 | `P8-2 默认切换/回滚/尺子统一`：容器 `sqlite-rw` 对已存在 v1–v12 旧库默认自动迁移（`storage.autoMigrate=true`；先强制 `VACUUM INTO` 快照，失败源库不变；`storage.migrated` 日志）、`autoMigrate:false` 保持旧拒绝行为；`rollbackV13`（校验快照 v1–v12 与完整性→临时文件原子替换、清 `-wal/-shm`、恢复后再校验、快照保留）；`tools/migrate-v13.mjs`（plan / migrate [--dry-run] / rollback / drill）；两把 token 尺子统一为「最终守卫共用保守 `heuristicTokenCounter`（与阀门同一单例）：memory/persona 上限 `memoryContext.maxPromptTokens`（2000/硬顶2100）、hooks 上限 `hooksBudgetTokens`；`fitTextToTokenBudget` 末尾整行裁剪保前部；旧 `legacyEstimateTokens` 降级为仅复现 golden 布局/`loom_hooks.tokens` 的兼容数字」；单测 339/339（28 文件，新增 `test/p8-switch.test.mjs` 4 用例、`test/p8-unify-tokens.test.mjs` 4 用例）、架构 155 文件/616 边/0 违规、快照 56/56 PASS（golden 零变化）、旧库 56/56、drill 实测迁移 47–90ms/回滚 9–15ms（<5 分钟）；剩余 `S-03`/`E-01`/`E-07` 未签按建议默认、双平台 CI 本机仅 Windows、官方 A/S 仍缺 `BENCH22_DEEPSEEK_KEY_FILE`、`S-01` 墓碑未签不引入、`R-08` 有条件重开、`R-09` 2000/2100 不变（产品面按块守卫，未做跨块总账）、`PR-01` 留宿主主体验证 | 负责人 2026-12-20「继续」+ `P8_SWITCH_TOKENS_REPORT_2026-12-20.md` |
| 2026-12-20 | v1.19 | `714 端到端实跑（真实模型）+ sqlite-rw 产品面连接修复`：仓外 `bench-e2e-714/`（`build_packets.mjs` 取面→`answer_deepseek.py` DeepSeek 作答→`judge_deepseek.py` 按官方 `judge-prompt.md` 判分→官方 `grade.py prepare/score`）对 714 独立套全卷 714 题跑真实端到端；**新实现生产插件路径（`memoryCapture.recordMessage`+`memoryConsolidation.consolidate`）694/714=97.2%**、旧 0.2.79 同答题/同判分模型 693/714=97.1%（差 1 题属噪声，持平未掉队）、新实现直写 `ingestTurn` 路径 687/714=96.2%（非插件路径、无整合/印象）、旧 0.2.58 历史答卷同判分 674/714（历史 673/714，逐题一致 96.8%）；**E2E 暴露并修复**：`container.ts` `productConnection = compatConnection ?? connection` 在 `sqlite-rw` 下把产品面接在只读连接，全新 v13 库无 `loom_*` 三表、`memory_expand` 714 题 100% 失败（修前 644/714 不作产品水平）→ 改为 `compatConnection ?? writeConnection ?? connection`（`SqliteHookIndex` 构造器幂等建表、`noteAccess/rebuild/nudge/trace` 可用；`compat`/`readonly` 不变）并新增 `test/p8-switch.test.mjs` 第 5 用例；验证 `build --check` 通过、单测 **340/340**（28 文件，Node 22.23.4 与 24.22.1）、架构 155 文件/616 边/0 违规、快照适配器 56/56 PASS、旧库 56/56、旧仓库 `cbe5ab8` 干净；**非 2.2 官方 A/S**（仍缺 `BENCH22_DEEPSEEK_KEY_FILE`）、答题与判分同模型（同源偏差，新旧同尺可比）、单次运行；DeepSeek 余额实查 7.33→0.30 元（本轮共扣 7.02 元，覆盖约 4.6 个等价完整轮次：烟测 + 0.2.58 仅判分 + 修复前 + 3 个全长臂，约 1.5 元/轮；中途报的 1.96 为偏早读数有误）；下一步 2.2 dev 官方 A/S 或同套非官方读数，`ingestTurn` 是否接入插件捕获链路待单独决策；`S-01` 墓碑未签不引入、`R-08` 有条件重开、`R-09` 2000/2100 不变、`PR-01` 留宿主主体验证；未改旧仓库/`snapshot/**`/`golden/**` | 负责人 2026-12-20「这是之前的，不看覆盖面，先给我跑一次实际的端到端，看看正确率」+ `E2E_714_REPORT_2026-12-20.md` |
| 2026-12-24 | v1.20 | 用交付包 `dsh-memory-loom-0.3.0.tgz`（解包 `dist/index.js` 与工作树逐字节一致）经阶段 B 桥跑 2.2 dev 无密钥一轮：桥自检 12/12、官方泄漏哨兵 0/24、离线检索面（主榜 797 + 自然 tier A 76）与 P3-B **逐行完全相同**（any 51.9% / all 25.3%、X reached 50.0% / X4 76.9%、token 中位 1967 / 1969、max 2000、degraded 0、leak 0）；模拟端到端（同 P2-D 协议：主榜 240 抽样 + 自然 95 探针/150 轮，确定性摘录读者 + 16 子代理判分 + 24 题盲复核）：主榜 pass **28/240=11.7%**（M01 21 / M02 7）、M01 A 17.85 / S 21.51、M02 A 5.32 / S 11.32；自然 A 6.57 / S 12.57（X reached 54.3% / X4 76.9%，reached 且用到仅 5.3%）；综合 S 14.49 / A 9.08；与 P2-D（30/240、S 14.83 / A 9.22、X reached 25.7%）相比在读者地板噪声内持平（同题 7 得 / 9 失），X 到达率大幅提高但确定性摘录读者无法转化为分；盲复核 24/24 通过一致（required 数组 22/24，无分歧需裁定）；泄漏 0 / 污染 0 / 判分格式失败 0；**非官方 A/S**（缺 `BENCH22_DEEPSEEK_KEY_FILE`，按约定不调真实模型 API、余额 0.30 元），不可与 qwen-base 比较；`R-08` 维持有条件重开、`R-09` 2000/2100 不变、`R-10` 默认不变；交付包/源码/旧仓库/`snapshot/**`/`golden/**` 均未改 | 负责人 2026-12-24「好的，接下来，跑一轮 2.2」+ `BENCH22_E2E_030_REPORT_2026-12-24.md` |
| 2026-12-25 | v1.21 | 方向 0 归因 + 方向 2 准入证明书/受约束替换：主榜 dev 628 有证据题中 hit 228（36.3%）/ valve_miss 27（4.3%，池内 10.6%；budget 19、below-threshold 9）/ pool_miss 373（59.4%）；2a 6 谓词证书（`loom.admission.v1`，`polarity:lexical-only` 缺口，挂 trace 不进 prompt）、2b 影子一对一受约束替换（覆盖全部义务且严格更多、成本不增、冲突封闭、一对一；加保守约束 `incumbent_keyword_obligation` 与 `empty_incumbent_needs_two_keywords`：首版 5+/3- → 最终 3+/0-，544 对/283 行，影子输出与基线 diff 0）、2c `memoryContext.admissionReplace` 默认 `true` 写回（不增卡数、不升 2100）；after any 51.9%→52.4%（329/628）、all 25.3%→25.5%（160/628）、tokens 中位/P95 1967/1999→1964/1998（max 2000、mean 1803.1→1796.6）、leak 0、degraded 0、gained 3（`M01-G190/s2` 3707、`M01-G149/h` 3825、`M02-G130/e` 4504）/ lost 0；单测 344/344、架构 157/625/0、快照 56/56；714 子代理复跑产物与 12-20 逐字节同、694/714 持平（生产路径不经阀门，未调模型 API）；新包 `dsh-memory-loom-0.3.1.tgz`（319 文件，sha256 `b5ee8a3c…32a`）；方向 1/3 未单独做（理由见报告 §6），冻结项与 `R-08/09/10` 不变，旧仓库/`snapshot/**`/`golden/**` 未改 | 负责人 2026-12-25 贴入分析 +「先分析，找出具体实现方法，再实现，做完后，然后用子代理跑一遍714，看是否有进步」+ `ADMISSION_VALVE_REPORT_2026-12-25.md`、`PACKAGE_READY_2026-12-25.md` |
| 2026-12-26 | v1.22 | `语义向量补召回通道（bge-small-zh-v1.5）`：按负责人指定模型新增 `infrastructure/embedding/{bert-tokenizer,local-bge}.ts`（自写 BERT WordPiece 只读 `tokenizer.json`；本地 bge-small-zh-v1.5 q8 ONNX 24.0MB、512 维、4 层、词表 21128，懒加载 `onnxruntime-node` 可选依赖，`[CLS]` 池化+L2 归一化，按长度排序分批）、`infrastructure/retrieval/{semantic-index,semantic-channel}.ts`、`infrastructure/storage/sqlite-semantic-index.ts`（仅只读连接+进程内派生向量缓存、不写库/不索引 l0、FNV-1a+长度增量嵌入、查询前缀+LRU 128、top-k 确定性排序）；`RecallChannel` 增可选 `strengthWeight`，`compileMemoryContext` 通道强度 `(1-index/total)*weight`（缺省 1、夹 0..1）；`config.embedding`（`mode=off|local` 默认 off、`modelDir/modelId/queryPrefix/maxHits=8/minSimilarity=0.4/strengthWeight=0.6/maxDocs=20000/batchSize=32/threads=4`）；`container` 在 `mode=local` 追加第 4 通道 `semantic` 并设 `services.embedding`；模型三文件随包（`files` 含 `models`，`optionalDependencies.onnxruntime-node ^1.22.0`）；`bench-p2c/valve_probe.mjs` 增 `--semantic/--sem-k/--sem-min/--sem-weight/--sem-maxdocs/--ids`、`compile_ms/semantic_selected/semantic_selected_refs/semantic_trace` 与 `sem_diff.mjs`；2.2 dev 离线检索面全量 797 题（mode=local 默认参数）有证据 628 题 any 51.9→**58.1%**（326→365，+42/−3 行）、all 25.3→**28.8%**（159→181，+24/−2）、tokens 中位/P95 1967/1999→**1968/1998**（max 2000、均值 1803.1→1823.2）、leak 0、degraded 0、确定性两次 M01 前 24 题逐字节同；分 persona M01 any 61.0→71.1%（+31/−0）、M02 43.3→45.8%（+11/−3）；42 个新增 any 行全部有 semantic 选中卡进入 selected（763/797 行、3033 卡）；负向 4 行 trace 定位（`M02-G189/b`、`M02-G152/h`、`M02-F16/b` 预算竞争；`M01-G148/a` 2b 替换链 all-only），调低 `strengthWeight` 0.4/0.3 子集 46 题实测新增丢失 7/13、负向恢复 0/1 故否决，保持默认 0.6/0.4/8；单测 **355/355**（29 文件，新增 `test/semantic.test.mjs` 11 用例）、架构 **162 文件/647 边/0 违规**、快照 **56/56** PASS、build 324 文件；新包 `dsh-memory-loom-0.3.2.tgz`（332 文件、16,628,724 B、sha256 `321293f8…54f2`）；默认 `embedding.mode=off` 保持 0.3.1 行为/测试/快照不变，语义只接阀门 `memoryContext.compile`（产品面/714 路径不变、本轮未重跑 714、未调真实模型 API）；未改旧仓库/`snapshot/**`/`golden/**`；`R-01/R-02/R-04/R-08` 解冻落地、`R-03` 关闭、`R-09`（2000/2100）与 `R-10` 不变 | 负责人 2026-12-26「好的，加一条语义向量的链路，语义向量模型，就用：bge-small-zh-v1.5 是 4 层 BERT、词表仅 21128、512 维、512 token，FP32 才 95.8MB，量化 ONNX 版约 24MB」+ `SEMANTIC_CHANNEL_REPORT_2026-12-26.md` |
