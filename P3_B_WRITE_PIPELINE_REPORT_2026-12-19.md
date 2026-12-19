# P3-B 写入链路重写（v13 新写 schema / 规则抽取 / 到期窗口 / `duePrecision` 同写同更新）· 2026-12-19

> 批次：`P3-B`（P3 的写侧：写入/抽取/整理重写 + `duePrecision` 写侧回填；读侧已在 P3-A 完成）
> 依据：负责人 2026-12-19 指令「好，继续下一步」（承接 P3-A 报告 §4「P3-B（下一批）新写入/整理重写」的建议）；`REFACTOR_MASTER_PLAN_2026-12-17.md` P3；`VALVE_DESIGN_2026-12-18.md` §7（阶段 B）；`P3_A_DUE_CHANNEL_REPORT_2026-12-19.md`
> 状态：**写入链路在新源码工作树完成并验证**（`_pkg-build/p0a1/next-src-6d11c44`，未 commit/push 源码工作树）；旧仓库、`snapshot/**`、`golden/**` 未改（`golden/` 仍 `candidate`）。官方 A/S 仍被缺 `BENCH22_DEEPSEEK_KEY_FILE` 阻塞。

---

## 0. 结论

1. **P3-B 把写入/抽取/到期整理从旧引擎移植到新分层，并建立 v13 新写 schema**：
   - 新写库只认 **v13**：`write-schema.ts` 只创建新库或打开已是 v13 的库，**v1–v12 旧库一律抛 `DataCorruption` 且不改盘**（迁移切换属 P8）。
   - v13 相对 v12 只加 4 处：`facts.due_precision` 独立列（CHECK 六值 `day|week|month|year|fuzzy|window`）、`l0.dedupe_key TEXT UNIQUE`、`l0.role` CHECK 含 `tool`、`facts.ttl` CHECK 含 `festival`；其余表/列/FTS 触发器与 v12 同名同列。
   - `domain/temporal.ts`（1276 行）原样移植相对/绝对/周月/节日农历与到期窗口规则（`latestDueWindow`/`parseDueWindow`/`dueWindowsOf`）；`domain/extraction.ts`（868 行）原样移植无模型规则抽取（`extractTurnRules`/`tokensOf`/`indexText`）；二者均为纯函数、零 import，与旧实现对拍（见 §1.1）。
   - `application/use-cases/ingest-turn.ts`（98 行）+ `MemoryWriter` 端口；`SqliteMemoryWriter`（679 行）在**单事务**内完成：会话归属校验/首建（A-01 不换绑）→ 两条 L0 冪等写入（`dedupe_key = turn:<sid>:<turn>:user|assistant`，PR-04）→ user 行 `l0_due`（普通 + 节日双窗口）→ 每轮一条 `events` → 候选事实（`instruction` 进 `preferences`，其余按 kind + 文本相等或 `tokenJaccard ≥ 0.85` 合并或新增）→ 会话计数更新。
   - **`duePrecision` 同写同更新**：新增/合并/刷新到期时，`facts.due_precision` 列与 `evidence.duePrecision` 同时写/同时刷新；读侧 `EvidenceReader` 优先取列、再取 evidence、再按窗口宽度兜底（P3-A 的兜底保留）。
   - `storage.mode` 新增 `"sqlite-rw"`：同一 v13 库开只读 `connection` + 可写 `writeConnection`，写走 writer、读走只读仓储；`appendTurn` 接可写连接（会话归属事务内条件校验 + 主键 `(sessionId, seq)` 幂等，PR-03/PR-04 在新写路径落点）。
2. **验证全绿**：`tools/build.mjs` 构建 120 文件；`tools/test.mjs` **149/149**（13 个测试文件；新增 `write` 7、`temporal` 10、`extraction` 19）；`tools/architecture.mjs` **60 文件 / 258 边 / 0 违规**（R1–R8）；`snapshot/verify.mjs --impl <旧仓库>/lib/index.js` **56/56**（0 allowed）；旧仓库工作树干净；阶段 B 适配器自检 **12/12**；官方泄漏哨兵（阶段 B 桥）**0/24**（24 个 M01/M02 考点均 clean）。
3. **基准复跑（阶段 B 桥：新写入 `ingestTurn` 建 v13 库 + 新阀门只读编译；同一 dev 集、无答题/判分模型，不是官方 A/S）**：
   - 主榜 dev 797 题：整体 `evidence_hit_any` **50.2% → 51.9%**（315 → 326/628）、`evidence_hit_all` **23.1% → 25.3%**（145 → 159/628）；`implicit` any 40.0% → 43.1%、all 13.9% → 18.0%；`premise_twin` any +1 题；`regular` all +1 题；`time_twin` any 42.9% → 50.0%、all 35.7% → 42.9%；`due_day` 持平（P3-A 已覆盖）；增长 15 题 / 丢失 4 题。
   - 自然榜 dev tier A 76 题：X reached **50.0% 持平**（15/30）、X4 **76.9% 持平**（10/13）、Z 7.1% → **14.3%**（+1 题）、H/Y 持平（Y 失 1 得 1）、N0 0%；`terms_absent` 原始子串诊断 40 → 41 题（**非判分**）；`leak=0`、`degraded=0`。
   - token（硬顶 2100、默认 2000 不变）：主榜中位 **1932 → 1967**、P95 1998 → 1999、最大 **2000**、`>2100` **0**；≥1950 383 → 435 题（按负责人 2026-12-18 澄清「≤2150 不管」不压缩）；自然 tier A 中位 1851 → 1969、P95 1995 → 1997、最大 1999。
4. **`R-08` 维持「有条件重开」**：离线 dev 读数继续改善但自然 tier A 到达率持平（X 50.0%）、官方 A/S 仍被密钥阻塞，不据此启用语义通道。**基本功能重构仍未完成**：写入/抽取/整理的新实现已在新源码与基准桥上跑通，但产品面尚未接入——P4（宿主提示块/工具文本渲染与预算接线）、P5（ARC/人设/身份合并）、P6（17 工具/提示块/宿主认证）、P8（v1–v12 → v13 迁移切换与默认启用）未做。

---

## 1. 实现改动（新源码工作树 `_pkg-build/p0a1/next-src-6d11c44`）

### 1.1 新增模块

| 文件 | 行数 | 内容 |
|---|---:|---|
| `src/infrastructure/storage/write-schema.ts` | 331 | `WRITE_SCHEMA_VERSION=13`、`openOrCreateWriteDatabase(path)`。接受不存在的路径（创建并写 `user_version=13`）或已是 v13 的库；**v1–v12 及其他版本一律抛 `DataCorruption`（`schemaVersion`），不执行任何 DDL 写**。WAL / `synchronous=NORMAL` / `foreign_keys=ON`；建表在一个 `BEGIN IMMEDIATE` 事务内。v13 与 v12 差异：`facts.due_precision TEXT CHECK (… 'day','week','month','year','fuzzy','window')`、`l0.dedupe_key TEXT UNIQUE`、`l0.role` CHECK 含 `tool`、`facts.ttl` CHECK 含 `festival`。 |
| `src/domain/temporal.ts` | 1276 | 纯函数（零 import，仅 `Intl`/`Date`/`Math`/`RegExp`）。类型 `DueKind="absolute"|"relative"|"festival"`、`DuePrecision="day"|"week"|"month"|"fuzzy"|"window"`、`DueWindow{kind,from,to,precision,phrase}`；`latestDueWindow`、`parseDueWindow`、`dueWindowsOf(text, said, timeZone)`（宽 > 86400s 且非 festival 丢弃；`from - startOfLocalDay(said) < 2d` 丢弃，与旧 `store.ts#dueWindowsOf` 同规则）；含农历/节气/春节表。**与旧实现对拍**：18,886 组基准日 × 时区（Asia/Shanghai、UTC、New_York、伦敦、null/undefined）三种函数二选项零差异；唯一已知差异：非法时区 + 节日表外年份时旧实现抛 `RangeError`，新实现统一回落 UTC。 |
| `src/domain/extraction.ts` | 868 | 无模型规则抽取：`extractTurnRules(userText, at, timeZone, priorAnchor?)`、`tokensOf`、`indexText`；类型 `ExtractedFact`、`TurnExtraction`、`ExtractedFactKind`。词表/正则与旧 `extractWithRules` 一致；去掉未用参数、`emotion.cues`、`impression`、`diary`；槽位展开；`due` 不在抽取时解析（`ingestTurn` 时按 `parseDueWindow(duePhrase, at, timeZone)` 补）；每轮最多 10 条候选；`title ≤ 32`、`summary ≤ 200`；凭据类跳过。 |
| `src/application/ports/memory-writer.ts` | 59 | `MemoryWriter` 端口：`TurnExchange{turn≥1, at, user, assistant, timeZone}`、`DueQuoteWindows{plain, festive}`、`TurnWritePlan{exchange, extraction, due}`、`TurnWriteReport{duplicate, userL0Id, assistantL0Id, eventId, factsCreated, factsMerged, preferencesWritten, dueQuotesWritten}`、`ingestTurn(scope, plan)`。 |
| `src/application/use-cases/ingest-turn.ts` | 98 | 用例：校验可信 scope、`scope.sessionId === sessionId` 与请求/抽取形状；`extractTurnRules` + `dueWindowsOf` 生成 plan；`writer.ingestTurn`；成功后写审计 `action:"turn.ingest"`；审计失败抛 `Unavailable`（带 `written:true`、`eventId`，`cause` 为非枚举属性，明确“写入已提交”）。 |
| `src/infrastructure/storage/sqlite-memory-writer.ts` | 679 | `SqliteMemoryWriter(db)` 只接受可写 v13 连接（只读/非 v13 抛 `DataCorruption`）。`ingestTurn` 单事务：①会话归属校验/首建（已存在且属他人 → `Unauthorized`，不换绑；不存在则按需插 `identities`/`sessions`）；②`dedupe_key = turn:<sid>:<turn>:user|assistant`：两条都在且内容相同 → `{duplicate:true}`，任一存在内容不同 → `Conflict`；③插两条 L0（user `at`、assistant `at+1000`、`consolidated=1`、`tokens=indexText`）；④user 行写 `l0_due`（`plain`/`festive` 两窗口，`tz = timeZone ?? 'UTC'`，`ON CONFLICT(l0_id) DO UPDATE`）；⑤插一条 `events`（title/summary 取自抽取、空则回落原话；`l0_from/l0_to`、`turn_from=to=turn`、`started_at=at`、`ended_at=at+1000`、`domain='other'`、`body=''`）；⑥候选事实：`kind === "instruction"` → `preferences`（同文本 active 已存在则跳过）；其余 `facts`：同 kind 且（文本相等或 `tokenJaccard ≥ 0.85`）合并（`source_ids` 并集、`aliases` 并集、`evidence.lastSeen/sources` 更新；新候选带 due 时重写 `due_from/expires_at/due_precision/ttl` 并清 `resolved_at/expired_at`），否则 INSERT（`source='dialogue'`、`domain='other'`、`salience/base` 取轮分、`stability=1/max=4`、`confidence`、`ttl=due?kind:'none'`、`expires_at=due.to`、`due_from=due.from`、`due_precision`、`source_ids=[userL0Id, assistantL0Id]`、`evidence{ttlPhrase,duePrecision,quote(≤60),quoteVerified,promisor:"user",promisorBasis:"user",promisorRows:[userL0Id],lastSeen,sources}`、`subject/attr/value/alias_tokens`）；⑦更新 `sessions.last_active_at/turn_count/token_count/timezone`。`precisionColumn` 仅允许六值否则 `NULL`；`ttlColumn` 无 due 时 `"none"`（合并且无新 due 时保持原 `target.ttl`）。`appendTurn(turn)`：单事务按 `l0.id` 幂等（同内容返回原 `storedAt`，不同内容 `Conflict`）；新增时同事务复核 `sessions.identity_id === turn.identityId`，否则 `Unauthorized`；`l0.tokens = indexText(text)`；user 行写 `l0_due`；更新会话计数。 |
| `src/infrastructure/storage/sqlite-writable-repository.ts` | 51 | `WritableMemoryRepository`：`appendTurn` 走 writer，其余读方法委托只读 `SqliteMemoryRepository`。 |
| `test/write.test.mjs` | 365 | 7 用例：v13 新建/表列就绪/拒绝 v12 且旧文件 sha256 不变；writer 拒绝只读连接；`ingestTurn` 端到端（L0/event/l0_due/facts 落库并可被新编译器召回；下周三 → `due_from/to`、`due_precision='day'`、evidence `duePrecision='day'`、`promisor='user'`）；幂等与冲突；会话归属他人拒绝且回滚（A-01）；`duePrecision` 同写同更新（合并改期限刷新列与 evidence；删掉 evidence JSON 后读侧仍取列 `'day'`）；`appendTurn` 主键幂等 + 条件归属。 |
| `test/extraction.test.mjs` | 204 | 19 用例：指令/偏好、下周三、第三方画像与别名、亲戚槽、条件规矩别名、carried、title/summary 截断、Jaccard 去重、凭据跳过、10 条上限、用户槽、情绪区间。 |
| `test/temporal.test.mjs` | 182 | 10 用例：相对日、周、月与模糊、绝对日期、节日与农历、`latestDueWindow` 过期容忍、非法时区回落、`dueWindowsOf` 双窗口与宽窗/过期丢弃等。 |

### 1.2 修改模块

| 文件 | 改动 |
|---|---|
| `src/application/ports/audit.ts` | `AuditAction` 新增 `"turn.ingest"`。 |
| `src/application/services.ts` | `LoomServices` 新增 `readonly memoryWriter: MemoryWriter`。 |
| `src/infrastructure/placeholder/unimplemented.ts` | 新增 `UnavailableMemoryWriter implements MemoryWriter`（抛 `Unavailable`）。 |
| `src/composition/config.ts` | `storage.mode` 联合新增 `"sqlite-rw"`（只打开/新建 v13 库；v1–v12 旧库拒绝）。 |
| `src/composition/container.ts` | `sqlite-rw`：`openOrCreateWriteDatabase(path)` 得 `writeConnection`，`openExistingDatabase(readOnly, knownSchemaVersions: READABLE_SCHEMA_VERSIONS)` 得 `connection`（只读，含 13）；构造 `SqliteMemoryWriter` 与 `WritableMemoryRepository`；`services.repository` 优先 writable、`services.memoryWriter` 取 writer；装配异常时关闭两个连接；`dispose` 在 `report.settled` 后关闭两个连接（失败日志 `runtime.dispose.incomplete` 含 `writeConnectionClosed`）；`LoomNext` 暴露 `writeConnection: SqliteConnection | null`。 |
| `src/infrastructure/storage/schema.ts` | `SCHEMA_VERSION=13`；`READABLE_SCHEMA_VERSIONS` 为 1..13（只读兼容层）；注释补 v13。 |
| `src/domain/evidence.ts` | `EvidenceTime.duePrecision` 联合扩展为 `day|week|month|year|fuzzy|window|none`。 |
| `src/infrastructure/storage/evidence-reader.ts` | `parseDuePrecision` 接受 6 种值 + `none`；`#factCard` 精度取 `parseDuePrecision(row["due_precision"]) ?? parseDuePrecision(evidence?.["duePrecision"]) ?? deriveDuePrecision(dueFrom, expires)`（新列优先）。 |
| `src/index.ts` | 导出 `ingestTurn`、`IngestTurnDeps`/`IngestTurnRequest`/`DueQuoteWindows`/`MemoryWriter`/`TurnExchange`/`TurnWritePlan`/`TurnWriteReport`（不导出 `SqliteMemoryWriter`/`openOrCreateWriteDatabase`/抽取与时间函数，保持边界）。 |
| `test/storage.test.mjs` | 只读兼容层期望改为 v1–v13；拒绝 v0/v14；未来库测试由 v13 改为 v14。 |
| `ARCHITECTURE.md` | 标题/目录/§4 能力状态更新为 P3-B 后；补 6 个新模块说明；未拆目录表 `infrastructure/time` 标注已先落 `domain/temporal.ts`；新增约束「新写路径不打开 v1–v12 旧库」。 |

> 未生成 delta diff（新源码树仅以本报告 §1 + 哈希清单固定字节状态；旧仓库未改）。

---

## 2. 验证（本机）

| 检查 | 命令 / 口径 | 结果 |
|---|---|---|
| 构建 | `cd _pkg-build/p0a1/next-src-6d11c44 && node tools/build.mjs` | ✓ 120 文件（`dist/`） |
| 单测 | `node tools/test.mjs` | **149 tests / 149 pass / 0 fail**（13 文件：architecture 6、extraction 19、host-cordis 2、lifecycle 16、logging 10、plugin 6、ports 30、retrieval 15、sqlite 4、storage 7、temporal 10、valve 17、write 7） |
| 架构检查 | `node tools/architecture.mjs` | **60 文件 / 258 依赖边 / 0 违规**（R1–R8） |
| 行为快照 | `node _pkg-build/p0a1/snapshot/verify.mjs --impl <旧仓库>/lib/index.js` | **pass=56 allowed=0 fail=0** |
| 旧仓库 | `git -C <旧仓库> status --short` | 干净（未改） |
| 阶段 B 适配器自检 | `P2C_BRIDGE=bench-p2c/valve_bridge_stageb.mjs python bench-p2c/selfcheck_p2c.py` | **12/12 passed**（注册、提示非空、硬顶 ≤2100、degraded 空、cutoff 内、确定性、mark 幂等、tail 可见/被用/rewind 消失） |
| 官方泄漏哨兵 | `P2C_BRIDGE=bench-p2c/valve_bridge_stageb.mjs python bench-p2c/run_p2c.py --release <dataset> --system loom-valve --split dev --run p3b-dev-sentinel --sentinel` | **0/24 泄漏**（M01 12 点 + M02 12 点，`turns_after_cutoff`/canary 全空；输出 `bench-p2c/out/dev-sentinel-p3b/sentinel-enforced.json`） |
| 离线 dev 检索面 | `P2C_BRIDGE=bench-p2c/valve_bridge_stageb.mjs python bench-p2c/offline_probe.py --release <dataset> --out bench-p2c/out/dev-offline-p3b` | 见 §3（797 主榜 + 76 自然 tier A） |

### 2.1 阶段 B 桥与读数口径

- `bench-p2c/valve_bridge_stageb.mjs`（新增）：协议与 `valve_bridge.mjs` 相同（`open/turn/compile/mark/rewind/close`）；`turn` 经新 `ingestTurn` 写库（`createLoomNext(storage.mode:'sqlite-rw')`、`timeZone:'Asia/Shanghai'`、`fixedClock(at)`、`InMemoryAudit`）；`compile` 用只读 `createLoomNext` 打开同一 v13 库；快照 `VACUUM INTO` + 整库替换，复用 `work-live.db`；`P3B_NEXT_INDEX` 默认指向 `next-src-6d11c44/dist/index.js`。
- 与 P3-A/阶段 A 的差异只在写入侧：阶段 A 的 `turn` 走旧仓库 `createLoom`（v12 库）。因此 §3 是「新阀门 + 旧写」→「新阀门 + 新写」的可比读数。
- **`R-08` 维持有条件重开**；`P2-D` 模拟端到端未重跑（其分数是 P3-A 前读数，不能当本批结果）。

---

## 3. 离线 dev 读数对比（P3-A → P3-B，非官方口径）

> 口径说明：同一 `loom-valve`、同一 dev 集、无答题/判分模型；`evidence_hit_any/all` 只测 answer-key 的 `evidence_turns` 是否进入 `used_turns`；自然榜 `needed_reached` 为 `evidence` 中「第 N 轮」∩ `used_turns`。**不是官方 A/S，不可对外比较**。

### 3.1 主榜 dev（797 题；有 evidence 金标 628 题）

| 指标 | P3-A | P3-B | 变化 |
|---|---:|---:|---:|
| `evidence_hit_any` | 50.2%（315/628） | **51.9%（326/628）** | +1.7pp（+15 新增 / 4 挤出） |
| `evidence_hit_all` | 23.1%（145/628） | **25.3%（159/628）** | +2.2pp |
| `degraded` / `leak` | 0 / 0 | 0 / 0 | — |
| token 中位 / P95 / max | 1932 / 1998 / 2000 | **1967 / 1999 / 2000** | +35 / +1 / 0 |
| token ≥1950 / >2100 | 383 / 0 | 435 / 0 | 负责人：1950–2150 不处理 |
| `due_day` any / all（43 有金标） | 79.1% / 25.6% | 79.1% / 25.6% | 持平 |
| `no_due_control` any / all（43） | 14.0% / 11.6% | 14.0% / 11.6% | 持平 |
| `date_key` any / all（27） | 70.4% / 29.6% | 70.4% / **33.3%** | 0 / +1 题 |
| `aggregate` any / all（24） | 58.3% / 8.3% | 58.3% / 8.3% | 持平 |
| `implicit` any / all（295） | 40.0% / 13.9% | **43.1% / 18.0%** | +3.1pp / +4.1pp（any +9、all +12） |
| `regular` any / all（106） | 52.8% / 33.0% | 52.8% / **34.0%** | 0 / +1 题 |
| `premise_twin` any / all（56） | 91.1% / 60.7% | **92.9%** / 58.9% | +1 题 / −1 题 |
| `time_twin` any / all（14） | 42.9% / 35.7% | **50.0% / 42.9%** | +1 题 / +1 题 |
| `condition_control` any / all（10） | 40.0% / 30.0% | 40.0% / 30.0% | 持平 |
| `condition_twin` any / all（10） | 70.0% / 10.0% | 70.0% / 10.0% | 持平 |
| 分人物 any（M01 / M02） | 61.3% / 39.6% | 61.0% / **43.3%** | −0.3pp / +3.7pp |

- 增长 15 题类型：`implicit` 11、`date_key` 1、`premise_twin` 1、`regular` 1、`time_twin` 1。
- 丢失 4 题（`evidence_hit_any` 从命中变未命中，均非到期类整体回退）：`M01-G139/e`（date_key，token 1642→1740）、`M01-G187/s2`（implicit，1447→1396）、`M01-G190/s2`（implicit，1987→1994）、`M02-G188/g`（regular，1980→1993）。丢失原因未逐题深挖，列入观察项（多为高 token/选择数接近，疑似重构后排序/预算挤出）。
- `premise_twin` any +1 但 all −1：同一题组内单题命中变化；整体 `all` 仍 +14 题。

### 3.2 自然榜 dev tier A（76 题；tier B 19 题依赖现场模型回复，离线不跑）

| 类别 | n | reached P3-A → P3-B | `terms_absent` 子串命中（诊断） | token 中位 |
|---|---:|---:|---:|---:|
| X | 30 | 15 → 15（**50.0% 持平**） | 76.7% → 80.0% | 1851 → 1972 |
| 其中 X4 | 13 | 10 → 10（**76.9% 持平**） | — | — |
| H | 12 | 8 → 8（66.7%） | 58.3% → 58.3% | 1835 → 1975 |
| Y | 14 | 4 → 4（28.6%；失 1 得 1） | 50.0% → 50.0% | 1482 → 1647 |
| Z | 14 | 1 → **2（7.1% → 14.3%）** | 21.4% → 21.4% | 1977 → 1979 |
| N0 | 6 | 0 → 0（0%） | 0.0% → 0.0% | 1493 → 1592 |
| 全体 | 76 | 28 → 29（gain 3 / lost 2） | 40 → 41 题（hits 105 → 106） | 1851 → 1969 |

- reached 变化：得 `NAT22-M02-D0008`（Z）、`NAT-M02-Z1-08`（Z）、`NAT22-M02-D1010`（Y）；失 `NAT22-M01-D1009`（Y）、`NAT-M01-H1-03`（Z）。
- `leak_items=0`、`degraded_items=0`；全体 token P95 1995→1997、max 1999→1999。
- `terms_absent` 只是「原始子串是否出现在提示词」的离线诊断，**不等于说漏嘴/判分结论**；Y/N0 克制侧待官方自然榜 dev 判分。

### 3.3 读数解读

- 写侧重写的主要收益在主榜 `implicit`（any +3.1pp、all +4.1pp）：新写路径的规则抽取把更多可复用细节（事实/别名/事件）落进 `facts`，且 `duePrecision` 独立列 + 双写使到期卡在合并/改期后仍可读。
- 自然 tier A 到达率持平（X 15/30 未变）：说明当前瓶颈已不在写入/到期整理，而在 X 类问题的分词/语义召回与阀门选择（`R-08` 语义通道与 P4 预算渲染相关）。
- token 压力上升（主榜中位 +35、≥1950 383→435，自然中位 +118）：仍在默认 2000 内、`>2100` 为 0，但已接近负责人「≤2150 不管」的上沿；P4/P8 接管默认路径前需复核，不调高上限。

---

## 4. 与旧写侧的刻意差异与已知风险

1. **无 `pendingDue` 二次确认**：旧引擎对到期句有「先记 pending、下一轮确认」流程；新写入一次性落 due（规则抽取 + 到期窗口），简化状态机。若后续官方读数显示误判到期，可再评估是否加回。
2. **无模型抽取 / 叙事 / 画像 / 日记**：`extraction.ts` 仅规则抽取（与旧 `extractWithRules` 等价，去掉未用字段）；不生成叙事、印象、情绪 cues、日记。
3. **合并判据**：同 `kind` 且（文本相等或 `tokenJaccard ≥ 0.85`）；不跨 kind 合并；`instruction` 只进 `preferences`（同文本 active 去重），不进 `facts`。
4. **每轮一条事件**：`events` 固定一轮一条（title/summary 取自抽取，空则原话），`domain='other'`、`body=''`；不再按对话片段/单元合并事件。
5. **`l0_due` 只写 user 行**：assistant 行不写到到期窗口；`tz` 缺省 `"UTC"`（由调用方传 `timeZone`）；`plain` 与 `festive` 两窗口都写。
6. **`duePrecision` 双写**：写侧只认六值（`day|week|month|year|fuzzy|window`），无 due 时写 `NULL`；合并带新 due 时同时刷新 `due_precision` 列与 `evidence.duePrecision` 并清 `resolved_at/expired_at`；读侧按「列 → evidence → 窗口宽度推断」三级取（P3-A 兜底保留）。
7. **`appendTurn` 与 `ingestTurn` 分工**：新会话只能由 `ingestTurn` 首建（含按需建 `identities` 行）；`appendTurn` 要求会话已存在且 `sessions.identity_id` 与 `turn.identityId` 一致（事务内条件校验，PR-03），`(sessionId, seq)` 是同 `l0.id` 主键幂等（PR-04），不创建会话。
8. **v13 新库与旧库隔离**：`sqlite-rw` 只接受不存在/空的路径或已是 v13 的库；v1–v12 旧库直接 `DataCorruption` 不写盘；旧库迁移到 v13 未做（P8）。
9. **`l0.consolidated=1`**：新写入的 L0 直接标已整合（每轮即时抽取/整理），不再有批量 `markL0Consolidated` 阈值语义（`S-11` 留 P5/P8 再定）。
10. **`events` 不写 `event_id` 到 L0**：当前新写入不维护旧版 `l0.event_id` 单元首行标记（`E-09` 记录项），读侧事件簇按 `events.l0_from/l0_to` 关联。
11. **旧写路径未改**：旧仓库 `lib/` 完全未动；阶段 A（旧写+新读）仍可复现（`bench-p2c/valve_bridge.mjs`）；新源码树不 commit/push。

---

## 5. 未做 / 下一步

- **未重跑 P2-D 模拟端到端**与**未跑 P4 宿主提示块/预算接线**；官方 A/S 仍待 `BENCH22_DEEPSEEK_KEY_FILE`。
- **P4（下一批建议）**：渲染与预算接产品面（宿主提示块/工具文本继续复用编译器，逐字对齐快照 T2/T5）——当写入链路已在 `sqlite-rw` 跑通，下一步应把新读写接到宿主插件默认路径（配置 `storage.mode:'sqlite-rw'` + 宿主写入/编译调用），之后再做 P5（ARC/人设/身份合并）、P6（17 工具/提示块/宿主认证）、P8（v1–v12 → v13 迁移切换）。
- 已登记未决项：`PR-02`（真实 `SessionOwnership` 数据源，当前默认 `refusingSessionOwnership`）、`S-09`（混合 session 整合语义）、`S-11`（`markL0Consolidated` 语义）、`S-12`（P4）；token 校准（网关 `usage.prompt_tokens`）；`R-08` 待官方 dev A/S。
- 本批未改旧仓库、`snapshot/**`、`golden/**`；源码工作树不 commit/push（仅归档交付物到 `lingou-shao/my-misc-reloom`）。

---

## 6. 交付清单

- 新源码工作树改动（21 文件；哈希见 `P3_B_FILES_2026-12-19.sha256`）：
  - 新增：`src/infrastructure/storage/write-schema.ts`、`src/infrastructure/storage/sqlite-memory-writer.ts`、`src/infrastructure/storage/sqlite-writable-repository.ts`、`src/application/ports/memory-writer.ts`、`src/application/use-cases/ingest-turn.ts`、`src/domain/temporal.ts`、`src/domain/extraction.ts`、`test/write.test.mjs`、`test/extraction.test.mjs`、`test/temporal.test.mjs`。
  - 修改：`src/application/ports/audit.ts`、`src/application/services.ts`、`src/infrastructure/placeholder/unimplemented.ts`、`src/composition/config.ts`、`src/composition/container.ts`、`src/infrastructure/storage/schema.ts`、`src/domain/evidence.ts`、`src/infrastructure/storage/evidence-reader.ts`、`src/index.ts`、`test/storage.test.mjs`、`ARCHITECTURE.md`。
- 仓外基准产物：
  - `bench-p2c/valve_bridge_stageb.mjs`
  - `bench-p2c/out/dev-offline-p3b/summary.json`
  - `bench-p2c/out/dev-offline-p3b/main-dev-retrieval.jsonl`（797 行）
  - `bench-p2c/out/dev-offline-p3b/natural-dev-tierA-retrieval.jsonl`（76 行）
  - `bench-p2c/out/dev-sentinel-p3b/sentinel-enforced.json`（哨兵 0/24）
- 根文档更新：`REFACTOR_MASTER_PLAN_2026-12-17.md`（v1.7）、`DECISION_REGISTER_2026-12-17.md`（`R-08`/`R-09`/`R-10` 备注 + 签字流水）、`VALVE_DESIGN_2026-12-18.md` §7（阶段 B 已交付）。
- 清单：`P3_B_FILES_2026-12-19.sha256`（覆盖本报告、根文档、新源码改动文件、`bench-p2c` 新产物）。
