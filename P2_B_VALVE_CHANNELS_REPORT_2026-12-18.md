# P2-B 只读通道 / 证据读取 / 编译服务装配 实施报告 · 2026-12-18

> 批次：`P2-B`（v12 只读 `EvidenceReader` + `lexical` / `due` / `entity` 三通道 + 最近对话接入 + `memoryContext` 配置/服务/容器接线 + 单测）
> 依据：负责人 2026-12-18 指令「不忙验收，其他功能做完没有？那就接着下一批次」；`VALVE_DESIGN_2026-12-18.md`、`REFACTOR_MASTER_PLAN_2026-12-17.md`（v1.3）、`LEGACY_VALVE_NOTES_2026-12-18.md`、`BENCH22_CONTRACT_NOTES_2026-12-18.md`
> 状态：**等待验收**。未 commit / 未 push / 未 reset / 未 stash；未改旧仓库 `C:\Users\shaoz\Documents\GitHub\dsh-memory-loom`、`snapshot/**`、`golden/**`（仍 `candidate`），未写旧库（`G-02`）。

---

## 0. 结论

P2-A 交付的是阀门纯逻辑（候选 ref + 证据卡 → 选择 → 渲染）；本批把**真实只读链路**接上，并把 `LoomServices.memoryContext` 作为可调用的编译服务装配出来：

```
sqlite-readonly 打开 v1–v12 库
  → SqliteRecallStore（唯一 SQL 出口：FTS BM25 / 实体成员扫描 / 到期数值扫描）
  → 三通道并行：lexical（严格 AND，命中<3 时刻放宽 OR + 0.25 包含度守卫）
                 due（不看查询词，按 now 分 overdue / dueNow / upcoming / open）
                 entity（token 成员扫描；聚合题全量、普通题每层 ≤12）
  → SqliteEvidenceReader.loadCards（只读、按 scope 过滤、压缩陈述、sourceTurns、簇键、到期 flag）
  + EvidenceReader.recentTurns（最近对话，沿用编译用例的 30% 份额规则）
  → selectEvidence → renderMemoryContext（硬顶 ≤ maxPromptTokens ≤ 2100）
  → LoomServices.memoryContext.compile(request)
```

实测 fixture 编译结果（`memoryContext.maxPromptTokens=800`，`now=2026-01-16` 上海时区窗口内）：

- `我对什么过敏` → 选中 `fact:2`（`need:kw:过敏`）+ 到期段 `fact:4/3/5` + 最近 6 轮，`tokens=361`，`degraded=[]`；
- `今天有什么要做的` → `due` 需求覆盖，到期三段全部进入【到期与约定】；
- `我一共对香菜过敏几次` → 词法放宽找到 `fact:2`/`event:4`，实体通道补出 `preference:2`；
- 同一请求两次编译 `text/tokens/trace/usedTurns` 逐字节一致；越权 scope 编译直接抛 `Unauthorized`（fail closed，不降级）。

仍未交付：`P2-C` 基准适配器与 dev 读数（`R-08` 语义通道继续有条件重开）、P3 写入/整理与 `duePrecision` 修复。

---

## 1. 交付清单

全部位于 `_pkg-build/p0a1/next-src-6d11c44/`（P2-A 最终状态 → 本批 20 个文件变更：8 改 + 12 增；相对 P2 开始前基线为 28 个文件）：

| 文件 | 类型 | 行数 | 职责 |
|---|---|---:|---|
| `src/infrastructure/storage/scope-guard.ts` | 新增 | 68 | 只读检索/物化共用授权闸门：可信 scope → 会话归属（`sessions.identity_id`）→ `mayRead`；无会话时读 `scope.identityId`；失败统一 `Unauthorized` |
| `src/infrastructure/storage/recall-store.ts` | 新增 | 311 | 只读查询层：`facts/events/preferences/l0` 四张 FTS 的 BM25（按实际列映射权重）+ 过滤 `status/isolated/active/purge_at`；实体成员扫描（匹配计数与 LIMIT 在 SQL 内完成）；`dueFacts` 只取未结 plan / 带期限列活跃行 |
| `src/infrastructure/storage/evidence-reader.ts` | 新增 | 566 | v12 证据卡物化：`fact/event/preference/l0/doc`；`source_ids`、`l0_from..l0_to`、`source_l0` → 真实 `sourceTurns`（经 `l0.turn`、identity+session 约束）；`event_facts`/覆盖事件归簇；`evidence` JSON 的 promisor/quoteVerified → certainty；`now` 驱动的 `dueToday/overdue`；l0 200 字、doc 300 字截断 |
| `src/infrastructure/retrieval/recall-index.ts` | 新增 | 27 | 通道只依赖的最小索引接口（`SqliteRecallStore` 结构化实现，通道不写 SQL） |
| `src/infrastructure/retrieval/fts-query.ts` | 新增 | 50 | FTS5 表达式编译：逐词引号转义、严格 AND（≤24）/ 宽松 OR（≤12）、过滤无 token 字符 |
| `src/infrastructure/retrieval/lexical-channel.ts` | 新增 | 145 | `lexical`：四层 FTS；严格命中 `<3` 且多关键词时放宽 OR（×0.55），用命中关键词占比 ≥0.25 守卫；严格档优先，合并去重限量 |
| `src/infrastructure/retrieval/structured-due-channel.ts` | 新增 | 85 | `due`：**无条件运行**；按日期列（不看 `duePrecision`）分 `overdue / dueNow / upcoming / open`，桶降序→关键时间升序→id 升序，上限 12 |
| `src/infrastructure/retrieval/entity-aggregate-channel.ts` | 新增 | 76 | `entity`：token 成员扫描 `facts/events/preferences`；聚合题每层 cap=`limit`，普通题 `min(limit,12)`；score=命中词数 |
| `test/retrieval.test.mjs` | 新增 | 492 | 12 个单测（见 §4） |
| `src/application/use-cases/compile-context.ts` | 修改 | 433 | 追加 `MAX_MEMORY_PROMPT_TOKENS=2100`、`MemoryContextService` / `createMemoryContextService`（装配期硬顶校验）；通道/读取/最近对话的 `Unauthorized` 改为 fail closed 重抛；`loadCards` 传 `{ now }` |
| `src/application/ports/evidence-reader.ts` | 修改 | 32 | `loadCards(scope, refs, options?: { now? })` |
| `src/application/services.ts` | 修改 | 47 | `LoomServices.memoryContext: MemoryContextService` |
| `src/composition/config.ts` | 修改 | 51 | `memoryContext`: `maxPromptTokens`（默认 2000，schema `.max(2100)`）、`includeRecent`、`recentLimit`（1..50，默认 6）、`limitPerChannel`（1..200，默认 40）、`timeZone`（默认 `Asia/Shanghai`） |
| `src/composition/container.ts` | 修改 | — | `AdapterOverrides.memoryContext?`；`sqlite-readonly` 时装配三通道 + reader + `HeuristicTokenCounter` + `createMemoryContextService`；否则 `UnavailableMemoryContext`（fail closed） |
| `src/infrastructure/placeholder/unimplemented.ts` | 修改 | — | `UnavailableMemoryContext`（抛 `Unavailable`，不伪装空结果） |
| `src/index.ts` | 修改 | — | 导出 `createMemoryContextService`、`MAX_MEMORY_PROMPT_TOKENS` 与服务相关类型 |
| `src/domain/types.ts` | 修改 | — | `MemoryLayer` 增加 `"preference"`（此前 P2-A 通过编译断言发现） |
| `src/infrastructure/storage/sqlite-memory-repository.ts` | 修改 | — | `LAYER_TABLE` 补 `preference: "preferences"` |
| `src/application/context/plan-query.ts` | 修改 | 94 | 实测修正：虚词字表去掉 `看`（保留「看房/看病」）；见 §3 |
| `ARCHITECTURE.md` | 修改 | 120 | 目录树/能力状态更新到 P2-B；未拆出目录移除已交付项 |

仓外文档（`C:\Users\shaoz\Desktop\re-loom\`）：`P2_B_VALVE_CHANNELS_REPORT_2026-12-18.md`（本报告）、`P2_B_FINAL_DIFF_2026-12-18.diff`（相对 P2 开始前基线的累计 diff）、`P2_B_DELTA_DIFF_2026-12-18.diff`（相对 P2-A 交付状态的增量 diff）、`P2_B_FILES_2026-12-18.sha256`；同步更新 `VALVE_DESIGN_2026-12-18.md` §5/§7 交付状态、`REFACTOR_MASTER_PLAN_2026-12-17.md` §9（v1.3）。

---

## 2. 关键实现口径

### 2.1 证据读取（`SqliteEvidenceReader`）

- **只读**：构造时拒绝非只读连接；只做 `SELECT`。缺表/缺列按 v1–v12 结构画像降级（无该表 → 空；缺列 → 视为旧默认值）。
- **授权与隔离**：`loadCards` 先经 `authorizeReadScope(scope)` 解析可读身份（有会话上下文先校验 `sessions.identity_id` 归属 + `mayRead`；无会话用 `scope.identityId`）；SQL 同时带 `identity_id` 与 `id IN (...)`，跨身份/不存在/非法/重复 ref 一律跳过，不泄露存在性。`l0` 额外受当前会话 `session_id` 约束（混合会话 `s-mixed` 中其他身份的 l0 不会串入）。
- **证据卡映射**：
  - fact：`kind=plan 且 resolved_at IS NULL` → `plan`；`preference/instruction` → `preference`；否则 `fact`。`status=superseded` → certainty `outdated`；否则按 `evidence.promisor` / `quoteVerified`：`user` 且非未验证 → `stated`；`both` 且已验证 → `stated` 否则 `inferred`；`assistant/ai/bot` → `inferred`；其余/缺失 → `unverified`。时间 `time.at = updated_at ?? created_at`，活跃未结的期限列 → `time.dueAt = expires_at ?? due_from` 与 `duePrecision`（读 `evidence.duePrecision`）。
  - flags：`pinned`；未结 plan → `unresolved`；`now` 给出时 `expires_at < now` → `overdue`，`due_from <= now <= expires_at` → `dueToday`。不给 `now` 时不派生这两个 flag。
  - event：文本取 `summary`（空回落 `title`）；`started_at/ended_at` 为区间；`archived` → `outdated`，其余 `inferred`；`sourceTurns` 从 `l0_from..l0_to` 的真实 `l0.turn`（identity+session 约束）取得。
  - preference：只接受 `active`（缺列视为活跃）行；`stated`；`source_l0` 为 NULL 时 `sourceTurns=[]`（fixture 全部 NULL，不猜测相邻轮）。
  - l0：`quote` 200 字截断；被活跃事件区间覆盖时 `clusterKey=event:<id>`，否则 `l0:<id>`。
  - doc：`title：body` 300 字截断；`inferred`。
- `recentTurns(scope, sessionId, limit)`：先授权；按 `id DESC LIMIT` 取后翻回时间正序；非法 limit → `InvalidArgument`。

### 2.2 三个基础通道 + 最近对话

- **`lexical`**：v12 四张 FTS 权重口径来自旧版（facts 5/1/2/5、events 5/1/1/0、preferences 5/1、l0 5/1），实际列按结构画像映射，缺表/缺权重自动退化为空/默认；`bm25` 取负得正分。严格档全关键词 AND；严格命中 `<3` 且关键词多于 1 个时，前 12 词 OR 放宽（分数 ×0.55），并要求该行至少命中 `ceil(0.25×关键词数)` 个关键词（复用实体扫描计数）才保留；l0 不参与放宽档，避免原话噪声。严格档排前，宽松档只补严格档没出现的 ref。
- **`due`**：**不看查询词**也运行（`due_day` 失败根因之一是旧版只按词检索、日期列无人扫）；只读 `kind/due_from/expires_at/resolved_at` 数值列，不依赖 `duePrecision`。分类桶：`overdue`(4) `expires_at < now`；`dueNow`(3) `due_from <= now <= expires_at`；`upcoming`(2) 其余带日期；`open`(1) 无日期未结 plan；非 plan 且无日期的行忽略。排序：桶降序 → `expires_at ?? due_from` 升序（无日期最后）→ id 升序；本通道上限 `min(limit, 12)`，避免陈年计划淹没提示词，是否入选仍由选择器按需求/预算决定。
- **`entity`**：按关键词 token 成员扫描三表（`tokens || aliases/title || tags || alias_tokens`，仅实际存在的列）；**匹配计数与过滤/排序/LIMIT 都在 SQL 内完成**（避免旧写法先按 id 取前 N 行再在 JS 过滤导致高 id 命中丢失）。聚合题（`plan.aggregate`）每层 cap=`limit`，普通题 `min(limit, 12)`；`score=matched`。
- **最近对话**：不新增通道；编译用例直接调 `EvidenceReader.recentTurns(scope, sessionId, recentLimit)`，按「从新到旧试装，最多占预算 30%，按时间顺序展示」接入（P2-A 已实现，本批提供真实 reader）。

### 2.3 配置与服务装配

- `memoryContext` 默认：`maxPromptTokens=2000`、`includeRecent=true`、`recentLimit=6`、`limitPerChannel=40`、`timeZone="Asia/Shanghai"`。schema `max(2100)`，`createMemoryContextService` 再校验一次（>2100 或非正整数直接 `InvalidArgument`，不静默截断——落实 `R-09`）。
- `createMemoryContextService(deps, options)` 绑定固定预算/时段参数，暴露 `compile({ scope, sessionId, query, now })`。
- 容器：`storage.mode=sqlite-readonly` 打开库后装配上述链路并把服务挂到 `LoomServices.memoryContext`（支持 `AdapterOverrides.memoryContext` 覆盖）；其余模式装配 `UnavailableMemoryContext`，`compile` 始终抛 `Unavailable`（不返回空文本冒充「没有记忆」）。

---

## 3. 过程中实测发现并修正的两处问题（附证据）

1. **`planQuery` 虚词字表误杀「看房」**：实测 `keywordsOf('我打算周几去看房')` 因 `看` 在虚词表里把 `去看`/`看房` 都过滤掉，只剩 `打算/算周/周几/几去`，fixture 的 `fact:3/event:3` 只能靠别的词碰运气。把 `看` 从 `STOP_CHARS` 移除（与 P2-A 移除 `过` 同类），现输出 `['打算','算周','周几','几去','去看','看房']`；「看房」类问题严格档失败后经放宽档 +0.25 守卫命中 `fact:3/event:3`。既有单测（`过敏`、`React 和 Node22 的区别`、`今天 天气 怎么样`）不受影响。
2. **实体扫描 LIMIT 截断高 id 命中**：原实现 `SELECT id, blob FROM table WHERE identity_id=? ORDER BY id ASC LIMIT cap` 后在 JS 里计数匹配再排序 —— 表行数超过 `cap` 时，id 靠后的高匹配行根本没被取出。改为 SQL 内逐词 `LIKE` 计数、`WHERE (任一命中)`、`ORDER BY matched DESC, id ASC LIMIT ?`；新增回归单测（mini 库中 id=3 命中 2 词、cap=1 仍返回 id=3）。

另：`MemoryLayer` 在 P2-A 编译时即发现缺 `"preference"`，本批补上并让仓储 `countLayer` 支持 `preference`。

---

## 4. 验证记录

环境：Windows，`node v22.23.4`（默认）与 `node v24.22.1`（`C:\Program Files\nodejs\node.exe`）；工作目录 `_pkg-build/p0a1/next-src-6d11c44`。

| 检查 | Node 22 | Node 24 |
|---|---|---|
| `node tools/build.mjs --check` | ✓ 通过 | ✓ 通过 |
| `node tools/test.mjs` | ✓ **109/109**（10 个测试文件；本批新增 `test/retrieval.test.mjs` 12 个） | ✓ **109/109** |
| `node tools/architecture.mjs`（R1–R8） | ✓ **53 文件 / 219 条依赖边 / 0 违规** | ✓ 同左 |

- 快照回归：`node snapshot/verify.mjs --impl "C:/Users/shaoz/Documents/GitHub/dsh-memory-loom/lib/index.js"` → `pass=56 allowed=0 allowed-pending=0 fail=0`；`fixture/base.db` 与 `snapshot/golden/**` 未改写（时间戳/fixture 字节不变），`golden` 仍为 `candidate`。
- 只读与隔离：所有测试在临时目录的 fixture 副本上跑；`SqliteRecallStore` / `SqliteEvidenceReader` 构造拒绝非只读连接；`active=0` 偏好不被 FTS/实体通道召回也不被 reader 物化；主人 `s-master` 读不到 `id-lin` 的 fact/preference/l0，跨会话请求抛 `Unauthorized`。
- 新增单测清单（`test/retrieval.test.mjs`，12 个）：FTS 表达式编译/转义/截断；lexical 严格四表 BM25 排序限量；lexical 放宽 + 0.25 守卫（P2 被词法守卫压掉但实体通道可见）；lexical 身份/会话隔离 + 不可信 scope；entity 聚合/普通 cap 与排序；entity SQL 计数/LIMIT 回归 + 缺 FTS 表降级；due fixture 三阶段分类与限量 + 越权；due 分类（overdue/dueNow/upcoming/open、非 plan 无日期忽略）；EvidenceReader 卡映射（含 `now`、`sourceTurns`、簇键、截断、非法/越权 ref 跳过）；EvidenceReader 不可信 scope + `recentTurns`；`active=0` 偏好只读过滤；配置默认/上限/`createMemoryContextService` 硬顶/无库 `Unavailable`/只读库容器端到端（预算、确定性、越权 fail-closed）。

### Diff 自检

- 基线：`P2_BASELINE_BEFORE_2026-12-18.diff`（P2 开始前，未改，sha `bd4000d4…`）；另用 `P2_FINAL_DIFF_2026-12-18.diff` 与 `P2_FILES_2026-12-18.sha256` 重建 P2-A 交付状态：**13 个 next-src 文件 sha256 全部与 P2_FILES 一致**（`P2_FILES` 另含文档 8 项）。
- `P2_B_DELTA_DIFF_2026-12-18.diff`：**20 个文件**（8 改 + 12 增），2334 行；应用到重建的 P2-A 状态后与当前工作树**逐文件 sha256 一致**（70 个非 `dist` 文件）。
- `P2_B_FINAL_DIFF_2026-12-18.diff`：**28 个文件**（相对 P2 开始前基线的 P2-A+P2-B 累计），4624 行；应用到重建的 P2 开始前基线后与当前工作树一致。
- 注意：本机系统级 `core.autocrlf=true`，在 Windows 上应用这些 LF diff 需 `git -c core.autocrlf=false apply …`（diff 生成时临时仓库已固定 `core.autocrlf=false`）。

---

## 5. 未做 / 已知边界（诚实登记）

- **P2-C 未开始**：仓外基准适配器（阶段 A）与 dev 读数尚未做，`R-08` 语义通道仍未启用（无 embedding/rerank）；本批只把无向量链路接通。
- **词法关键词噪声**：`planQuery` 的二三元切片仍会为「周几」「一下」这类片段产生无意义二元组（如 `算周`/`敏几`）；本批只修了实测会误杀实词的字；需在 P2-C 读数中评估是否补词表/同义/权重。
- **放宽档守卫**：通过 `entity*` 500 条上限的扫描计数实现；若单身份某表命中词超过 500 条，部分放宽候选会因不在计数表内被丢弃（保守方向，不让噪声进入），后续如需可改为 SQL 直接返回命中词数。
- **`due` 通道无条件运行**：每次提示词都会带未结/到期事实（上限 12 条），真实大数据量下是否挤占预算需 P2-C 读数观察；当前 fixture 下 `tokens` 361/800。
- **未接入的旧记忆源**：`impressions`、`diary`、`narrative`、`persona`、`l0_due` 未做证据卡（属 P4/P5 或后续评估）；`doc` 已可读。`duePrecision` 仍读 `facts.evidence` JSON（写侧修复在 P3）。
- **无宿主工具/提示块接线**：`memoryContext` 目前仅通过 `createLoomNext(...).services.memoryContext` 可调用；P2-C 适配器直接用它，P4 才接回宿主。

---

## 6. 下一步

1. **P2-C**：在仓外写 2.2 基准适配器（阶段 A：旧版 ingest 建 v12 库 → 新版只读 `memoryContext.compile` 作为 `Retrieval.prompt`，`used_turns` 仅取 `compiled.usedTurns`），跑开发集读数（三榜 A/S、X/H/Y/N0/Z 分项、`reached`、`due_day`、token 中位/P95、C）。按 `R-08` 和读数决定语义通道 / rerank 是否接入（一次只动一项做消融）。
2. **P3**：写入/整理/抽取与 `duePrecision` 同写同更新（阶段 B 对照）。
