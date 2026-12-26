# 检索消融实验框架（2026-12-26 设计稿 · 未执行）

> 目标：把「语义通道 / 候选池 / 融合评分」的后续改动变成可重复、可比较、可解释的消融实验；在验收前不修改产品默认行为与算法实现。
> 原则：**数据说话；正确性问题与算法策略问题分开；一次只改一个因素；所有实验固定同一题集、快照、预算与评估口径；保留逐题 trace。**

---

## 0. 冻结基线（A 与 A0）

| 项 | A（主基线） | A0（关闭语义对照） |
|---|---|---|
| 实现 | `dsh-memory-loom-0.3.2.tgz`（sha256 `321293f899257eacefa9d45939001107478fe23d1851f9a5a50fbe6eb02b54f2`） | 同左 |
| 配置 | `embedding.mode="local"` + 0.3.2 默认（`maxHits=8`, `minSimilarity=0.4`, `strengthWeight=0.6`, `maxDocs=20000`, `batchSize=32`, `threads=4`）；`admissionReplace=true`；`maxPromptTokens=2000`；`limitPerChannel=40`；`includeRecent=true`；`recentLimit=6`；`timeZone="Asia/Shanghai"` | 同左但 `embedding.mode="off"` |
| 既有读数（2.2 dev 797） | legacy any 58.1%（365/628）、all 28.8%（181/628）；tokens 中位/P95/max 1968/1998/2000；leak 0、degraded 0；单轮 1243.7s | 预期复现 `valve-probe-base`：any 51.9%、all 25.3%；tokens 1967/1999/2000 |
| 模型文件 | `config.json` `d4193ead…fff42`；`model_quantized.onnx` `15b717c3…cd19bcc`；`tokenizer.json` `48cea5d4…e26` | 同左 |
| 数据 | 2.2 目录 manifest sha256 `44b068b9…ba3ce`（M01/M02 各 history sha256 按 manifest）；714 manifest `1d4026b6…94b34` | 同左 |

- 基线首次运行必须逐字段复现 A 的 legacy 读数（any/all/tokens/leak/degraded）；不一致即停止后续实验，先查快照或构建一致性。
- **A′（正确性修正后的参考基线）** = A + B + C（见 §4）；D/E/F 全部在 A′ 上比较，避免把正确性修正混入算法收益。
- 产品默认仍是 `embedding.mode="off"`；本阶段不发布任何算法臂，不改包。

### 0.1 已测得的基线口径事实（来自 `valve-probe-base` 试算，628 题带证据）

- 现有 legacy any/all 的 `usedTurns` 包含**实际渲染的最近对话轮次**。旧基线 any 51.9% 中：仅靠被选中卡片的 `sourceTurns` 命中 36.3%，另有 **15.6pp 仅靠最近轮次命中**；两者同时命中 3.5%。
- 旧基线每题平均选中 27.3 张卡（628 题共 17,149 张）；其中 `sourceTurns` 与 gold 相交的卡 335 张，**卡级精度约 2.0%**。
- 被选中卡中 12.8% 的 `sourceTurns` 为空（fact 1025/9087、event 1135/6797、preference 32/90、l0 4/1175）。
- 因此：必须同时保留 **legacy 口径**（与 0.3.2 读数可比）和 **检索归因口径**（排除最近轮次，单独衡量召回/排序）；精度指标必须明确空归因卡的处理规则（见 §2）。

---

## 1. 评测集合（所有实验共用，先冻结再跑）

### E1：Benchmark 2.2 dev 主榜 797 题（全量，不抽样）

- 题量：797（M01 411 / M02 386）；其中 **628 题带 `evidence_turns`**（M01 305 / M02 323），169 题无 gold 证据。
- 628 题覆盖 10 个带证据的 `probe_type`：implicit 295、regular 106、premise_twin 56、due_day 43、no_due_control 43、date_key 27、aggregate 24、time_twin 14、condition_twin 10、condition_control 10。
- 用途：
  - 有证据 628 题：检索类指标（any/all/Precision/Recall/MRR/NDCG/负向样本）的统计总体；
  - 全量 797 题：tokens 硬顶、leak、degraded、延迟、稳定性；169 无证据题不进入 Precision/Recall 分母。
- 现有探针 `bench-p2c/valve_probe.mjs` 已能产出该集合的逐题 JSONL；A 的 797 行读数在 `bench-p2c/out/sem-full-01/`。

### E2：714 数据集分层抽样 144 题（6 人物 × 6 类别组 × 4 题）

- 全量 714 题：6 人物（P01 88、P12 79、P14 82、P16 123、P17 172、P20 170）；**714 题全部有 gold 锚点轮次**（`anchors[].last_turn` 去重后：1 轮 531 题、2 轮 166 题、3 轮 13 题、4 轮 4 题），且全部 `last_turn <= cutoff_turn`（已核对，0 越界）。
- 每组 5 题的 6 个宏观类别按 `content_tags[0]` 归并（全量分布：计划约定 129、事实信息 166、推理冲突 177、偏好边界 90、对话叙事 73、时间变化 79）：
  - 偏好边界：偏好、带条件或期限的偏好和边界、边界、敏感的事
  - 计划约定：计划、约定和欠账、没说完要跟进的事、时间约定、生日
  - 时间变化：时间题、相对日期、真实变化、相似事件
  - 推理冲突：假设、计划假设梦转述猜测、没解释的矛盾、纠错、改口、分散的线索、资料不足
  - 对话叙事：助手自己说过的话、转述、共同编的故事
  - 事实信息：第三方事实、用户的基本信息、职业、称呼条件（及其余标签兜底）
- 抽样方法（批准后执行并冻结）：
  1. 固定种子字符串 `ablation-2026-12-26`；对每题计算 `sha256(seed + "|" + id)`，按升序作为排序键；
  2. 在 **36 个 `persona × 宏观组` 单元格**各取前 4 题（全量这 36 格的最小样本量恰为 4，故每格 4 题均可执行；共 144 题，占 714 的 20.2%）；
  3. 单元内若未覆盖 `source_origin`（added_only 431 / original_only 283）、gold 轮数桶（1 轮 vs ≥2 轮）或 `interval_days`（0/3/15/45），用同单元下一个哈希序候选按最小配额替换，保证每个可覆盖维度都出现；
  4. 输出 `sample-714-144.ids.txt`（排序后的题号）与 `sha256`，任何臂不得改动；跑完前不得重抽。
- 用途：跨数据集泛化与类别稳健性检验；714 原始 `content_tags` 全标签仍逐题保留用于细分类报告。E2 不用于调参选择，只用于确认/否决（见 §5.3）。

---

## 2. 指标定义

记号（逐题 q）：`G_q` = gold 证据轮次集合（2.2 `evidence_turns`；714 `anchors[].last_turn` 去重）；`R_q` = **真正渲染进最终文本**的证据卡（不含 selected 后又被 render-budget 剔除的卡）；`S_c` = 卡 c 的 `sourceTurns`。
- 检索归因轮次集合：`T_q = ⋃_{c∈R_q} S_c`；
- legacy 注入轮次集合：`U_q = T_q ∪` 实际渲染的最近轮次（等价现有 `usedTurns`）。
- 卡 c 对 q 的相关度：`g_q(c) = |S_c ∩ G_q|`（`g=0` 即不相关；`sourceTurns` 为空的卡按 0 处理，另报空归因率作为口径告警）。

| 指标 | 公式 / 定义 | 作用 |
|---|---|---|
| legacy any / all | `[G∩U≠∅]` / `[G⊆U]`，在 628 题上的比例 | 与 0.3.2 读数连续可比 |
| retrieval any / all | `[G∩T≠∅]` / `[G⊆T]`，628 题比例 | **检索主指标**，剔除最近轮次的免费命中 |
| Recall（macro/micro） | macro = `mean_q |G∩T|/|G|`；micro = `Σ|G∩T| / Σ|G|` | 找回多少 gold 证据 |
| Precision（macro/micro） | 卡级 `|{c∈R_q: g>0}| / |R_q|`（空 `R_q` 记 0）；macro = 题均值，micro = 合并计数；另报轮次级 `|G∩T|/|T|` | 注入记忆的纯度（**尤其关注**） |
| MRR@injected / MRR@pool | 注入序（按最终提示中卡片出现顺序）或候选池序（按最终 score 降序、ref 键升序）中首个相关卡的倒数名次；无命中 0；题均值 | 正确记忆是否排前 |
| NDCG@5 / @10（injected、pool） | 增益 `g_q(c)`；`DCG@K = Σ_{i≤K} g_i/log2(i+1)`；`IDCG@K` = 候选池按增益降序的前 K；`NDCG=DCG/IDCG`（IDCG=0 记 0） | 排序质量（可同时看注入序与候选池序，定位瓶颈在召回还是选择） |
| 候选池召回（诊断） | `pool_any`、`pool_recall_micro`、`pool_NDCG@10`：对进入选择器前（同簇去重后）的候选池计算；`pool_coverage` = 池内出现 gold 的题占比 | 区分「候选没找到」与「找到但没排/没装进」 |
| Token 消耗 | 每 `tokens`（`counter.estimate(text)`）的中位/P95/max/mean、每题 Δ、tokens/命中证据 | 上下文成本 |
| 负向样本 | 对每题与 A′ 比较：`lost_any`/`lost_all`（两口径）、`gained_any`/`gained_all`、`new_irrelevant_cards`（新增渲染且 g=0 的卡数）、`displaced_relevant_cards`（基线相关但本臂未渲染的卡数） | 是否挤掉原本正确记忆 / 塞入无关卡 |
| 稳定性 | ① 同臂跑 2 次，除计时字段外逐字节一致（text/selected/tokens/trace hash）；② 固定哈希切半（E1 按 case_id 哈希）两半方向一致；③ 配对 bootstrap 95% CI（10,000 次） | 可重复性与统计置信 |
| 延迟 | `compile_ms`：每臂中位/P95/P99/mean；首题冷启动 vs 稳定态分开；通道/读取/选择/渲染分段计时；并行跑臂不用于延迟读数，延迟另做串行轮 | 是否明显变慢 |
| 安全/口径护栏 | `leak_turns>0` 数、`degraded` 数及原因、`tokens>2000` 数、空归因卡占比、trace 完整率 | 硬性红线 |

> 注：上表卡级相关度只依赖 gold 轮次与 `sourceTurns`，不引入新的主观标注；空归因卡按 0 计入是保守口径，若某臂空归因卡占比相对 A′ 变动 >2pp，该臂精度对比需额外标注原因。Precision、MRR、NDCG 只在 628 题（2.2）gold 非空题上统计；169 题无 gold 仅进安全/token/延迟。

---

## 3. 实验组设计

### 第一阶段：正确性消融（只验证数据结构正确性，不用于挑算法）

| 臂 | 改动 | 必须通过的正确性不变量 | 对比对象 |
|---|---|---|---|
| A | 当前 0.3.2 + semantic defaults | 基线；legacy 读数逐项复现 | — |
| B | 保留所有通道来源与评分：跨通道按 ref 合并时保留完整 `{channel, rawScore, rank, normalized}` 记录；同簇去重时代表卡的 `channels` 取簇内所有成员 ref 的并集，`strength` 取簇内成员最大值（打分公式不变）；trace 不丢非代表成员来源 | ① 任一通道返回的命中都能在最终 trace 中回溯到来源与原始分数；② 整簇成员卡信息不丢失；③ A/B 差异可逐题解释 | A |
| C | 同通道重复 ref 取最高分（不再取首条）；同分按 ref 键稳定 | ① 去重后分数 = 该 ref 在该通道的最高分；② 输入顺序不影响结果；③ 对现有四通道若本无重复，输出应逐字节不变（有记录） | A、B |
| A′ | A + B + C（正确性修正后的参考基线） | B/C 不变量全部成立 | A |

- B/C 属于数据正确性：**不因总指标升降决定是否保留**；指标照实跑出来作为记录。D/E/F 必须只在 A′ 上做，避免把正确性收益误读成融合策略收益。
- C 的不变量用单测（构造重复 hit 的假通道）与数据审计（记录每个通道重复 ref 出现次数）双验证；B 额外输出「受影响的题数、受影响卡片数」审计清单。

### 第二阶段：单因素算法消融（均在 A′ 上；除所列变量外所有常量与 A′ 相同）

不计入 A/B/C 与 A0；先单因素，后组合。参数表全部预先登记，跑完不追加。

**D. 多通道共识奖励（当前融合的 `max` 上加显式奖励）**
- 公式：`s_D(c) = min(1, s_A′(c) + β·(k_c − 1))`，其中 `s_A′(c)` 为 A′ 合并后的强度，`k_c` = 命中该卡的不同通道数（k=1 时无奖励）。
- 网格：`β ∈ {0.05, 0.10, 0.15, 0.20}`（4 个配置）。
- 敏感性变体 D-fam：`k` 改为「不同通道族」计数（关键词族={lexical, entity}、到期族={due}、语义族={semantic}），`β ∈ {0.05, 0.10, 0.15}`（3 个配置），检验词法/实体同时命中是否只是同源重复。
- 其余打分（`0.4·strength + 0.35·keywordFraction + 0.1·salience + KIND_WEIGHT + CERTAINTY_BONUS + flags`）与阈值不变。

**E. 加权 RRF 融合（替换「通道内名次归一 + max」）**
- 公式：`raw(c) = Σ_{ch∈hit(c)} w_ch / (k0 + rank_ch(c))`，`rank` 从 1 起；`w_lexical = w_due = w_entity = 1`，`w_semantic ∈ {0.3, 0.6, 1.0}`；`k0 ∈ {20, 60}`。
- 映射回 `strength ∈ [0,1]` 的两种归一化（都跑，不预判）：
  - E-max：`strength(c) = raw(c) / max_{x∈pool} raw(x)`（每问第一名=1，等价于放弃绝对通道校准）；
  - E-fixed：`strength(c) = min(1, raw(c) / Σ_{all 4 channels} w_ch/(k0+1))`（固定理论最大，保留通道权重含义）。
- 网格：`2 归一化 × 3 w_semantic × 2 k0 = 12` 个配置。下游打分、阈值、预算、2c 替换不变。
- 注意：RRF 的求和天然带“多通道共识”效应，E 与 D 并非正交；因此 F 的额外奖励应解读为“在 RRF 的隐式共识之外是否还有增益”。

**本阶段共 7（D）+ 12（E）= 19 个配置。**

### 第三阶段：组合实验（F）

- 组合公式：`s_F(c) = min(1, s_RRF(c) + β·(k_c − 1))`（`s_RRF` 为 E 归一化后的强度，`k_c` 同上）。
- 选参规则预先固定：按 §5.3 主端点（只用 E1）在各组网格内排名，取 **D 组前 2 × E 组前 2 = 4 个组合**（`D_best1/2 + E_best1/2`）；不根据组合结果反选参数。
- 报告同时给出各组最优臂、4 个组合、是否存在超加性（组合 > 最优单因素）以及是否只是 RRF 隐式共识的重复计分。
- 总计：A/A0/B/C/A′ 5 个 + D/E 19 个 + F 4 个 = **28 个臂配置**；每臂 2 次运行做逐字节确定性（共 56 次抓取；延迟另做串行轮）。

---

## 4. 逐题 Trace 与可复现基础设施

目录建议：`re-loom/bench-ablation/`（仓外实验工具，**不改 `src/`、不重新打包、不接产品默认路径**）。

### 4.1 每臂 manifest（必须可校验，不匹配即 abort）
`arm_id`、源码/包哈希（A 用 0.3.2 tgz）、`eval-spec` 版本、2.2 manifest + histories 哈希、714 manifest + `sample-714-144` 哈希、模型 3 文件哈希、onnxruntime 版本、Node 版本、CPU/线程设置、完整配置 JSON、A 的代码/构建哈希、运行序号、开始时间。

### 4.2 逐题 trace JSONL（每个臂每道题一行）
- 元信息：`run_id, arm_id, params_hash, dataset, question_id, persona, probe_type/content_tags, cutoff_turn, now, config_hash`；
- 结果：`text_sha256, tokens, degraded[], leak_turns[], rendered_refs[], selected_refs[], omitted_refs[], recent_turns[], compile_ms`；
- 候选池完整 dump（**关键**）：对每个进入候选池的 ref（含被同簇去重丢弃的成员与阈值/预算丢弃的卡）：`ref, layer, cluster_key, source_turns, channels[{name, raw_score, rank_in_channel, channel_total, normalized_strength, weight, hit}], merged_strength, final_strength, score_components{strength, keyword_fraction, salience, kind, certainty, flags}, score, decision(selected/dropped/duplicate), reason(below-threshold/budget/due-today/need/rank/admission-replace/duplicate-cluster/render-budget...), cluster_representative_ref, prompt_position, card_tokens, card_text_sha256`（调试时可选落盘 card_text）；
- 2b/2c：`replacements[]` 保持一致记录；`usedTurns` 两口径（`card_turns`、`legacy_used_turns`）在 metrics 阶段由 trace 重算并与产品 `usedTurns` 校验一致。

### 4.3 实验工具结构
- `lab/`：从 A′ 纯函数复制出**仅实验用**的 `compile-context`/`select-evidence` 可插拔版本（merge 策略、score 组装钩子）；**A 臂直接用未改动的 `dist/` 构建**，并用 parity 测试验证「A_lab 输出 ≡ A_product 输出」在 E1+E2 全部逐字节一致，之后其他臂才允许用 lab 路径。
- `probe714.mjs`：714 适配（按 `cutoff_turn` 重放 6 条 history 的 v13 写入 → 逐题 `memoryContext.compile`；gold = `anchors[].last_turn` 去重；字段映射到与 2.2 相同的逐题行）。
- `metrics.mjs`：只从 trace + gold 计算 §2 全部指标；含合成用例单测（空 R_q、空归因、多卡覆盖同一 gold、IDCG=0 等）；验收前用旧基线 `valve-probe-base` 交叉核对 legacy any/all 与已知读数。
- `run.mjs`：支持 `--arm`、`--dataset E1|E2`、`--run 1|2`、`--trace-dir`、`--fail-on-hash-mismatch`；所有输出落到 `runs/<arm>/<run>/`。
- `report.mjs`：生成逐题 diff（gained/lost/all/precision/irrelevant cards）、按 `persona`、`probe_type`、宏观组、`content_tags` 的分层表与 CI；逐题 diff 必须可跳回 trace。

### 4.4 数据快照一致性的落地
- 2.2/714 均按原始 histories 重放；固定逻辑时钟、固定 `now`、固定线程数与 CPU 绑定说明；每臂运行后输出关键表行数/逻辑校验和（或 `VACUUM INTO` 后文件哈希，须注明 SQLite 非逐字节稳定时改用逻辑导出哈希），确认各臂同一题 cut-off 处的库状态一致。
- 714 只跑 E2 的 144 题分层集；2.2 跑 E1 全量 797；其余题不进入任何臂。

---

## 5. 统计与验收规则（建议稿，跑前需确认）

### 5.1 强制闸门（任一不过即不合格，不看分数）
- 每臂 `tokens` 最大值 ≤ 2000（配置固定 2000；产品 2100 硬顶不动）；
- `leak_turns > 0` 数 = 0；`degraded` = 0（语义不可用不得伪装正常）；
- 确定性：同臂两次运行除计时字段外 `text_sha256`、`selected_refs`、`tokens`、`trace`（规范化排序后）完全一致；
- trace 完整率 100%；A_lab ≡ A_product parity 全部通过；
- 样例/哈希/配置/模型哈希与 manifest 完全一致（若某臂因模型/版本差异失败，重跑前记录，不静默混批）。

### 5.2 正确性阶段（B/C/A′）
- B、C 的正确性不变量全部通过即保留，不论指标升降；若指标变化显著，在报告中解释并作为 A′ 数值呈现。
- A′ 全量跑完才进入 D/E/F。

### 5.3 算法阶段（D/E/F）建议采用规则
- **主端点（预登记，共 2 个）**：E1（628 题）上的检索归因口径 `recall_macro` 与 `precision_macro`（卡级、空归因计 0）；每个候选相对 A′ 用按题配对的 bootstrap 95% CI（10,000 次）。
- **合格**需同时满足：
  1. 强制闸门全过；
  2. 两个主端点均不劣于 A′（Δ 的 95% CI 下界 ≥ 0；若采用非劣界 δ 需在跑前明确写出，建议 δ=0 做严格对照）；
  3. 至少一个主端点 95% CI 下界 > 0（确有改善）；
  4. `all_card` 与 legacy `all` 不下降；`lost_all = 0`（两口径）；`lost_any` 逐题列出，若 >0 则只能作为「待负责人裁决」，不能自动采纳（沿用此前“负向=0”的严格口径；若最终证明不可达，再单独讨论放宽）；
  5. token 中位/P95 均不高于 A′；`tokens` 硬顶不破；
  6. E2（144 题）方向一致：主端点相对 A′ 的点估计不反转且无显著负向（E2 不参与选参，只作外部否决）；
  7. 分层检查：`persona`、`probe_type`、714 宏观组、`content_tags` 中任一子集不得出现显著退化（若出现，即使总体通过也需列出并交负责人裁决）；说明样本量小的子组只作描述。
- **多臂比较/过拟合控制**：所有配置都报告完整结果表，不隐藏失败配置；选参按预先规定的端点（仅 E1）排序；若要做显著性宣称，注明多重比较处理（如 Benjamini–Hochberg 或 Holm）；E1 按 case_id 哈希切半检查两个半集方向是否一致。
- **次要指标**（MRR、NDCG@5/10、pool 指标、token/命中效率、延迟）全部报告但不参与自动达标判定，用于解释机制和发现权衡。
- 若多个配置都过闸，优先：更少新参数/机制更简单 > 更强的 precision/recall 效应 > 延迟更低；仍并列则交负责人看逐题 diff 决定。

---

## 6. 执行顺序与产出（待负责人拍板后开工）

1. **冻结与基线复现**：建立 `bench-ablation/`；落地 A 臂 E1+E2 基线 trace；核对 A legacy 读数 58.1/28.8、tokens 1968/1998/2000、leak/degraded=0；建 `sample-714-144` 并记录 sha256；验证 714 适配的 gold 映射。
2. **正确性基础设施**：实现 B/C 不变量单测与数据审计；输出 A→B、A→C、A→A′ 三组逐题 diff；锁定 A′。
3. **单因素消融**：跑 D（7 配置）、E（12 配置），每配置 2 次确定性运行；输出完整逐题 trace、全指标表、按题 diff 与分层表。
4. **组合实验**：取 D 前 2 × E 前 2 跑 F（4 配置）；比较单因素最优与组合。
5. **独立验收**：按 §5.3 闸门汇总；出「是否采纳 / 留作候选 / 否决」结论与逐题证据链；只有负责人签字后才把某个融合策略写入产品源码/新包，并另行补产品单测、架构检查、快照与打包归档。

### 需要负责人确认的 5 个设计点（确认后再写实验代码）
1. E2 = 714 分层抽样 **144 题（6×6×4）** 及上述 6 个宏观类别归并是否接受；还是改按原始 26 个标签/别的题量？
2. Precision/MRR/NDCG 的 gold 定义采用「`sourceTurns ∩ gold 轮次`，空归因卡计 0、并另报空归因率」是否接受；
3. legacy 口径与检索归因口径双轨（检索归因作为主端点）是否接受；
4. D/E 参数网格与 F 的 4 组合选法是否接受，是否需要扩/减网格；
5. §5.3 的「零负向 + 双主端点 + token 不劣」硬验收规则是否按此执行，或调整 token/精度非劣界。
