# P0 行为快照规格（金标准，2026-12-17）

> 状态：P0 规格 v1；对应总计划 `REFACTOR_MASTER_PLAN_2026-12-17.md` 的 `P0-1` / `P0-2`。
> 依据：`FULL_REWRITE_FEASIBILITY_AUDIT_2026-12-12.md` §15（P0 行）、§3.3（17 工具）、§3.4（5 提示块）、§10.4（无测试功能）、§11（兼容矩阵）；决策表 `DECISION_REGISTER_2026-12-17.md` 的 `G-03`、`G-01`、`G-02`、`S-04`、`S-09`。
> 本轮只写规格，不改代码。

---

## 1. 目的与定位

P0 把旧版（`dsh-memory-loom` 0.2.79，`lib/index.js` sha256 `8deddd2b…`）的**外部可观察行为**固化为可重复生成的金标准，作为 P1–P6 等价重写的唯一回归判据（审计 §15：「快照可重复生成；差异即回归」）。

它是**测试基准（oracle）**，不是实现冻结、不是 API 冻结、不是内部结构约束：

- 只记录「给定固定 v12 库、固定时钟/时区、固定输入，旧版返回什么文本、写入了什么状态」。
- 不记录类名、文件划分、SQL、私有字段、算法、日志行。
- 以后要改某条外部行为：走「决定 → 白名单 → 记录新期望」流程（见 §8），不靠手改金标准。

验收门禁（审计 §15 原文）：「在没有 P0 快照之前不要动存储层——否则『重写正确』没有判据。」因此 P0-2 冻结前不开 P1。

---

## 2. 快照对象与边界

### 2.1 必须采集（T1–T5）

| 层 | 对象 | 采集内容 | 最低条数 |
|---|---|---|---|
| **T1** | 17 个工具 | 每次调用的**逐字返回字符串**（含空格、换行、全角标点、编号 `E/F/P/L/A`）；异常单独记 `thrown` + 精确 `name`/`message` | **40 条固定输入**（分配见 §4.1，17 个工具全部覆盖） |
| **T2** | 记忆块渲染 | 固定场景下注给模型的记忆块**逐字文本**（八区、空区、预算截断/降级、`（已被更新）`/`时间待确认` 等措辞按实际输出） | ≥4 场景 |
| **T3** | `memory_search` 结果序列 | 有序结果序列（编号/类型/引用 ID 顺序，从返回文本抽取并同时保留原文）；含空结果、分页、`limit` 截断 | 由 T1 中 12 条搜索用例覆盖，另记录结构化序列 |
| **T4** | 写类副作用 | 所有发生写入的用例：执行后相对基线的**受影响表行 dump**（确定性排序）；读类用例记录 `mutated:false` | 覆盖所有写类用例 |
| **T5** | 提示词面 | 5 个提示词块逐字文本（`memory-loom:protocol`、`memory-loom:index-protocol`、`memory-loom:persona:<sid>`、`memory-loom:hooks:<sid>`、`memory-loom:memory:<sid>`）及其顺序键；`toolPrefix` 改写前后样例 ≥2 | 5 块 + ≥2 改写样例 |

### 2.2 明确不采集 / 不比较

- **内部结构**：源码文件、模块、类/方法/私有字段、SQL 文本、端口划分、算法实现。
- **日志行**、耗时、随机临时文件名、绝对路径（临时目录除外，见 §5.4 归一化规则）、内存占用。
- **无稳定的外部副作用**：网络调用（禁止联网；LLM 用固定桩，见 §3.3）、当前真实时间。
- **向量 / Embedding 相关输出**：`R-01` 暂缓，不设用例；`UnconfiguredEmbedding` 的失败语义由单元测试覆盖，不属旧版快照。
- **已知缺陷的「原样保留」**：缺陷输出仍被录制（金标准反映旧版真实行为），但将来新版按决定修复时通过白名单标为允许差异（§7），**不要求新版复现缺陷**。
- **审计 §10.4 的未覆盖功能**：见 §9，快照不替代它们的专项测试。

---

## 3. 固定环境与 fixture

### 3.1 基线库（fixture）

- 版本：v12，`PRAGMA user_version = 12`；只读来源保存为 `snapshot/fixture/base.db`，记录 sha256、文件大小、`user_version`。
- 来源二选一，必须在 `P0-1` 报告写明：
  1. 现有 v12 e2e 样本副本（如 `c1-clean-checkout/loom-e2e/tmp-work.db`，已确认 `user_version=12`）经脱敏/裁剪后冻结；
  2. 用旧版在临时目录生成确定性种子库后冻结（脚本与步骤一并入库，保证可复现）。
- 任何可能含真实用户数据的库**不得**进入 fixture 或仓库；脱敏由执行人负责并在报告签署。
- fixture 必须覆盖的形状（不足则补，不允许用「小库够用」省略）：

| 维度 | 最低要求 |
|---|---|
| 身份 | ≥2 个 identity（含 master 与非 master）；至少一条 `merged_into` 关系 |
| 会话 | ≥2 个 session；至少一个 session 含跨身份的 L0 行（用于暴露 L/E/T/F 的旧行为与安全差异） |
| 记忆 | facts（含 pinned/unpinned、tags/aliases、来源 `sourceIds`、未确认时间/已确认时间）；preferences；goals 或同类条目 |
| 事件/归档 | events（含 L/E 端点）；`arc_event`/`arc_ref`/`arc_tool` 行；可展开的 `A` 指针 |
| 人设 | persona 锁定区与普通区、overlay |
| 其他 | 到期/时间待确认条目、`loom_docs`/链接、会话 task/turn 信息（按旧 schema 实际存在的表） |

### 3.2 时间与区域

- 固定时钟：`t0 = 2026-01-15T04:00:00.000Z`（Asia/Shanghai 12:00）；用例可按需声明 `clockOffset`，但必须是固定偏移，不取系统时钟。
- 固定时区 `Asia/Shanghai`、固定 `locale`（与旧默认一致，写入 `cases.json` 与 `manifest.json`）。
- 若旧版存在不经过注入点的 `Date.now()`/时区读取：由确定性检查暴露；处理方式是记录为环境固定项（可 monkeypatch 时须在报告说明范围），不得改写用例输出来掩盖。

### 3.3 宿主与 LLM 桩

- 固定 fake `exec`/宿主上下文：固定 session、identity、agent/workspace 路径（路径本身用固定占位目录名），不在用例间变化。
- 需要模型调用的路径（如整理/`memory_pack`/导入辅助）：使用确定性 LLM 桩（按调用序返回固定文本，同时把每次请求的 system/prompt 完整记入该用例 `result.json` 的 `llmCalls`），禁止网络与真实模型。若某用例实际不触发 LLM，`llmCalls` 为空数组。

### 3.4 隔离

- 每个用例将 `base.db` **复制到独立临时目录**后运行（SQLite 打开可能建 journal/WAL，不得让旧版或新版直接打开 `base.db` 原件）。
- 用例结束删除临时目录；原始 fixture 与候选样本库只读使用（复制前可做哈希校验）。
- 录制器只从命令行接收旧版 `lib/index.js` 路径（只读 import），不写旧仓库任何文件。

---

## 4. 用例集（`snapshot/cases/cases.json`）

### 4.1 T1：17 工具 × 40 条固定输入

分配（每条用例固定 `id`、`tool`、`args`、`precondition`、`capture`）：

| 工具 | 条数 | 覆盖要点（示例，具体输入在 P0-1 固定） |
|---|---|---|
| `memory_search` | 12 | 中文/英文/数字查询、无命中、`limit` 截断、自身身份 vs master 的 `identity` 参数、事件块命中、`L/E/F/T` 四种引用、标签/别名、到期/未确认、归档/话题链、`eventQuote` 默认 0 |
| `memory_expand` | 5 | `L/E/F/T` 各一，`A`（ARC）指针与分页 `offset` 边界、缺失/越界引用、区间跨身份或缺口 |
| `memory_profile` | 2 | 完整画像（人设+自述+印象+计数）；空/新人设 |
| `memory_persona` | 2 | 读取；一次受控修改（锁定区/confirm 行为按旧版） |
| `memory_identity` | 3 | `show`、`list`、一个只读/查询或受控 `claim`/`approve` 路径（含未确认主体输出） |
| `memory_doctor` | 1 | 完整体检输出（计数、告警、降级状态） |
| `memory_attribution` | 1 | 主体归属统计 |
| `memory_handoff` | 1 | 交接卡 |
| `memory_episodes` | 2 | 有结果与无结果/窗口过滤 |
| `memory_write` | 2 | 普通写入；带 `kind`/`pinned`/`tags`/`aliases` |
| `memory_forget` | 2 | `fact` 用 `id` 软删；`preference`/ref 或 `permanent` 硬删路径 |
| `memory_settle` | 1 | `accept` 接受「时间待确认」 |
| `memory_resolve` | 1 | 计划 `done`/`missed` 之一（固定输入） |
| `memory_pack` | 1 | 叙事打包（LLM 桩固定返回） |
| `memory_index` | 2 | `view`、`search` 或 `rebuild`/`gc` 之一（按确定性优先选择，写明） |
| `memory_import` | 1 | 无 `confirm` 的拒绝/四段式首段（不引入外部文件系统依赖） |
| `memory_demo` | 1 | 演示在内存库上的固定输出 |
| **合计** | **40** | 17 个工具全覆盖 |

每条的字段：`id`（如 `T1-SRCH-01`）、`tool`、`args`、`precondition`、`expectMutating`、`notes`、`relatedDecisions`（若预期将受某项决定影响）。40 条是**下限**；可增加但不能减少或合并覆盖点。

### 4.2 T2：记忆块文本（≥4 场景）

- `T2-BLOCK-01`：普通 session 全量记忆块（八区齐全）；
- `T2-BLOCK-02`：新/空 session（空区省略或占位按旧版）；
- `T2-BLOCK-03`：收紧预算触发截断/降级；
- `T2-BLOCK-04`：含「已被更新」/「时间待确认」/锁定人设等措辞的混合场景。
每个场景记录完整注入文本（逐字节）与生成时传入的记忆状态。

### 4.3 T5：提示词面

- 5 个块各一条（固定 session 与全局）；
- `toolPrefix` 改写至少 2 条（默认前缀；自定义前缀，且覆盖改写后的工具名出现位置）。
记录块文本、类型（section/context）、`required`、顺序键值、最终拼接顺序。

---

## 5. 捕获格式与目录布局

### 5.1 目录（P0-1 在工作树根新增 `snapshot/`）

```
snapshot/
  README.md
  record.mjs                      # 录制入口
  verify.mjs                      # 回放/校验入口
  adapters/legacy.mjs             # 旧版调用适配（P0-1 必做）
  adapters/next.mjs               # 新版调用适配（后续批次；P0-1 可留空）
  lib/                            # 共用 harness（复制 fixture、执行、捕获、dump）
  cases/cases.json
  fixture/base.db                 # v12 冻结库
  fixture/README.md               # 来源、脱敏声明、sha256、user_version
  golden/                         # P0-2 冻结为 v1；P0-1 输出候选
    manifest.json
    cases/<caseId>/output.txt     # 逐字返回（原样 UTF-8 字节）
    cases/<caseId>/result.json    # 元数据（不含运行时间戳）
    cases/<caseId>/effects.json   # 仅变更有：受影响表行 dump；否则 {"mutated":false}
    cases/<caseId>/thrown.json    # 仅异常用例：{"name":"...","message":"..."}
  allowlist.json                  # §7；P0-2 经 G-03 签认
```

### 5.2 `output.txt` / `error`

- `output.txt` 写入返回值字符串的原始 UTF-8 字节（含返回文本内的 `\r`/`\n`/行尾空格，不做 trim）。读取比较用字节相等。
- 工具抛异常时：不写 `output.txt`，写 `thrown.json`（精确 `name`、`message`），`result.json.status = "thrown"`。
- 非字符串返回值（若旧工具不返回字符串，属接口异常）：按 `String(value)` 记录并在报告标注，不擅自格式化。

### 5.3 `result.json` 与 `effects.json`

- `result.json` 字段固定：`id`、`layer`、`tool`、`args`（规范化 JSON）、`fixtureSha256`、`clock`、`timezone`、`status`（`returned`/`thrown`）、`outputSha256`、`outputBytes`、`effectsSha256`（无则 `null`）、`llmCalls`（数组，无则 `[]`）。键按字母序，2 空格缩进，LF 行尾。
- `effects.json`：把「相对 fixture 逻辑状态发生变化」的表按表名排序，行按主键（或首个稳定列）排序，输出列名与值（类型保留：integer/real/text/null）。只采集产品数据表；审计表、临时/WAL 附属表不进该 dump（若需检查调用审计，另记 `auditRows` 字段并在用例声明）。
- 不写运行时间、主机名、完整临时路径、进程号等非确定字段。

### 5.4 `manifest.json`

- 字段：`schemaVersion: 1`、`goldenVersion`（P0-1 为 `candidate`，P0-2 为 `v1`）、`legacyLibSha256`、`fixtureSha256`、`fixtureUserVersion`、`clock`、`timezone`、`cases`（每项 `id`、`layer`、`status`、`outputSha256`、`resultSha256`、`effectsSha256`、`allowlistRef`）、`allowlistSha256`、`normalization`（允许的归一化规则列表）。
- 排序：用例按 `id` 升序；不写时间戳；两次录制必须字节相同（`manifest.json` 也是）。

### 5.5 归一化（只允许两类，写进 `manifest.json`）

1. 运行临时目录绝对路径 → `<TMPDIR>`（只替换本 runner 创建并交给旧版的临时路径；其他路径保留原文）。
2. 无。除临时路径外不做空白、标点、日期、换行、大小写、排序归一化。任何额外「美化」必须在白名单/决定中说明，否则视为篡改。

---

## 6. 运行方式与 P0 验收

### 6.1 命令

```bash
# 录制候选金标准（仅接收旧版 lib/index.js 路径；只读使用 fixture）
node snapshot/record.mjs --legacy <旧仓库>/lib/index.js --fixture snapshot/fixture/base.db --out snapshot/golden

# 确定性：连跑两次到临时目录并逐字节比较
node snapshot/record.mjs ... --out %TEMP%/snap-a && node snapshot/record.mjs ... --out %TEMP%/snap-b
# 比较两份目录（含 manifest 与所有用例文件）

# 验证：对旧版自身（必须 0 差异）；将来对 next 实现通过 adapter（API 不同）
node snapshot/verify.mjs --impl <旧仓库>/lib/index.js --golden snapshot/golden --allowlist snapshot/allowlist.json
node snapshot/verify.mjs --impl snapshot/adapters/next.mjs --golden snapshot/golden --only <批次覆盖的 caseId...>
```

- `verify.mjs` 退出码：0 = 全部匹配或在白名单内且符合 §7；1 = 有非白名单差异/缺失；2 = 环境错误。
- 分阶段验证：P1–P5 每批用 `--only` 指定本批已承诺覆盖的用例，报告逐条列出；**P6 退出与 P8 迁移后必须全量**（17 工具 T1 + T2 + T5 + T4）。未被覆盖用例显示 `pending`，不计为通过。

### 6.2 P0 阶段验收（`P0-2` 退出条件）

- [ ] `snapshot/cases/cases.json` 冻结：T1 ≥40 条且 17 工具全覆盖；T2 ≥4 场景；T5 5 块 + ≥2 改写样例。
- [ ] fixture 冻结：`user_version=12`、sha256 记录、来源与脱敏声明完成；覆盖 §3.1 形状或书面说明缺口。
- [ ] 连跑两次录制，所有用例文件与 `manifest.json` 逐字节相同（在 Node 22.23.4 下）。
- [ ] 旧版自身 `verify` 0 差异；Node 24.22.1 录制/验证与 Node 22 一致（若有个别 runtime-sensitive 差异，逐条列明原因并经负责人接受，不得静默忽略）。
- [ ] 白名单草稿逐条有决定编号/待签标记，`G-03` 签认完成；未签项在 `verify` 中不得放行。
- [ ] `snapshot/README.md` 写清用法、目录、归一化与更新流程。
- [ ] `P0_S1_..._REPORT` 与 `P0_S2_..._REPORT`（若分两次交付）记录：用例覆盖表、命令输出、sha256 清单、未覆盖/不稳定项、风险；按指示归档证据到 `my-misc-reloom`（不推源码）。

### 6.3 不稳定的处理

无法稳定复现的输出（依赖随机/当前时间/文件系统顺序等）不得删用例或手改金标准：记入报告的 `unstable` 表（caseId、原因、是否修 fixture/固定环境、若删减需负责人签字）。P0-2 冻结前 `unstable` 必须清空或被签字接受为范围外。

---

## 7. 有意差异白名单（`allowlist.json`）

### 7.1 结构

```json
{
  "version": 1,
  "entries": [
    {
      "caseId": "T1-SRCH-04",
      "decisionRef": "A-01",
      "oldSha256": "<旧版输出哈希>",
      "newExpectedSha256": "<签认后的新版期望输出哈希；签认前可省略>",
      "reason": "同一 session 换绑：旧版允许，新版按 A-01 拒绝",
      "approvedBy": "负责人",
      "approvedOn": "2026-12-xx"
    }
  ]
}
```

规则：

- 每条必须有 `decisionRef`（指向决策表编号）与签认人/日期；依据不在决策表的，先登记新决策再入白名单。
- `verify` 对任一差异：不在白名单 → 失败；在白名单但 `newExpectedSha256` 未填 → 报 `allowed-pending`（只允许中间批次，P6 全量前必须补齐）；填了且匹配 → 通过；填了但不匹配 → 失败（说明新版输出漂移）。
- 不允许用宽泛通配（如整类工具默认放过、忽略空白）；条目以 caseId 为单位，同一 case 只能有一条有效记录。
- 白名单不能自动生成或自动更新；每次变更对应一次决定/签认，写进批次报告。

### 7.2 初稿：已知缺陷候选（**均待 `G-03` 签认，当前均未生效**）

| 候选 case 类别 | 旧版行为（将被录制） | 建议新版期望 | 依据 / 状态 |
|---|---|---|---|
| 跨身份 L0 区间展开/读取（`T1-EXP/A`、`T1-SRCH` 命中他人行） | 可能拼出或返回他人原文 | 拒绝/空结果/缺口提示，不返回他人行 | L0 安全设计 REV2.2 + P0-A1；**需要新增决定编号或引用 `A-02` 的授权范围**，`G-03` 逐条签 |
| 同一 session 换绑 identity | 旧版允许（`A-01` 已裁定新版不允许） | 拒绝并审计 | `A-01`；待签（条目随对应 case 生成） |
| 未认领/空主体回落 master | 旧 `identityOf` 回落 master | 默认拒绝 `Unauthorized` | `A-02`（新骨架已实现部分）；待签 |
| 混合 session 整合（跳过他人行 vs 拒绝整次） | 旧行为待录制 | 依 `S-09` 结论；未签前不写死 | `S-09` 待定；**阻塞** |
| F 引用只返事实文本、E 完整性拒绝、T 多 session 分隔等行为收缩 | 旧行为 | 按 `S-07` 签认结果 | `S-07` 待定（旧版工作流）；**阻塞** |
| `eventQuote` 不再追加原话 | 旧行为（默认 `eventQuote=0` 本就不可达） | 依 `S-07` | `S-07` 待定 |
| 工具描述/文案修正（如 F 的描述） | 旧文案 | 文案更新，输出文本变化须单列条目 | 与 `S-07` 一并签 |

未列入上表的差异不得预设为「安全修复自动允许」；每条都要显式签认。

---

## 8. 可修改性与更新协议（回答「以后会不会难改」）

**不会锁死实现，也不会让正常演进变难。** 快照固定的是旧版的外部输出文本，这是产品兼容面（模型依赖这些措辞）；内部结构与后续有意变化都有明确出口：

1. **内部结构自由**：文件、类、端口、SQL、索引布局、算法可任意替换，只要快照用例的输出一致；这正是 P1–P6 要做的。
2. **有意变化（修漏洞/改产品/改文案）走出口**：先在决策表登记/引用决定 → 加白名单条目并写明理由 → 新版实现产出后签认 `newExpectedSha256` → 之后 `verify` 把新输出当作期望。旧输出仍留档可查，不是「改了就丢」。
3. **不值得保留的旧行为**：同样通过决定「退役/改期望」，把该 case 标 `changed` 或 `retired`，记录历史；不会出现「为了过旧快照被迫复刻缺陷」。
4. **版本化**：`golden/v1` 冻结后不原地修改；更新走 `record`/`promote` 生成新版本并出差异报告。P8 迁移后另建迁移后快照（同一用例集在新库上跑），旧 v12 快照保留用于升级对照。
5. **成本可控**：维护量集中在 fixture 与 40+ 条用例；schema 到 v13 时只换 fixture/重录，不改 harness；P6 后旧快照可瘦身为常规回归集（按决定裁剪）。
6. **真正的约束**：不能在不说明理由的情况下悄悄改变工具/提示词输出——这本来就是兼容要求，不是快照额外强加的；若觉得某条太紧，改对应决定与白名单即可，不需要重写工具。

---

## 9. 覆盖缺口（不在快照内，必须另测）

来源：审计 §10.4、§11；快照以工具/提示块/记忆块为主，不能替代以下专项测试：

1. 农历/节气/节日日期解析（`render.ts` 约 640 行，`latestDue` 窗口）；
2. 钟点规矩（`clockNoteOf` 三种形状）；
3. 日记镜像（文件写入/重写最近 N 天）；
4. 快照备份（`pruneSnapshots` / `snapshotStore`）；
5. `memory_pack` 与 `loom_links` 孤儿 gc（`refAlive`/`orphanDocs`/`gc` 端到端）；
6. 人设分区与锁定（含 `E-10` overlay 静默丢失）；
7. 混合身份整合全链路（`pendingL0 → toTurnUnits → consolidateSession`）；
8. `memory_forget` 软删→恢复→硬删全生命周期；
9. 导入（`intake.ts` 约 1,120 行）多分支；
10. Windows 专属行为（`node:sqlite`、WAL 回退、临时文件删除顺序）；
11. 100+ 配置键逐项语义（尤其 42 个 `retrieval.*`，见 `S-05`）、钩子触发时机、`toolPrefix` 在全部出口的改写；
12. 归档 ARC 内部不变量与非工具可达路径（`A-01` 合并改属、`B0a` 指针等，另有旧版安全设计工作流）。

归属：1–4 与 11 在 P4/P6 补；5–8 在 P5 补；9 在 P5/P6 补；10 由 `E-06`（Windows CI）与 P1 起的双平台执行覆盖；12 在 P5/P8 与旧版工作流各自验收。报告不得以「快照全绿」宣称上述已覆盖。

---

## 10. 风险与报告要求

- **fixture 过小造成假等价**：必须按 §3.1 形状审阅 fixture；报告贴覆盖矩阵（形状 × 是否具备 × 对应 case）。
- **旧库被写**：runner 永不把 `base.db` 原件交给旧版；只传递复制后的临时路径；报告记录原始 fixture 哈希前后一致。
- **时间敏感**：固定时钟只覆盖选定的日期，跨月/跨年/闰年/农历边界需额外单测（§9 第 1 项）；不得把「固定时钟下通过」说成时间逻辑等价。
- **运行时差异**：Node 22/24 或 Windows 上若个别输出不同，列 `runtime-sensitive` 并签认，不归一化；双 Node 命令结果都写进报告。
- **白名单膨胀**：每条必须对应决定；P0-2 / P6 报告统计条目数并逐条复核，防止「全加白名单就过」。
- **P0-1 报告必填**：fixture 来源与脱敏声明、40 条用例清单与覆盖矩阵、两次录制哈希、Node 22/24 结果、旧版自验结果、白名单草稿与待签项、未覆盖项（§9）、风险。
- **P0-2 报告必填**：冻结的 `manifest.json` 摘要（用例数、哈希列表）、`G-03` 签认结果、确定性与双 Node 证据、回归入口用法、对 P1 的入口条件对照表。
