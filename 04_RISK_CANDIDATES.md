# 04 候选问题清单（P0×4 / P1×4 / P2×4）

**这些是"候选"，不是定论。**每条都给证据行号、影响面、以及**你可以怎么独立证伪**。
排序依据：会不会让"替换旧版"这件事在某个具体场景下失效，而不是代码好不好看。

---

## 先说你那三点肯定，我复核的结果

| 你的判断 | 我的复核 | 依据 |
|---|---|---|
| 分层规则可自动检查 | **成立**，且检查器不是装饰 | `tools/architecture.mjs` 解析 32 文件 107 边；R1–R6 是断言，`architecture.test.mjs` 把它纳入 37 用例 |
| 未实现功能明确失败 | **成立** | 默认装配 5 处指向 `refusingAuthorizer` / `Unimplemented*` / `Unconfigured*`（`container.ts:76-91`）；空数组/空串冒充"查过了"的情况我没找到 |
| 旧版保持不动 | **成立** | `git diff --stat HEAD -- src parts lib test package.json .github` 为空；旧构建 sha 仍 `8deddd2b…` |

---

## P0-1 写入面整体缺席：17 个工具里 13 个没有落点，写入侧 0 个

**证据**：`03_MIGRATION_MAP.md` 第 1 节。`MemoryRepository` 只有 6 个方法
（`ports/memory-repository.ts:31-45`），全部围绕 L0 原话；`recordTurn` 是唯一用例且只写 L0。

**影响**：这不是"实现没写完"，而是**下一批的入口被锁死**。旧版真正产生价值的是
fact/plan/persona/event 四层（`memory_write` / `settle` / `resolve` / `persona` / `pack` / `episodes`），
这四层现在一条契约都没有。先做检索（T1）会在"没有 fact 可检索"的空库上跑。

**建议你先验这一条**：把 `03` 表里 13 个 ⛔ 行，逐行在 `next/src` 里搜一遍关键词
（`writeFact` `settle` `resolve` `persona` `pack` `episodes` `forget` `handoff` `import`）。
我预期你搜不到任何生产代码命中——如果搜到了，说明我这张表错了，那更值得先修表。

---

## P0-2 写路径没有 `AccessScope`：`appendTurn` 是绕过点，且会话归属校对无人调用

**证据**：

- `MemoryRepository.appendTurn(turn: RawTurn)` —— **第一个参数不是 scope**，
  注释写"写权限在调用方已校验，仓储只做形状与主键检查"（`ports/memory-repository.ts:30`）。
- 唯一的校验在用例里：`assertMayWrite(deps.scope, turn.identityId)`（`record-turn.ts:34`）。
- `SessionOwnership` 接口（"从会话反查身份，是 Host Adapter 校对 scope 的唯一依据"，
  `ports/memory-repository.ts:44-46`）**全仓零引用**：`grep -rn SessionOwnership next/src next/test` 只有声明那一行。

**影响**（正是你问的"调用方能不能伪造 identityId"）：

1. 任何新增写入方（T15 导入、整合、人设、归档）只要不经过 `recordTurn`，就能直接
   `appendTurn({identityId: 别人})` —— 类型系统不拦，仓储不拦，审计不记（审计在用例里）。
2. 即使走 `recordTurn`，`scope` 的正确性依赖 `Authorizer`；而"这个 session 到底属于谁"
   这条校对没有落地。`HostAuthContext` 里有 `sessionId`（`authorizer.ts:28`），
   但没有 `ownerOf` 的消费者，所以 scope 与 session 是否一致**无人比对**。
3. 旧版对应问题更严重（`identityOf` 对未注册 session 回落 master），新版把"回落"改成了
   "拒绝"（`refusingAuthorizer`）——**这一步是对的**；但"拒绝"只覆盖到"拿不到 scope"，
   不覆盖"scope 拿错了"。

**建议你怎么验**：写一个 10 行的探针测试：`repository.appendTurn({identityId: BOB, …})`
不经过 `recordTurn`，看是否静默成功。若成功，说明"写永不越权"目前是**约定**而非**结构**。

---

## P0-3 向量通道的 `identityId` 与「通道不得自行决定权限」自相矛盾；命中项无身份标记

**证据**：

- `domain/access.ts:11-14` 的设计约束原文：通道"**不能**自己拿 identityId 去拼查询"。
- 但 `VectorIndex.search(identityId: IdentityId, …)` 的首参就是裸 `identityId`，
  注释还把它当成优点（`ports/vector-index.ts:8-14`）。
- `VectorHit` 只有 `{ref, score}`（`vector-index.ts:22-26`）—— **没有身份**。
  融合层拿到的候选无法自证"这条向量属于谁"，只能回 `LayerRef` 查表。

**影响**：结构上"跨身份检索不可表达"这半句成立（search 只接受一个身份），
但"这个身份来自可信 scope"这半句不成立——向量通道**必须**自己从 scope 里取
`identityId` 再传下去，这一取就回到了旧版 boundary 的形态。你点名要验的
"向量结果与原始记忆记录身份归属一致"，在当前契约里**没有任何字段可以验证**。

**建议你怎么验**：对比 `keyword-index.ts:31`（`search(scope, …)`）与
`vector-index.ts:34`（`search(identityId, …)`）两个签名——同一层、同一职责、
两种权限形态。要么统一成 scope，要么在 `VectorHit` 上加 `identityId` + 由实现断言，
二选一；保持现状等于把矛盾留给实现者自由裁量。

---

## P0-4 数据兼容只到"能读 v12"，其余全部未定义

**证据与实测**：见 `05_DATA_COMPAT.md`。要点：

- `knownSchemaVersions: [12]`（`composition/container.ts:66`）→ v11 及以下**直接拒绝**；
  旧版 `openDatabase` 是**自动迁移到 v12**（`engine/db.ts:582`）。同一个库文件，
  旧版能开、新版报错——这是替换时第一个会遇到的"打不开"。
- 写连接、v13、备份、日记镜像、导入导出：全无。
- 我只读实测：**干净关闭**的 WAL 库只读打开正常（`wal-readonly-probe.mjs`）；
  **崩溃残留 `-wal` 且 `-shm` 缺失**的场景我没构造出来，标为"未验证"，不当结论用。

**建议你怎么验**：拿一份真实旧库（或 `c1-clean-checkout` 里的样本），先 `PRAGMA user_version`
确认是 12 还是 11，再用 `next` 开一次。11 → 必失败；这就是 P0。

---

## P1-1 D3 主体归属在新 domain 里没有位置（你列的 P1 主题）

**证据**：

- 旧版有专门的工具与统计：`memory_attribution` → `store.attributionReport(actor.id)`，
  口径是"每条记忆的主体是**用户 / 助手 / 未确认**"，并统计"因主体未确认被拒绝的
  settle/resolve 次数"（`src/tools.ts:763-771`）。
- 旧版写入侧据此拒绝：`settle` / `resolve` 在主体未确认时不执行（T4/T5 的守卫）。
- 新版 `RawTurn` 只有 `role: "user" | "assistant" | "tool"`（`domain/memory.ts:14`）——
  role 是**这句话谁说的**，不是**这条记忆关于谁**。fact 层在 domain 里**连类型都没有**，
  自然没有 subject / attribution / confirmed-by 字段。

**影响**：D3（说话者归属、用户明确确认、历史未知来源如何保留）不定，`memory_write` 的契约
就没法写；强行写就会退化成"一律记成用户的"，也就是你之前 pendingL0 报告里的 H1
（他人原话写成己方事实）。**这是产品语义问题，不是实现细节。**

**建议你怎么验**：让实现者先给出 `Fact` 的字段草案（subject 来源、confidence、
confirmedAt、unknown 如何表示），**不写代码**；你只审字段能不能表达"三条来源"。

---

## P1-2 成本护栏消失：`usage_daily` / `dailyLlmCalls` 没有承接方

**证据**：旧版 `store.dailyCalls(identityId, day)` + `usage_daily(identity_id, day, calls, input_tokens, output_tokens)`
（`engine/store.ts:2647-2654`），配额来自 `consolidation.dailyLlmCalls`（`config.ts:185`），
超限即拒（`memory_import` 的别名重建会计入预算，`tools.ts:807`）。
新版 `LanguageModel.complete()` 只**回传** `usage`（`ports/language-model.ts:24`），
没有任何"预算/计数/超限拒绝"的位置。

**影响**：整合与别名重建是**按条调模型**的（`batchSize` / `aliasCount` / `retries`），
没有护栏时一次导入可能打满账单。旧版这条是硬约束，新版属于**静默丢失**。

**建议你怎么验**：在 `LoomServices` 里找"每日调用数"的读取点；找不到即成立。

---

## P1-3 队列不持久：`jobs` 表的重试/死信/去重全部丢失

**证据**：旧 `jobs` 表字段 `status(pending/running/done/dead)`、`attempts`、`last_error`、
`next_at`、`dedupe_key`（`engine/db.ts:421-429`），配套 `jobs_due` 索引与 `dailyCalls` 同层。
新版 `InMemoryTaskQueue`（149 行）只有内存态：`queued/running/completed/failed`；
`submit` 立即执行，无 `next_at` 调度、无重试、无死信、无去重。

**影响**：README 第 4 节写"队列 ✅"，实际是"**进程内并发控制** ✅，**任务持久化** ⛔"。
重启后未完成的整合/归档任务没有任何痕迹，旧版靠 `jobs` 表可以续跑。

**建议你怎么验**：读 `ports/task-queue.ts` 全文——`BackgroundTask` 只有 `name` + `run(signal)`，
没有 `retry` / `nextAt` / `dedupeKey`。签名即证据。

---

## P1-4 `tokenizerVersion` 只写在注释里，签名上无处携带

**证据**：`KeywordIndex` 注释要求"入库时随行记下…版本不一致时只能重建，不能混查"
（`ports/keyword-index.ts:9-14`），但：

- `indexTurn(turn: {identityId, sessionId, seq, text})` —— **没有 version 参数**；
- `KeywordHit` 只有 `{ref, score}` —— **没有 version**；
- `readonly tokenizerVersion: number` 是**单值**，只能表达"当前版本"，不能表达"这一行是哪个版本写的"。

**影响**：旧库 `facts.tokens` / `l0` 的 token 列是 `indexText()` 的产物（v7 迁移专门重算过，
`engine/db.ts` v7 段），FTS 一侧还有 `unicode61 remove_diacritics 2`。也就是说**分词器实际是两层**
（自建 token 列 + FTS tokenizer）。新契约只留一个数字，"旧行新查询混用"这件事在类型上不可检测——
这正是"分词器就是数据格式"那句话要防的事故。

**建议你怎么验**：问实现者一个问题即可："一行旧 token 由 v1 分词器写入，现在 `tokenizerVersion=2`，
`search` 怎么知道该跳过它？" 若答案只能是"整层重建"，那就把这句写进契约而不是注释。

---

## P2-1 README 的 port 计数与实际不符（10 vs 11）

`README.md:23` "`ports/` 10 个接口"、`README.md:62` 表格 10 行；`ls src/application/ports/*.ts` = **11**
（漏了 `logger.ts`）。`services.ts` 里也确实有 `logger`。纯文档问题，但这是你验收时会数的第一组数字。

## P2-2 `recallAvailable(): false` 是字面量类型

`use-cases/recall.ts:59-61` 返回类型写死 `false`。将来实现检索时**必须改签名**，
否则调用方永远走不到 true 分支。建议现在改成 `boolean`，或直接用 `services` 是否存在实现来判断。

## P2-3 审计从"落表"退化为"进程内环"，而导出/清除类操作要求"审计失败即业务失败"

旧版有 `audit` 表（持久）。新版 `InMemoryAudit` 容量 256 + 丢弃计数（`logging/in-memory-audit.ts`）。
`AuditSink` 注释要求"授权与导出类操作，审计失败即业务失败"，但环满时只**计数**不失败——
两条约束并存时，语义由实现者选。D7 未决，但这条会影响 `identity.erase` / `export` 的合规性。

## P2-4 只读打开的"崩溃残留 WAL"场景未验证（诚实标注）

我的探针只覆盖了"连接正常关闭"（SQLite 会 checkpoint 并删除 `-wal`，实测 `wal exists: false`）。
真实崩溃现场（`-wal` 有内容、`-shm` 缺失、只读介质）没有构造，**不下结论**。
如果旧库部署在只读盘或备份目录上，这条值得在 B2 前补一次实测。

---

## 附：不属于问题、但会影响下一批排期的两个事实

1. `next/` 的分支名是 `testmode-port-01`，而旧 `testmode.ts`（408 行）在新骨架里**整块无对应**
   （`03` 表 F4）。如果这个分支的目的就是把 testMode 移植过来，那目前只移植了"名字"。
2. `config.toolPrefix` 改名机制（`tools.ts:48-80`）会连带改写**描述文本里的工具名互相引用**。
   迁移工具层时若只搬 `name` 不搬 `renameToolNames`，模型侧的调用链会断——这类问题不会在编译期报。
