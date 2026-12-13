# 03 迁移去向表（35 个子面 → 新模块 → 状态）

状态口径（**只有三个**，不要用"大概可以"）：

- ✅ **落点存在且契约足够**：承接方已定义，签名能表达旧行为的全部约束。
- ⚠️ **落点存在但有留白**：承接方已定义，但至少一条旧约束无处表达（写清是哪条）。
- ⛔ **无落点**：新骨架里没有任何模块/端口对应它，也没有声明"这块不做"。

> 判定依据只看 `next/src` 里的实际签名，不看 README 的映射表——README 第 4 节只有 13 行，
> 且把 `engine/store.ts` 整块当成"仓储"一行带过，粒度不足以验收。

---

## 1. 工具面（17）

| # | 旧工具 | 新落点 | 状态 | 留白 / 缺什么（证据） |
|---|---|---|---|---|
| T1 | `memory_search` | `use-cases/recall.ts` + `ports/{keyword,vector,ranker}` | ⚠️ | 7 步 TODO 里第 3 步"结构化层（fact/event/plan/due 谓词召回）"**没有端口**；第 5 步"预算装配"也没有端口（`domain/memory.ts#Budget` 只是类型）。`recallAvailable()` 硬返回 `false`。 |
| T2 | `memory_write` | `recordTurn` | ⛔ | `recordTurn` 只追加 **L0 原话**（`RawTurn`）。`writeFact(text,kind,pinned,tags,aliases)` 这个用例不存在；`domain/memory.ts` 里连 Fact 类型都没有。 |
| T3 | `memory_forget` | — | ⛔ | 无删除/墓碑端口。`MemoryRepository` 只有 `appendTurn/recentTurns/turnsBetween/countTurns/countLayer/health`。 |
| T4 | `memory_settle` | — | ⛔ | 无端口；且"主体未确认不得 settle"这条旧规则在新 domain 里**没有字段可判**（见 P1-1）。 |
| T5 | `memory_resolve` | — | ⛔ | 同上。 |
| T6 | `memory_profile` | — | ⛔ | `profile` / `diaryMirror` 无对应；日记镜像是库外文件（`engine/diary-mirror.ts`），新骨架无文件适配器。 |
| T7 | `memory_persona` | — | ⛔ | 人设三区（`persona_zones/overlays/history`）+ 锁定语义无端口。 |
| T8 | `memory_identity` | `domain/access.ts` + `ports/authorizer.ts` | ⚠️ | 只有"谁能读/写"这层。`show / list / claim / approve / reject / erase / export` 七个动作全无用例；`identity_claims` 表无对应。 |
| T9 | `memory_expand` | `ports/keyword-index.ts` | ⛔ | `Expand` 依赖 `index.body(ref)`（E/F/P/D/L/A/T 七种前缀）+ `arc02Body`。`KeywordIndex` 只有 `search` 返回 `LayerRef`，**没有取正文的方法**；A 前缀依赖 archive 层。 |
| T10 | `memory_pack` | `ports/keyword-index.ts` | ⛔ | `indexTurn` 只索引原话；叙事包落在 `loom_docs` + `loom_hooks`/`loom_links`，无端口。 |
| T11 | `memory_index` | `ports/keyword-index.ts` | ⚠️ | `search/drop/indexTurn` 有；`resident` 驻留、`promote` 提权、`gc` 孤儿、`rebuild`+`render` 无。旧版这块是 `index-layer.ts` 的 30 条裸 SQL，尚未拆。 |
| T12 | `memory_doctor` | `ports/memory-repository.ts#RepositoryHealth` | ⚠️ | `health()` 只回 `{ok, detail}`。旧 doctor 还查 WAL/`journal_mode`/`integrity_check`/各表计数/最近召回/**三块提示的连续失败计数**——最后一项在新版是**结构性缺失**（新版不注册提示块，自然没有失败计数）。 |
| T13 | `memory_attribution` | — | ⛔ | `attributionReport`（用户/助手/未确认 三类主体 + 被拒次数）无端口，domain 里也没有 subject 字段。 |
| T14 | `memory_demo` | — | ⛔ | `runDemo` 需要一个"一次性内存库"装配；`container.ts` 的 `storage.mode` 只有 `none` / `sqlite-readonly`，无内存库模式。 |
| T15 | `memory_import` | — | ⛔ | 无"外部格式适配器"概念（旧版 `refreshIntake` 扫第三方记忆文件）；`rebuildAliases` 要调 LLM，`LanguageModel` 有契约但无"每日调用预算"执行点（见 P1-2）。 |
| T16 | `memory_handoff` | — | ⛔ | `composeHandoff` 是渲染 + 预算装配，两者都无端口。 |
| T17 | `memory_episodes` | — | ⛔ | 871 行的块：事件分块、ARC 归档、`archiveVerify`。`MemoryLayer` 里有 `"event"` / `"archive"` 两个字面量，**仅此而已**。 |

## 2. 提示与上下文面（5）

| # | 旧块 | 新落点 | 状态 | 说明 |
|---|---|---|---|---|
| P1 | `memory-loom:protocol` | 无 | ⛔ | `host/dsh/plugin.ts` 刻意不注册 section（文件头 8-20 行说明），实测 `grep "systemPrompt\."` = 0 行。 |
| P2 | `memory-loom:index-protocol` | 无 | ⛔ | 同上。 |
| P3 | `memory-loom:persona:*` | 无 | ⛔ | 同上。 |
| P4 | `memory-loom:hooks:*`（context） | 无 | ⛔ | 同上；含"空块会被宿主过滤，必须补 degradeNotice"这条旧契约，新版未承接。 |
| P5 | `memory-loom:memory:*`（context） | 无 | ⛔ | 同上。 |

## 3. 宿主事件（4）

| # | 旧订阅 | 新落点 | 状态 | 说明 |
|---|---|---|---|---|
| E1 | `agent/created` | 无 | ⛔ | 实测 `grep "ctx\.on"` = 0 行。 |
| E2 | `agent/disposed` | 无 | ⛔ | 同上；新版只用 `ctx.effect` 管进程级资源。 |
| E3 | `session/event` | 无 | ⛔ | **这是最要紧的一条**：旧版对话捕获（L0 写入）完全挂在这里。新版 `recordTurn` 写好了，但**没有任何事件源调用它**（生产调用方 0，见 `01_BASELINE.md` §4）。 |
| E4 | `agent/turn-stopping` | `ports/task-queue.ts` | ⚠️ | 队列有 `start/submit/drain/close`，但"在哪个 turn 时点 submit 哪些任务"这层编排没有。 |

## 4. 配置 / 数据 / 注入 / 文件

| # | 旧面 | 新落点 | 状态 | 说明 |
|---|---|---|---|---|
| C1 | `config.ts` 132 叶 | `composition/config.ts` 7 叶 | ⚠️ | 两个独立 schema，**没有键映射表**。旧键在迁移期被丢弃时不会报错——`z.object` 默认丢弃未知键。D2 未决。 |
| S1 | `inject: ["tools","systemPrompt"]` | `inject: []` | ⛔ | 刻意；但意味着新版在宿主里"存在但不参与"。 |
| S2 | `ctx.get("agents", false)` 软依赖 | 无 | ⛔ | 旧版靠它拿 session→identity 映射。新版用 `SessionOwnership` 接口替代，**但该接口零引用**（见 P0-2）。 |
| D1 | schema v12 / 33 对象 | `infrastructure/sqlite/connection.ts` 只读 | ⚠️ | `knownSchemaVersions: [12]`；建库/迁移/写连接全无。v13 未设计。详见 `05_DATA_COMPAT.md`。 |
| F1 | `.db` + `-wal` + `-shm` | `openExistingDatabase(readOnly)` | ⚠️ | 只读能读；写路径不存在。 |
| F2 | `backup.ts` | 无 | ⛔ | — |
| F3 | 日记镜像 | 无 | ⛔ | — |
| F4 | `testMode` 工作区 | 无 | ⛔ | 旧 `testmode.ts` 408 行整块无对应（注意：分支名就是 `testmode-port-01`，**这块是当前分支的主题，却被新骨架整体跳过**）。 |
| F5 | 导入源 / 导出 JSON | 无 | ⛔ | 同 T15。 |

---

## 5. 结论（三行）

1. **35 个子面：0 个 ✅、8 个 ⚠️、27 个 ⛔。**
   17 个工具里 0 ✅ / 4 ⚠️（search、identity、index、doctor）/ 13 ⛔；
   非工具面 18 项里 4 ⚠️（E4 队列、C1 配置、D1 数据、F1 库文件）、14 ⛔。
2. **5 个提示块 + 4 个宿主事件里 3 个 ⛔**，
   其中 `session/event` 缺失意味着"能写但没人调"，与旧版 `ensureSession` 零调用者同构。
3. 能承接的 8 个 ⚠️ **全部在读侧或装配侧**（检索契约、索引契约、健康、访问判据、队列、配置、库文件）；
   **写侧（fact / persona / import / identity 动作）一条都没接**——这是下一批必须先补的，
   不是检索算法。
