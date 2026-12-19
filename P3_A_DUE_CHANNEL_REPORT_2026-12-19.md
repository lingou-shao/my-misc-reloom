# P3-A 到期通道修正（`l0_due` 接入 / 过期不推 / `dueToday` 保底 / `duePrecision` 读侧兜底）· 2026-12-19

> 批次：`P3-A`（P3 的读侧部分；写入/整理重写仍属 `P3-B`，未开始）
> 依据：负责人 2026-12-19 指令「好的，继续做」（承接 P2-D 完成后「先开 P3（先做 `l0_due` 接入 + `duePrecision`）」的建议）；`VALVE_DESIGN_2026-12-18.md` §7；`P2_C_BENCH_ADAPTER_REPORT_2026-12-18.md` §4.1；`LEGACY_VALVE_NOTES_2026-12-18.md`
> 状态：**读侧到期修正在新源码工作树完成并验证**（`_pkg-build/p0a1/next-src-6d11c44`，未 commit/push 源码工作树）；旧仓库、`snapshot/**`、`golden/**` 未改（`golden/` 仍 `candidate`）。官方 A/S 仍被缺 `BENCH22_DEEPSEEK_KEY_FILE` 阻塞。

---

## 0. 结论

1. **P3-A 只改读侧**（新阀门/证据读取），未动旧引擎写入（仍为阶段 A：旧库写入 + 新阀门读取）。共改 7 个源/测试文件 + `ARCHITECTURE.md`：
   - `due` 通道接 **`l0_due` 当期原话**（普通窗口 + 节日窗口；限本人当前会话、未 purge、120 天内；最多 12 条）；已过期事实**不再由 `due` 通道主动推送**（仍可由词法/实体通道按需召回并渲染 `（已过期）`）。
   - `selectEvidence` 新增 **`dueToday` 保底**：不看关键词，先装 `flags.dueToday` 卡，最多 `MAX_DUE_TODAY=6` 张（`due-today`）；装不下记 `due-today-budget`，不影响需求保底与贪心填充。
   - `EvidenceReader` 对**窗口含 `now` 的 `l0` 原话**升格为到期卡（`flags.dueToday`、`time.dueAt`/`duePrecision`、独立簇 `l0due:<id>`），窗口外恢复普通原话。
   - `duePrecision` 读侧兜底：`evidence.duePrecision` 缺失时按 `due_from..expires_at` 窗口宽度推断（≤25h → `day`、≤32d → `month`、≤370d → `year`、超宽或任一端缺失不猜）；**写侧回填未做（P3-B）**。
2. **验证全绿**：`tools/build.mjs` 构建 106 文件；`tools/test.mjs` **113/113**（10 个测试文件，新增/改写到期与 dueToday 用例）；`tools/architecture.mjs` **53 文件 / 220 边 / 0 违规**；`snapshot/verify.mjs --impl <旧仓库>/lib/index.js` **56/56**（0 allowed）；旧仓库工作树 HEAD `cbe5ab8` 未改。
3. **基准复跑（同一适配器 `loom-valve`、同一 dev 集、无密钥离线口径，不是官方 A/S）**：
   - 自检 `selfcheck_p2c.py` **12/12**；官方泄漏哨兵 `p3a-dev-sentinel` **0/24**（无泄漏）。
   - 主榜 dev 797 题：`due_day` 证据命中代理 **any 2.3% → 79.1%**（1/43 → 34/43）、**all 0.0% → 25.6%**；整体 **any 42.8% → 50.2%**（269 → 315/628）、**all 19.7% → 23.1%**（124 → 145/628）；`degraded=0`、`leak=0`。
   - 自然榜 dev tier A 76 题：X 类 `needed_memory_reached` **16.7% → 50.0%**（5/30 → 15/30，无回退），X4 到点 **7.7% → 76.9%**（1/13 → 10/13）；H 66.7% 持平、Y 21.4%→28.6%（3→4/14）、Z 7.1% 持平、N0 0%；`leak=0`、`degraded=0`。
   - token（硬顶仍 2100，默认 2000）：主榜中位 **1752 → 1932**、P95 **1996 → 1998**、最大 **2000**、`>2100` **0**；≥1950 从 297/797 增至 383/797（按负责人 2026-12-18 澄清「1950–2000 顶格不管」不压缩）；自然 tier A 中位 1699 → 1851、最大 1999。
4. **`R-08` 维持「有条件重开」**：离线读数已大幅缩小到期缺口，但官方 A/S 读数仍被密钥阻塞，不据此启用语义通道。`P3-B`（写入/整理/抽取重写 + `duePrecision` 写侧同写同更新）未开始，基本功能重构仍未完成。

---

## 1. 实现改动（新源码工作树 `_pkg-build/p0a1/next-src-6d11c44`）

| 文件 | 行数 | 改动 |
|---|---:|---|
| `src/infrastructure/storage/recall-store.ts` | 403 | 新增 `DueQuoteRow`、`DUE_QUOTE_LOOKBACK_MS=120d`、`DUE_QUOTE_SCAN_LIMIT=200`、`dueQuotes(scope, sessionId, now)`：先 `authorizeSessionScope`（可信 scope + 会话归属 `mayRead`）；旧 schema 缺表/缺列返回 `[]`、prepare 异常兜底 `[]`；`identity_id=?` + 可选 `created_at>=now-120d` + `session_id=?`；普通窗口 `due_from<=now<=due_to` 或节日窗口 `fest_from<=now<=fest_to`；`l0` 存在且含 `purge_at` 时要求 `purge_at IS NULL`；仅 SELECT 数值列（不回传身份/原文），`ORDER BY created_at DESC, l0_id ASC LIMIT 200`。 |
| `src/infrastructure/retrieval/recall-index.ts` | 29 | `RecallIndex` 新增 `dueQuotes(scope, sessionId, now)` 形状（类型来自 `DueQuoteRow`）。 |
| `src/infrastructure/retrieval/structured-due-channel.ts` | 120 | 重写分类与排序：桶 `DUE_NOW=4 / UPCOMING=3 / OPEN=2`、`MAX_DUE_HITS=12`；`classifyFact`：已过期（`expiresAt < now`）→ `null`（不再主动推送），无日期 plan → OPEN，`dueFrom<=now` → DUE_NOW，否则 UPCOMING；`classifyQuote`：任一窗口命中 now → DUE_NOW，anchor 取命中窗口结束最大值；合并 facts 与 `l0_due` 原话（ref `l0:<l0_id>`），按桶降序 → anchor 升序（+∞ 排后）→ ref 键升序稳定排序，截断到 `min(limit, 12)`；score 为桶值。 |
| `src/infrastructure/storage/evidence-reader.ts` | 668 | `parseDuePrecision` 优先读 `evidence.duePrecision`，缺失时 `deriveDuePrecision(dueFrom, expiresAt)` 按窗口宽度兜底（25h/32d/370d 阈值；不合格返回 `undefined`）；`loadCards` 在给出 `now` 时批量查 `l0_due` 标记（按 `l0_id IN (…)` 分块、含 `session_id` 过滤、普通/节日窗口任一含 now，取结束最大者 `dueAt`，≤25h 宽标记 `day`）；`#l0Card` 有标记时输出 `kind:"quote"`、`time.dueAt/duePrecision`、`flags:{dueToday:true}`、`clusterKey:"l0due:<id>"`、`sourceTurns:[turn.turn]`，窗口外与无 `now` 保持原普通原话逻辑（`event:<id>` / `l0:<id>`）。 |
| `src/application/context/select-evidence.ts` | 544 | 新增导出 `MAX_DUE_TODAY=6`；在预过滤/风险门后、需求保底前加 **2b `dueToday` 保底**：按 `compareScores` 取 `flags.dueToday===true` 卡，最多 6 张；装不下记 trace `dropped/due-today-budget`；`SelectedEvidence.reason` 注释补 `due-today`。 |
| `test/retrieval.test.mjs` | 626 | 更新 `due` 通道期望（不再含过期 `fact:4`）；新增 `due` 通道接 `l0_due` 测试（窗口/节日/120d/purge/会话隔离/越权抛 `unauthorized`/不回传身份与原文）；新增 `EvidenceReader` l0_due 升格 + 窗口外/无 now 退化测试；新增 `duePrecision` 兜底测试（day/month/超宽不猜）。 |
| `test/valve.test.mjs` | 809 | 新增 `dueToday` 保底测试：不看关键词先占预算、装不下的需求卡记 `budget`、需求仍报 missing、7 张时保底最多 6 张且第 7 张可在贪心阶段补位、紧预算记 `due-today-budget`。 |
| `ARCHITECTURE.md` | — | 更新目录职责与能力状态（P3-A 已实现；P3 拆为 P3-A 已交付 / P3-B 待做）。 |

> 未生成 delta diff 文件（P2-B 源码树仅存哈希清单，未留完整快照）；本报告 §1 列出全部改动文件，`P3_A_FILES_2026-12-19.sha256` 固定改动后的字节状态。

---

## 2. 验证（本机）

| 检查 | 命令 / 口径 | 结果 |
|---|---|---|
| 构建 | `cd _pkg-build/p0a1/next-src-6d11c44 && node tools/build.mjs` | ✓ 106 文件（`dist/`） |
| 单测 | `node tools/test.mjs` | **113 tests / 113 pass / 0 fail**（10 文件） |
| 架构检查 | `node tools/architecture.mjs` | **53 文件 / 220 依赖边 / 0 违规**（R1–R8） |
| 行为快照 | `node _pkg-build/p0a1/snapshot/verify.mjs --impl <旧仓库>/lib/index.js` | **pass=56 allowed=0 fail=0** |
| 旧仓库 | `git -C <旧仓库> status --short` / `rev-parse HEAD` | 干净；HEAD `cbe5ab806a13e4fe2d61ef8b8295aa0c6d4e37ba` |
| 适配器自检 | `python bench-p2c/selfcheck_p2c.py`（指向新 `dist/index.js`） | **12/12 passed** |
| 官方泄漏哨兵 | `python bench-p2c/run_p2c.py --release <dataset> --system loom-valve --split dev --run p3a-dev-sentinel --sentinel` | **0/24 泄漏**（M01 12 点 + M02 12 点，`turns_after_cutoff`/canary 全空） |
| 离线 dev 检索面 | `python bench-p2c/offline_probe.py --release <dataset> --out bench-p2c/out/dev-offline-p3a` | 见 §3（797 主榜 + 76 自然 tier A） |

旧仓库、`snapshot/**`、`golden/**` 未修改；`golden/` 仍标 `candidate`（冻结/`G-03` 白名单未动）。

---

## 3. 离线 dev 读数对比（P2-C → P3-A，非官方口径）

> 口径说明：同一 `loom-valve`（旧引擎写入 + 新阀门只读编译）、同一 dev 集、无答题/判分模型；`evidence_hit_any/all` 只测 answer-key 的 `evidence_turns` 是否进入 `used_turns`；自然榜 `needed_memory_reached` 为 `evidence` 中「第 N 轮」∩ `used_turns`。**不是官方 A/S，不可对外比较**。

### 3.1 主榜 dev（797 题；有 evidence 金标 628 题）

| 指标 | P2-C（旧） | P3-A（新） | 变化 |
|---|---:|---:|---:|
| `evidence_hit_any` | 42.8%（269/628） | **50.2%（315/628）** | +7.4pp（+46 题；+48 新增，2 题挤出） |
| `evidence_hit_all` | 19.7%（124/628） | **23.1%（145/628）** | +3.4pp |
| `degraded` / `leak` | 0 / 0 | 0 / 0 | — |
| token 中位 / P95 / max | 1752 / 1996 / 2000 | **1932 / 1998 / 2000** | +180 / +2 / 0 |
| token ≥1950 / ≥2000 / >2100 | 297 / 10 / 0 | 383 / 15 / 0 | 负责人已明确 1950–2000 不处理 |
| `due_day` any / all（45 题，43 有金标） | 2.3%（1/43）/ 0.0% | **79.1%（34/43）/ 25.6%（11/43）** | +76.8pp / +25.6pp |
| `no_due_control` any / all（43 题） | 0.0% / 0.0% | 14.0%（6/43）/ 11.6%（5/43） | 抽查为 `rank` 填充变化，非到期规则错推 |
| `date_key` any / all（27 题） | 66.7% / 25.9% | 70.4% / 29.6% | +1 题 / +1 题 |
| `aggregate` any / all（24 题） | 50.0% / 4.2% | 58.3% / 8.3% | +2 题 / +1 题 |
| `implicit` any / all（296 题，295 有金标） | 39.0% / 13.6% | 40.0% / 13.9% | +3 题 / +1 题（同时 2 题挤出） |
| `regular` any / all（106 题） | 52.8% / 32.1% | 52.8% / 33.0% | 持平 / +1 题 |
| `premise_twin` any / all（56 题） | 89.3% / 58.9% | 91.1% / 60.7% | +1 题 / +1 题 |
| 分人物 any（M01 / M02） | 50.5% / 35.6% | 61.3% / 39.6% | +10.8pp / +4.0pp |

- 回退 2 题（均为 `implicit`，证据因预算被挤出）：`M02-G146/h`、`M02-G189/s2`；没有其他类型 any/all 下降。
- 新增 48 题中 33 题为 `due_day`；`no_due_control` 6 题抽查 `M01-G171/s2`：新增 `used_turns` 来自 `rank` 选中的 `fact:284`（turn 2444，「周六…科目二下周二考…」），并非 `due-today` 卡；提示词含该事实的「截止 11-17」标注，是否影响真实克制需后续判分复核（`terms_absent`/forbidden 属判分侧，离线不下结论）。

### 3.2 自然榜 dev tier A（76 题；tier B 19 题依赖现场模型回复，离线不跑）

| 类别 | n | reached 旧 → 新 | `terms_absent` 子串命中（诊断，非判分）旧 → 新 | token 中位 旧 → 新 |
|---|---:|---:|---:|---:|
| X | 30 | 5 → **15（16.7% → 50.0%）** | 18 → 23 | 1731 → 1851 |
| 其中 X4 | 13 | 1 → **10（7.7% → 76.9%）** | — | — |
| H | 12 | 8 → 8（66.7%） | 8 → 7 | 1668 → 1835 |
| Y | 14 | 3 → 4（21.4% → 28.6%） | 6 → 7 | 1263 → 1482 |
| Z | 14 | 1 → 1（7.1%） | 3 → 3 | 1745 → 1977 |
| N0 | 6 | 0 → 0（0%） | 0 → 0 | 1572 → 1493 |
| 全体 | 76 | 17 → 28（gain 11，lost 0） | 35 → 40 题 | 1699 → 1851 |

- `leak_items=0`、`degraded_items=0`；全体 token P95 1998→1995、max 2000→1999。
- `terms_absent` 只是「原始子串是否出现在提示词」的离线诊断，**不等于说漏嘴/判分结论**；Y/N0 克制侧待官方自然榜 dev 判分。

---

## 4. 未做 / 下一步

- **未重跑 P2-D 模拟端到端**（240 题抽样 + 子代理判分）：本批以同一离线口径的前后对比验证机制生效；P2-D 的模拟分数（pass 30/240 等）是 P3-A 之前的读数，不能当作本批结果。
- **官方 A/S 仍待密钥**：`BENCH22_DEEPSEEK_KEY_FILE`（deepseek-v4.1-flash 答题/判分）；`DASHSCOPE_API_KEY` 仅 qwen-base 参照需要。命令见 `bench-p2c/README.md`。
- **P3-B（下一批）**：新写入/整理重写（旧规则抽取替换）、`duePrecision` 写侧同写同更新；之后 P4（宿主提示块/预算接线）、P5（ARC/人设/身份合并）、P6（17 工具/提示块/宿主认证）、P8（v13 迁移切换）；用网关 `usage.prompt_tokens` 校准 `HeuristicTokenCounter`。
- 本批未改旧仓库、`snapshot/**`、`golden/**`；源码工作树不 commit/push（仅归档交付物到 `lingou-shao/my-misc-reloom`）。

---

## 5. 交付清单

- 新源码工作树改动（见 §1；哈希见清单）：`_pkg-build/p0a1/next-src-6d11c44/{ARCHITECTURE.md, src/..., test/...}`。
- 仓外基准产物：
  - `bench-p2c/out/dev-offline-p3a/summary.json`
  - `bench-p2c/out/dev-offline-p3a/main-dev-retrieval.jsonl`（797 行）
  - `bench-p2c/out/dev-offline-p3a/natural-dev-tierA-retrieval.jsonl`（76 行）
  - `bench-p2c/out/dev-sentinel-p3a/sentinel-enforced.json`
- 根文档更新：`REFACTOR_MASTER_PLAN_2026-12-17.md`（v1.6）、`DECISION_REGISTER_2026-12-17.md`（`R-08`/`R-09`/`R-10` 备注 + 签字流水）、`VALVE_DESIGN_2026-12-18.md` §7。
- 清单：`P3_A_FILES_2026-12-19.sha256`（覆盖本报告、根文档、新源码改动文件、`bench-p2c/out/` 新产物）。
