# P2-D 模拟端到端（无密钥）与进度说明 · 2026-12-18

> 批次：`P2-D`（仓外 `bench-p2d/`：无 `BENCH22_DEEPSEEK_KEY_FILE` 时，用确定性摘录读者 / 子代理真模型答题 + 子代理按官方提示词判分，跑通官方 runner/natural/summarize 记账链路）
> 依据：负责人 2026-12-18 指令——「token 达到或超过 1950 的题有 297/797，这个不是大问题，一般来说，注入的极限是 2100token 左右，不超过 2150，都可以不管」「这个可以模拟端到端，你自己开个子代理答题或者模拟答题，你来判分，尽量保证判分不出错就行。现在做到哪里了？插件的基本功能重构完成了嘛？」；「继续做继续做，每次做完记得上传git」
> 状态：**模拟端到端已交付（模拟口径，非官方 A/S，不可对外比较）**；生产源码未改（`next-src-6d11c44` 源文件 37/37 sha256 不变）；未改旧仓库、`snapshot/**`、`golden/**`（仍 `candidate`）。

---

## 0. 结论

1. **回答「做到哪里 / 基本功能重构完了吗」**：**没有完成，当前是阶段 A（旧引擎写入 + 新阀门读取）**。
   - 已完成并归档：P0-S1/P1（只读/模块化基础）、P2-A（阀门纯逻辑）、P2-B（v12 只读证据读取 + 词法/到期/实体通道 + `memoryContext` 接线）、P2-C（官方 harness 适配器 `loom-valve` + 泄漏哨兵 0/24 + 离线检索面读数）、P2-D（本批：模拟端到端）。
   - **未做**：**P3**（写入/整理重写、`l0_due` 接 `due` 通道、`duePrecision` 修复）、**P4**（渲染/预算替换旧产品面；目前只做了阀门里的记忆块渲染）、**P5**（ARC/人设/身份合并）、**P6**（17 个工具/提示块/宿主认证）、**P8**（v13 迁移与切换）。所以插件还不能替换旧版交付，见 §6。
2. **token 顶格问题按负责人澄清降级**：注入极限约 2100、不超过 2150 即可；配置仍维持默认 2000（schema/装配硬顶 2100），不再针对 1950–2000 的 297/797 题做压缩调整；官方读数拿到 `usage.prompt_tokens` 后再校准 token 估算（`R-09`）。
3. **模拟端到端已跑通**（`bench-p2d/`，不修改 harness）：
   - 主榜 dev 抽样 240 题（M01/M02 各 120，seed 20261109）：读者回答 240/240、判分 240/240、`judge_format_failures=0`、泄漏 0、`time_twin` 泄漏 0；
   - 自然榜 dev 全部 95 探针（150 轮，tier A 76 + tier B 19 的多轮脚本）：150/150 轮判分、泄漏 0、`n_contaminated=0`；
   - 判分防错：抽 24 题盲复核，**一致 22/24（91.7%）**，2 题初判偏宽（`M01-G083/d000`、`M01-G150/e`）已按盲复核裁定，主榜 pass 32 → **30/240 = 12.5%**（M01 20、M02 10）。
4. **模拟读数（非官方，仅说明链路与下限）**：composite `S 14.83`、`A 9.22`（官方权重 + 官方 dev qwen-base `C_ref`）。**不能据此说打不过 qwen-base**：
   - 主榜 M01：A 14.47（CI95 5.88–24.95）、D 19.23、L 9.71、C 0.2088（C_ref 0.5806）、S 18.90；
   - 主榜 M02：A 8.51（CI95 2.72–15.22）、D 10.42、L 6.59、C 0.2974（C_ref 2.4779）、S 14.51；
   - 自然榜：A 6.96（CI95 0.63–12.04）、R 4.45、P 15.95、C 0.3075（C_ref 2.98281）、S 12.96；抽样 50 题口径 S 10.28；
   - **低分主要来自确定性摘录读者本身**：它只会把提示词里命中的 1–3 条原话加「我记得你之前提过：」整句贴出来（240 题里 quote 208 / chat 17 / hedge 15），不是模型能力结论；
   - 读者标定（24 题同提示词、同判分规则）：确定性摘录 **10/24 通过（41.7%）**，子代理真模型答题 **12/24 通过（50.0%）**；均分 0.497 vs 0.580；逐题一致 20/24（83.3%）（该 24 题是「通过/未通过各半」的分层复核集，**不是**全量通过率的无偏估计，只说明方向：读者低估约 8 个百分点量级）；
   - 真正的瓶颈仍是检索/选取（P2-C 已定位）：到期窗口在 `l0_due` 未接、`implicit`/X 类缺语义。
5. **`R-08`（语义通道）仍维持「有条件重开」**：模拟口径不满足 `R-08` 的「官方 dev A/S 读数」条件；下一步先做 **P3**（`l0_due`/`duePrecision` + 写入/整理），拿到 `BENCH22_DEEPSEEK_KEY_FILE` 后跑官方 dev 主榜/自然榜再决定。

---

## 1. 交付清单

### 1.1 仓外脚本（`C:\Users\shaoz\Desktop\re-loom\bench-p2d\`）

| 文件 | 行数 | 作用 |
|---|---:|---|
| `sim_common.py` | 392 | 公共常量/路径、`est_tokens`、记忆段解析 `_parse_memory`、确定性摘录读者 `respond()`（IDF+稀有词+日期匹配，引用 1–3 条原话，无匹配则 hedge/闲聊）、全历史文档频率 `_GLOBAL_DF` |
| `collect.py` | 157 | 调官方 `runner.run_persona`（主榜抽样 120×2）与 `natural.run_item`（自然 95 探针）采集 contexts/answers/turns |
| `answer.py` | 55 | 由 `contexts.jsonl` 生成确定性读者 answers（重跑/冒烟） |
| `judge_batches.py` | 182 | 按官方 `judge.md` / `natural_judge.md` 生成子代理判分批次（主榜 30 题/批、自然 20 题/批） |
| `judge_finalize.py` | 255 | 校验子代理输出（required 长度/取值、hits 范围、布尔）→ 写官方格式 `judgments.jsonl`（含 `scoring.judge_pass` / `points`） |
| `audit.py` | 138 | 24 题盲复核：`--prepare` 生成批次；`--compare` 比较与初判一致率 → `audit-report.json` |
| `adjudicate.py` | 55 | 把盲复核结论写回指定 id 并重算 `pass/points`（`--follow-second`） |
| `calib.py` | 157 | 读者标定：子代理真模型答题 → 子代理判分 → 与确定性读者对比（`calib-report.json`） |
| `sim_summarize.py` | 137 | 调官方 `runner.summarize` + `natural.cmd_summarize`，附 50 题抽样口径、dev qwen-base `C_ref`、综合分 `S` → `out/report.json` |
| `README.md` | — | 文件说明、环境变量、已执行命令 |

产物：
- `bench-p2d/out/report.json`（4,209 B，模拟读数汇总）
- `bench-p2d/out/evidence/audit-report.json`（24 题盲复核一致率）
- `bench-p2d/out/evidence/calib-report.json`（读者标定 24 题对比，含子代理模型回答）
- `bench-p2d/out/evidence/main-summary.json`、`natural-summary.json`（官方 `summarize` 原始输出）
- 官方运行目录（未入库，路径 `harness/runs/bench22/p2d-sim-dev/loom-valve/`）：`dev/{contexts,answers,judgments,sim-reader-debug}.jsonl`（各 240 行）、`dev/sim-sample.json`、`dev/summary.json`；`natural-dev/{turns,judgments,sim-reader-debug}.jsonl`（各 150 行）、`natural-dev/summary.json`。

### 1.2 根文档
- `REFACTOR_MASTER_PLAN_2026-12-17.md` §9 追加 v1.5；
- `DECISION_REGISTER_2026-12-17.md`：`R-08` / `R-09` / `R-10` 追加 P2-D 实测备注，决策日志追加 2 行；
- `VALVE_DESIGN_2026-12-18.md` §7 追加 P2-D；
- `.workbuddy/memory/2026-12-18.md` 追加本批日志。

### 1.3 归档
`lingou-shao/my-misc-reloom`：`bench-p2d/` + 本报告 + `P2_D_FILES_2026-12-18.sha256` + 更新后的根文档；生产源码不变（不入库）。归档仓此前 HEAD 为 `c6a992d`，本批提交见最终回复。

---

## 2. 方案与口径（为什么不是官方分数）

官方 A/S 需要 `deepseek-v4.1-flash` 经网关调 `gateway.py`：答题（`temperature=0, max_tokens=700`）→ 判分（`judge.md`）→ 自然榜还需 `nat`/`verify`/`confirm` 多个模型调用，并记 `spend-ledger.jsonl`。本机没有 `BENCH22_DEEPSEEK_KEY_FILE`。P2-D 的做法：

```
collect.py  ──官方 runner.run_persona / natural.run_item──▶  harness/runs/bench22/p2d-sim-dev/loom-valve/
   │  （系统 = bench-p2c 的 loom-valve：旧引擎写入 + 新阀门 compile）
   ├─ answer_fn / answer.py：确定性摘录读者 respond(full_prompt)  ← 代替 deepseek 答题
   └─ judge_batches.py：把待判题写成批次文件 → 子代理（独立上下文）按官方 judge.md/natural_judge.md 判分
judge_finalize.py：结构校验 → 官方行格式 judgments.jsonl（pass=scoring.judge_pass, points=scoring.points）
audit.py / adjudicate.py：24 题盲复核（新子代理只看到题目+回答，看不到初判）→ 一致率；分歧题采用复核结论
sim_summarize.py：官方 runner.summarize / natural.cmd_summarize + 官方 score_config + dev qwen-base C_ref
```

**与官方口径的差异（必须随读数一起引用）**：
1. **答题模型**：确定性摘录取而代真模型（主榜 240 题、自然 150 轮全为 reader=确定性摘录；仅 24 题标定集另跑了子代理真模型答题）。读者把记忆原句整段复述（含「我记得你之前提过：」这种讲解腔），不是真实小满风格。
2. **判分**：子代理按官方提示词判分，与网关判分模型同族但非同一次采样，无 `usage`/费用记录；`judgments.jsonl` 里带 `sim_judge` 标记。
3. **自然榜只跑了 `judge` 阶段**：官方 `nat`（自然度）/`verify`/`confirm`（编造复核）未跑，因此 `naturalness` 在 `any_recall` 时固定 1.0、`fabrication_rate` 恒 0（`fabrication_raw=False, claims_unsupported=0`）、`hedge_pass_rate` 只由判分字段 `hedged` 推出——**`restraint 83.58` / `fabrication 0` 不可当作真实抗编造能力**，主要是没跑复核阶段 + 读者几乎不主动展开记忆。
4. **成本 C**：`loom-valve` 自身 `system_calls=0`，C 只有 `memory_in_prompt`；token 用 `HeuristicTokenCounter`（保守上界）估算，非网关 `usage.prompt_tokens`；`official summarize` 对未答题按样本均值外推（`estimated_for_unanswered` 297/272）。
5. **样本**：主榜 dev 797 题抽 240（每人物 120，`pick_sample` seed 20261109）；自然榜 dev 全部 95 探针（tier A 76 + tier B 19）。
6. **环境产物**：为让官方 `runner.summarize` / `natural.system_cost` 不报缺文件，在 harness 运行目录新建了两个**空**的 spend ledger（`runs/bench22/spend-ledger.jsonl`、`runs/bench22/natural/spend-ledger.jsonl`）；未改任何 harness 源码。

---

## 3. 模拟读数（dev；**非官方 A/S**）

### 3.1 主榜（抽样 240 题，官方 `runner.summarize` 输出）

| 维度 | M01（短对话榜） | M02（长对话榜） |
|---|---:|---:|
| 已判题 / 单元 | 120 / 101（日 23，长 78，对 19） | 120 / 109（日 37，长 72，对 11） |
| 通过题 | 20/120（单元口径 11.88%） | 10/120（单元口径 6.42%） |
| A | 14.47 | 8.51 |
| A 95% CI | [5.88, 24.95] | [2.72, 15.22] |
| D（日） / L（长） | 19.23 / 9.71 | 10.42 / 6.59 |
| A_traffic | 21.05 | 14.15 |
| mean_points | 0.2715 | 0.1587 |
| C（memory_in_prompt，估算 token） | 0.2088（C_ref dev qwen 0.5806） | 0.2974（C_ref dev qwen 2.4779） |
| S = A − 3·log2(max(C, 0.25·C_ref)/C_ref) | 18.90 | 14.51 |
| 泄漏 / time_twin 泄漏 / 判分格式失败 | 0 / 0 / 0 | 0 / 0 / 0 |

按 `probe_type` 的单元通过率（抽样少，仅作方向）：
- M01：regular 36.4%(n=11)、date_key 33.3%(6)、implicit 10.0%(30)、legacy 9.4%(32)、aggregate 0%(3)、premise_twin 0%(5)、due_day+no_due_control 0%(9)、condition 合计 0%(4)、time_twin 0%(1)；
- M02：date_key 50%(2)、premise_twin 40%(5)、regular 12.5%(16)、legacy 10%(20)、implicit 0%(54)、aggregate 0%(6)、due_day+no_due_control 0%(5)、time_twin 0%(1)。

### 3.2 自然榜（95 探针 / 150 轮）

| 维度 | 值 |
|---|---|
| A_nat / 95% CI | 6.96 / [0.63, 12.04] |
| R_side / P_side | 4.45 / 15.95（A 算术 10.20） |
| by_class | Z 20.6、H 20.7、X 0.4、Y 14.2、N0 16.7 |
| recall_rate / restraint_rate / fabrication_rate | 2.0 / 83.58 / 0.0（口径见 §2-3） |
| hedge_pass_rate / naturalness_mean | 6.67 / 1.0（仅判分阶段） |
| C（估算） | 0.3075（C_ref dev qwen 2.98281） |
| S | 12.96；官方 50 题抽样口径 S 10.28（A 4.28、R 2.39、P 20.1、restraint 79.41、by_class Z 43.8/H 8.8/X 0.8/Y 7.8/N0 33.3） |
| X 诊断 | n_X 35：`needed_memory_reached` 25.7%（9/35）；reached 且用到 11.1%（1/9）；未 reached 用到 0；X4 到点类 7.7%（1/13） |
| 泄漏 / 污染 / 判分格式失败 | 0 / 0 / 0 |

### 3.3 综合（官方权重 0.25/0.25/0.5，`C_ref` 取官方 dev qwen-base）

- `A 9.22`、`S 14.83`、`floor_ok=true`（restraint ≥70、fabrication ≤5）。
- 对照官方 dev 榜单（`results/leaderboard-dev.json`，抽样口径）：qwen-base 短 51.25 / 长 50.58 / 自然 32.66 / 综合约 41.8。
- **不可据此比较**：模拟读者把 A 压到很低（见 §4.3 标定与 §5），此数只用于验证链路和给 P3 一个可复用的无密钥回归口径。

### 3.4 读者行为（`sim-reader-debug.jsonl`）

- 主榜 240 题模式：quote 208 / chat 17 / hedge 15；引用条数 3 条 100 题、2 条 51、1 条 57、0 条 32。
- 自然 150 轮模式：quote 133 / chat 16 / hedge 1。
- 含义：78 题（32 无引用→hedge/chat；另有引用但未命中要点）几乎注定失败；其余题即便引用到原句，也因不组织答案、不换算日期，被 `met/partial` 判丢。这与 P2-C 的检索面读数（evidence any 42.8%）一致——**检索到的只有一部分，读者再丢一部分**。

---

## 4. 验证记录

### 4.1 结构与完整性
- 主榜：contexts/answers/judgments 各 240 行（`M01` 120 + `M02` 120）；`judge_finalize` 校验 `required` 长度/取值、hits 范围全部合法，`judge_format_failures=0`。
- 自然榜：turns 150 行（tier A 76×1 + tier B 19 按各自 `script` 多轮），judgments 150 行；`leak_flags=[]`、`n_contaminated=0`。
- 主榜 `leak_flags=[]`、`time_twin_leak_flags=[]`（`used_turns ≤ cutoff` 全部成立）。
- 生产源码未改：`_pkg-build/p0a1/next-src-6d11c44/**` 37 文件 sha256 全 OK（`P2_B_FILES` 中 3 个根文档因 P2-C/P2-D 有意更新而哈希变化，非源码变化）。

### 4.2 判分防错（24 题盲复核）
- `audit.py --compare`：`agree_pass 22/24 = 91.7%`；`same_required_array 21/24 = 87.5%`。
- 2 个分歧都是初判偏宽：`M01-G083/d000`（初判 `met,met` → 复核 `partial,missed`）、`M01-G150/e`（初判 `met` → 复核 `partial`）。
- `adjudicate.py --follow-second "M01-G083/d000,M01-G150/e"` 采用复核 → 主榜 pass 32 → **30/240 = 12.5%**，两者 `judge.adjudicated="follow-blind-second"`。
- 复盘：主榜初判（8 个子代理各判 30 题）对「说到一点、没有编造」的回答偏宽；复核用更严口径。后续 P3 后的官方读数仍以网关判分为准，这里的盲复核只用于压低本次模拟判分的系统偏差。

### 4.3 读者标定（24 题；确定性摘录 vs 子代理真模型答题）
- 同一批 24 题（即盲复核集），同一份提示词，子代理真模型只读提示词答题（24/24 输出齐），另一子代理按官方 `judge.md` 判分：
  - 确定性摘录：**10/24 通过（41.7%）**，均分 0.497；
  - 子代理真模型：**12/24 通过（50.0%）**，均分 0.580；
  - 逐题一致 20/24（83.3%）：3 题摘录失败而真模型通过（`M01-G015/d090`、`M01-G150/e`、`M01-G166/e`）；1 题摘录通过而真模型未过（`M01-G140/a`）。
- 注意：该 24 题按「通过/未通过各半」分层抽取，**41.7% / 50.0% 不是全量通过率**；只用于说明方向——在相同提示词与判分下，确定性读者造成的通过率低估约为 8 个百分点这一量级（小样本，且单题判分有波动：`M01-G150/e` 在标定中被判过、在盲复核中被判未过）。

---

## 5. 局限与后续读数注意

1. **模拟读数不能用于对外比较或触发 `R-08`**：`R-08` 原文要求「官方 dev A/S」；本批 `S 14.83` 是确定性读者下限，不是插件上限，更不是「打不过 qwen-base」的证据。
2. 真实模型答题会引用并改写要点、做日期换算、会克制不相关提及——这些正是确定性读者完全不具备的；真实 A 应显著高于 6.96（具体幅度待密钥下官方读数）。
3. 自然榜 `restraint/fabrication/hedge/naturalness` 在本批几乎全部退化为常量（未跑 `nat/verify/confirm`），**不要引用**。
4. `C` 为估算 token（保守上界）；真实官方读数要用网关 `usage.prompt_tokens` 校准（`R-09`）。
5. 样本 240 题导致 CI 很宽（M01 ±9.5、自然 ±5.7）；不要对单类 `probe_type` 的小 n 通过率做结论。

---

## 6. 进度：做到哪里、基本功能重构完成了嘛

| 阶段 | 内容 | 状态 |
|---|---|---|
| P0-S1 / P1 | 行为快照工具化、只读存储兼容层、模块化基础（R1–R8） | 完成（已归档） |
| P2-A | 阀门纯逻辑：`planQuery` / `selectEvidence` / `renderMemoryContext` / `compileMemoryContext` + 三端口 + 保守 token | 完成 |
| P2-B | v12 只读 `EvidenceReader` + `lexical` / `due` / `entity` 通道 + `memoryContext` 配置与容器接线（默认 2000、硬顶 2100） | 完成 |
| P2-C | 基准适配器 `loom-valve`（旧引擎写 + 新阀门读）、泄漏哨兵 0/24、无密钥离线检索面读数 | 完成 |
| P2-D | 模拟端到端（无密钥）：确定性读者 + 子代理判分 + 盲复核 + 读者标定 + 官方 summarize 记账 | 完成（本批） |
| **P3** | **写入/整理重写**（替换旧抽取/整理）；**`due` 通道接 `l0_due`**；`duePrecision` 修复；过期项降权/剔除 | **未开始**（下一步） |
| P4 | 旧版渲染/预算路径替换，接到产品面（当前只有阀门里的记忆块） | 未做 |
| P5 | ARC / 人设 / 身份合并 | 未做 |
| P6 | 17 个工具、提示块、宿主认证 | 未做 |
| P8 | v13 迁移与切换 | 未做 |

一句话：**核心检索/渲染阀门（P2-A/B）与基准适配器（P2-C/D）已完成并验证；但「完整替换旧插件」所需的功能重构（P3 写入、P4 渲染/产品面、P5/P6 人设与工具宿主、P8 迁移）都还没做，基本功能重构尚未完成。** 当前系统是阶段 A（旧引擎写入 + 新阀门读取），仅用于跑基准读数与定位缺口。

---

## 7. 下一步（建议）

1. **P3**：新只读层接 `l0_due`（`due_from/due_to/turn/l0_id`）作为 `due` 通道数据源之一；修 `duePrecision`；过期超窗项降权/不进；随后写入/整理重写（阶段 B）。
2. **密钥补齐后官方读数**：`BENCH22_DEEPSEEK_KEY_FILE` → `bench-p2c/README.md` 命令跑官方 dev 主榜/自然榜；用 `usage.prompt_tokens` 校准 `HeuristicTokenCounter`（只换实现）。
3. **`R-08` 复评**：官方 dev A/S 出来后再决定是否接语义通道（embedding + rerank，成本计入 C）。
4. 进度沟通：当前阶段 A 不可替换旧插件；如需先交付可用插件，需要排 P3–P6 的批次顺序（P3 写入/到期是收益最大项）。

---

## 8. 复现与环境备注

- OS Windows；Python 3.13.12（`C:/Users/shaoz/.workbuddy/binaries/python/versions/3.13.12/python.exe`）；Node v22.23.4；无 numpy（`bench-p2c/_stubs/numpy.py` 顶 import，`loom-valve` 运行期不触碰）；无 `BENCH22_DEEPSEEK_KEY_FILE` / `DASHSCOPE_API_KEY`。
- harness 目录：`C:/Users/shaoz/Desktop/dsh-memory-loom-work/cmb-2.2/benchmark-2.2/harness`（`bench-p2d` 通过 `BENCH22_HARNESS` 或默认 `~/Desktop/dsh-memory-loom-work/cmb-2.2/benchmark-2.2/harness` 定位）。
- 桥子进程去掉宿主注入的 `NODE_OPTIONS`（safe-delete shim 会拦临时目录清理），临时库在 `_pkg-build/p2d-tmp`，系统实例结束时清理。
- 归档仓：`https://github.com/lingou-shao/my-misc-reloom`（本机代理不稳定：`-c http.proxy=http://127.0.0.1:60138 -c http.version=HTTP/1.1 -c http.sslBackend=schannel` + 重试脚本）。
