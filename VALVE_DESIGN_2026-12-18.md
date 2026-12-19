# 记忆上下文编译器（阀门）设计 · 2026-12-18

> 目标：在重构后的新版里解决「候选池里有、模型看不到 / 不会去看」这一类问题，使长期记忆系统在 `Ornn8/chat-memory-benchmark` 2.2 的三个榜上打过 Qwen 基础方案（qwen-base，最朴素的向量 + 重排 RAG），并守住产品约束：**长期记忆注入 ≤ 2100 token**。
> 配套：`REFACTOR_MASTER_PLAN_2026-12-17.md`、`DECISION_REGISTER_2026-12-17.md`。本文件是设计依据，不改旧仓库、不改 golden。

---

## 0. 结论

**能，而且这正是重构必须解决的核心问题。** 旧版的失败不在于「检索不到」（很多题的证据确实进了候选池），而在于**召回之后没有一层真正的「选择 → 压缩 → 打包 → 渲染」**：它把常驻块、搜索行、前两条展开直接拼在一起；预算被常驻块和重复表示占满，语义/时间/聚合通道缺失；2.2 的回答模型又**不能调工具**（`Retrieval.prompt` 是它唯一的记忆来源）。所以必须在回答前一次性把「对的证据」压进预算里——把阀门做成第一等公民，而不是检索的副产品或 prompt 的拼接。

新版把它做成一个独立的应用层用例：**Memory Context Compiler（记忆上下文编译器）**：
`QueryPlan → 多通道召回 → 证据卡（去重/压缩/来源轮次）→ 预算内选择与打包（阀门）→ 固定模板渲染 → 可审计 trace`。

---

## 1. 基准合同（必须按此设计，不靠假设）

来自 2.2 harness（`benchmark-2.2/harness/README.md`、`systems.py`、`runner.py`、`natural.py`、`SCORING.md`、`RULES.md`）与旧适配器 `bench-22/loom_system.py`：

- 系统只需实现 `ingest(turn)`、`retrieve(question, now, cutoff_turn) -> Retrieval(prompt, used_turns, meta)`；自然榜另有 `mark()` / `rewind(token)`（`begin_tail()` 可选）。
- `turn = {turn, time, user, assistant}`，严格按时间顺序喂到截止轮；`retrieve` 必须只读，不得把考题/未来信息写入记忆。
- **回答模型**（DeepSeek V4.1 flash，温度 0、关闭思考）收到的**唯一输入**是：
  `retrieval.prompt + "\n\n【现在】{now}\n用户：{question}"`（自然榜再加一句「这是日常聊天…」）。
  **回答模型没有工具调用能力**；产品宿主里模型「会不会去查」不可依赖——必须**推送**（push），工具只是可选的二次能力。
- 成本 `C` 计入：系统自身每次模型调用（对话 / 向量 / 重排，按网关价目表）+ 塞进答题提示词的记忆文本 token；**答题与判分不计入 C**。综合分 `S = A − 3·log2(C / C_ref)`，`C_ref = qwen-base`。记忆文本越短越省成本（且用户约束 ≤ 2100 token）。
- 三榜：
  - 短对话 M01、长对话 M02：`A = (D + L) / 2`，按计分单元通过率（成对题两题都对才算对）。
  - 自然用记忆 NAT：`A = 2RP/(R+P)`，`R` 来自 X（该提时候提，40%）与 H（拿不准要说拿不准，10%），`P` 来自 Y（不该提不提，30%）、N0（无关闲聊不硬塞，10%）、Z（提不提都行，10%）。资格线：克制率 ≥ 70%，编造率 ≤ 5%。
  - 自然榜两个诊断：**X 类「需要的记忆进提示词了吗」**（`used_turns` 是否与证据轮次相交）、**「进了之后用上了吗」**（法医式判断）。`used_turns` 出现 > `visible_until` 的真实轮次会被判泄漏。
- Qwen-base 参考实现（`systems.py`）：按**单轮** `用户：…\n小满：…` 建库；Qwen3.7 embedding（2560 维）余弦 top-40 + 字符/二元 BM25 top-40，RRF（k=60）合并 pool-40；Qwen3.7 rerank 取 top-10；再加最近 6 轮；prompt 为固定角色开场 +「【过去的聊天片段】」10 轮 +「【最近的对话】」6 轮。qwen-base 封存成绩：总分 **48.7**（短 42.5 / 长 47.4 / 自然 52.5），`C = C_ref` 所以 `S = A`。

## 2. 旧版读数说明问题在哪（sealed1，v0.2.79）

来自 `dsh-memory-loom-work/09-读数-2.2/sealed1-审计-20261205.md`（同尺子，可复核）：

| 指标 | 数值 | 说明 |
|---|---|---|
| 总分 S | **36.99**（短 31.42 / 长 31.05 / 自然 42.75） | 三个榜的 A 为 29.31 / 25.05 / 36.75 |
| `mem_tokens / prompt_tokens` 中位 | **1770 / 1831 = 96.7%** | 提示词几乎全是记忆文本，却没有换来准确率 |
| X 类必需记忆到达率 | **46.8%**（248 题） | 「候选池里有，模型看不到」 |
| 进了之后用上率 | **57.8%**（没进也 14.4%） | 到了也未必用得上 |
| X4 到点类到达率 | **28.3%**（n=46） | 对时间敏感的证据最差 |
| `due_day`（到期日） | **110 题全 0**（M01 58 + M02 52，含对照组） | `duePrecision` 不落库/算不出到期日，是确定性缺陷 |
| 分类通过率 | regular 43.0/28.4；implicit 21.0/13.4；aggregate 10.9/6.4；date_key 57.5/53.1 | 越需要时间/聚合/两跳推理越低 |
| 自然榜分项 | X 19.1 / H 39.4 / Y 89.2 / N0 83.1 / Z 95.9 | 靠「不乱说」拿分，不是靠「答对」 |

## 3. 失效归因（按可改的结构列）

1. **回答前缺少「阀门」**：旧适配器 `retrieve` = `【常驻记忆】block + 【检索到的记忆】search 行 + 前 2 条 expand 原话`。这是拼接不是选择：预算几乎被常驻块（≈1.7k token 中位）耗尽，真正相关的证据若排在 top-10 之外/不在前 2 条展开里，就永远进不了 prompt。
2. **同一条记忆重复表达**：同一事件同时以 `F… / E… / P… / #L…` 出现（如 F2 香菜过敏、E4 香菜过敏、P2 备注香菜），每条都占 token + 检索名额；候选池里「看起来很多」，有效事实很少。
3. **没有最近对话 / 尾巴**：旧适配器 prompt 里没有「最近对话」段；而 2.2 的题（尤其自然榜多轮、tier B、尾部探针）依赖当前对话上下文，Qwen-base 固定带最近 6 轮。自然榜 `retrieve` 的当前 user 文本还在 prompt 末尾，但之前的 tail / 现场生成回复如果没有作为 recent 轮带入，模型只能在无上下文的单句里猜。
4. **只有词法通道**：旧版是 FTS/BM25 词面检索（0 模型调用），面对改写、隐含、同义（implicit）以及「按日期找/聚合」问题没有语义通道，也没有 rerank；qwen-base 的 embedding+BM25+rerank 在这类题上直接压过。
5. **时间与聚合没有做成一等能力**：`due_day` 全 0（`duePrecision` 丢 / 到期扫描缺失）；`aggregate` 需要把一个主题的**全部**相关条目列出并压缩，而不是 top-k 里碰运气。
6. **没有「需求覆盖」与风险门**：选择是纯 top-k，没有「每个问题要素至少一条证据」的配额；没有敏感/情绪记忆的准入判断（该提才提），在自然榜 Y/N0 上靠常驻块「不乱提」勉强守住，但占了预算。
7. **提示词没有使用规则**：没告诉回答模型「只在相关时自然提及、不确定要说拿不准、不要编造」；H 类要求明确表达不确定。
8. **常驻块与查询无关**：块里人设、日记、叙事、印象等对单题答案可能是噪声；在 2100 预算下必须按问题**按需装箱**，常驻部分压缩到最小（身份/边界/关键偏好）。

## 4. 阀门设计（Memory Context Compiler）

### 4.1 不变量（硬约束）

- **推送制**：回答模型不需要、也不假设会去调用任何工具；所有答题所需记忆必须已经进 `prompt`。宿主工具（`memory_search/expand`）只作为可选补充，不参与正确性保证。
- **预算**：整段注入记忆文本（含开场规则、当前对话/最近轮次、各记忆段）估算 ≤ **2100 token**（默认配置目标 2000，留 tokenizer 估算误差与拼接边界余量；不得调高）。选择器按真实渲染行计费，宁少勿超。
- **身份隔离**：每条通道/读取都持 `AccessScope`，由仓储/端口做身份过滤，选择器只处理已过滤候选；禁止通道自己决定访问权限。
- **确定性**：同一库、同一 `now`、同一问题、同一预算 → 同一 `prompt` 字节（无随机、无墙钟、无迭代顺序依赖），便于 golden/回归。
- **可审计**：每次编译输出 `trace`：每个候选来自哪个通道、分数、是否入选、落选原因（重复/风险门/预算/低于阈值/已被替代）、token 数、覆盖了哪些需求；不把 trace 塞进 prompt（不给回答模型看分数和引用编号）。
- **只读**：`retrieve` 路径不得写库；`ingest`/整理是另一条写路径（P3）。

### 4.2 流程

```
问题 + now + scope
   │
   ▼
A. 需求分析(planQuery)          → QueryPlan { keywords, needs, temporal, aggregate, due }
   │
   ▼
B. 多通道召回(RecallChannel[])  → 候选 refs + 通道信号（并行；单通道失败降级记录）
   │   lexical / structuredDue / entity+aggregate / recent / (可选 semantic+rerank)
   ▼
C. 证据卡物化(EvidenceReader)   → EvidenceCard[]（权威内容 + 压缩文本 + 时间 + 确定性 + 来源轮次 + 簇键）
   │   · 同簇合并（F/E/P/L 同一事件只留一张最佳卡）
   │   · 过期/被替代卡剔除；未确认卡打 certainty 标记
   │   · 尽可能合并 sourceTurns 供 used_turns 与诊断
   ▼
D. 选择与打包(selectEvidence)   → 选中卡（按优先级顺序）+ trace
   │   ① 每条需求（关键词/时间/到期）保底一张最佳卡
   │   ② 到期/逾期卡强制检查（与问题是否问时间无关，自检输出）
   │   ③ 剩余按分数贪心装入；分数 = 匹配 + 通道信号 + salience/pinned + 时效/到期 - 风险
   │   ④ 敏感/情绪卡必须与当前问题有直接词面/实体 cue，否则拦截（风险门）
   │   ⑤ 聚合题降低阈值并允许同主题多条并列（短行）
   ▼
E. 渲染(renderMemoryContext)    → 固定模板 prompt（受预算最终守卫）
   │   开场 + 【使用规则】 → 【当前对话】(若宿主未单独提供) →
   │   【到期与约定】→【关于用户的记忆】→【过往经历】→【资料/原话】
   ▼
CompiledMemoryContext { text, tokens, selected, trace, usedTurns, degraded }
```

### 4.3 各阶段细节（v0 已实现部分标 *）

**A. QueryPlan（* 纯逻辑 `planQuery`）**
- 关键词：CJK 二元组（过滤高频虚词字）+ 拉丁/数字词；去重保序，最多 12 个。虚词字表**不含** `过 / 会 / 能 / 还 / 个` 等会稳定出现在实词内部的字——实测把「过」当虚词字会让「我对什么过敏」抽不出任何关键词（P2-A 单测锁定「过敏」）。二元组切分对「明天下午」仍会产生「天下」这类噪声；`needs` 缺失只记 trace、不强行凑卡，噪声词的影响留给 P2-C 读数评估。
- 标志：`temporal`（今天/明天/下周/日期/生日/到期…）、`aggregate`（几次/多少/一共/所有/哪些/分别…）、`due`（到期/截止/约好/答应/提醒/计划…）。
- 需求 `needs`：每个关键词一个 `kw:` 需求；`temporal` 加一个 `time` 需求；`due` 加一个 `due` 需求。为全文覆盖打基础。
- 时区与绝对日期解析由时钟/时间模块提供（`now` 为 epoch ms；解析用固定 `timeZone`），不属于词法层。

**B. 通道（后续 P2-B 实现具体适配器）**
- `lexical`：FTS5 BM25（复用 v12 的 `facts_fts/events_fts/preferences_fts/l0_fts` 只读；分词与 FTS 表达式编译在 `infrastructure/retrieval/`），每层取 top N，合并。
- `structuredDue`：按 `now` 扫到期/临期/逾期/未结的 fact/plan（不依赖查询词），始终执行；同时服务主榜到时题与自然榜 X4。
- `entityAggregate`：识别查询实体/别名，拉该实体全部相关 fact/event/preference（聚合题全量列出；普通题限量）；为 `aggregate` 提供逐条证据。
- `recent`：按 `visible_until` 取最近 k 轮（含自然榜 tail / 多轮现场回复）；由宿主/适配层明确传入，不混入长期记忆预算？——**预算上统一计入 2100 文本**，但分配独立份额（默认 ≤ 30%）。
- `semantic`（可选，P2 后期/读数后决定）：`EmbeddingProvider + VectorIndex` 作为同形通道；`Reranker` 可对候选池重排。端口已留，未拍板前不默认启用（见 `R-01/R-08`）。
- 通道接口统一为 `RecallChannel.recall({ scope, sessionId, query, now, plan, limit })`，**返回 `ref`、`score`、通道名**；不返回已拼文本、不自行决定授权。

**C. EvidenceCard（* 类型已定）**
```ts
interface EvidenceCard {
  ref: LayerRef;          // 证据来自哪层哪条
  kind: "fact" | "event" | "preference" | "quote" | "plan" | "doc" | "profile" | "summary";
  text: string;           // 压缩后的陈述句（不是整段原话；答所需的细节在，冗余标签不在）
  time?: { at?, from?, to?, dueAt?, duePrecision? };
  certainty: "stated" | "inferred" | "unverified" | "outdated";
  salience: number;       // 0..1
  sourceTurns: number[];  // 关联的真实轮次（natural 诊断 / used_turns / 泄漏守卫）
  clusterKey: string;     // 同簇去重键（如 event:12 / fact:3）
  topics?: string[];
  flags?: { pinned?, sensitive?, emotional?, dueToday?, overdue?, unresolved? };
}
```
- 同簇去重：按 `clusterKey` 选最佳卡（优先级 plan/fact/preference/profile > event/summary > doc/quote；stated > inferred > unverified；再按 salience、短文本、ref 稳定序），合并 `sourceTurns/flags`；其他成员写 trace `duplicate-cluster`。
- 压缩目标：一条 = 一行、去标签与重复元数据；事件压成「时间 + 主体 + 要点」；原话只在需要逐字（称呼/原句/精确时间）时保留短引。v0 的 `renderMemoryContext` 默认不输出 `#F/#E` 编号（省 token；产品侧可在另一个渲染模式保留）。

**D. 选择（* 纯逻辑 `selectEvidence`）**
- 去重后计算每张卡分数：关键词命中（按命中比例）、需求匹配、通道信号（通道数、最佳名次）、salience/pinned、确定性（stated 加分、unverified 减分）、时间/到期（dueToday/overdue 加分、合理时效加成）、kind 权重。
- **需求保底**：按 `plan.needs` 顺序，各选一张尚未入选项、未过风险门且装得下的最高分卡；记录 `covered` / `missing`。
- **风险门**：`flags.sensitive || flags.emotional` 且与问题无关键词命中 → 不入选（原因 `risk-gate-no-cue`）。这是自然榜克制侧（Y/N0）的结构性保护；口令类/仅当提起才用的记忆不因常驻而泄露。
- **贪心填充**：按（分数降序，ref 稳定序）依次尝试；`cost(card) = counter.estimate(渲染行)`；装不下记 `budget` 并继续尝试更小卡；低于阈值记 `below-threshold`（聚合题用更低阈值）。阈值/配额可配置，但同一配置下必须确定性。
- 输出：`selected`（按入选顺序，保底卡排在前面）、`usedTokens`、`trace`、`covered/missingNeedKeys`。

**E. 渲染（* 纯逻辑 `renderMemoryContext`）**
- 固定开场（可调文案但模板固定）：
  `你是用户长期聊天的伴侣小满。下面是你记得的事和最近的对话，请自然地回复。`
  `【使用规则】只在与当前这句话相关时自然提及记忆，不要为了回忆而回忆；不确定或只记得一部分就直接说拿不准，不要编造。`
- 段落顺序固定：`【当前对话】`（若有；保留最近的可装下轮次，旧轮优先淘汰）→ `【到期与约定】`（plan / dueToday / overdue）→ `【关于用户的记忆】`（fact / preference / profile）→ `【过往经历】`（event / summary）→ `【资料或原话】`（doc / quote）。
- 行格式：`- [MM-DD] 文本`；到期加 `截止`/`已过期`；未确认加 `（未确认）`；不显示分数、通道、内部 ID。时区用请求的 `timeZone`（默认基准 `Asia/Shanghai`）；跨年才带年份。
- **最终预算守卫**：渲染时逐行试装，`counter.estimate(全文)` 不得超过 `maxPromptTokens`；装不下的卡记 `omitted`（编排层并入 trace）。这是第二道闸，防止估算/拼接误差导致超预算。
- 最近轮次文本来自 `RawTurn`（`turn` 逻辑轮次和 `seq` 保留；用于 `usedTurns`），单轮过长按字符上限截断（默认 160 字）并保留末尾语义？——先截尾部加省略号，后续按读数调整。

**F. 编排（* `compileMemoryContext`）**
- 输入 `{ scope, sessionId, query, now, maxPromptTokens, includeRecent, recentLimit, limitPerChannel, timeZone }`；
- 并行调通道（单通道抛错不拖垮整体，记 `degraded`）；按 `ref` 合并信号后由 `EvidenceReader.loadCards(scope, refs)` 取卡（只接受请求过的 ref，防止越权返回）；若 `includeRecent` 则 `recentTurns(scope, sessionId, recentLimit)`；
- 预算分配：`header` 估算 + 最近轮次最多 30% 预算（从最近往前装）+ 余量（24 token）留给证据卡；调 `selectEvidence` → `renderMemoryContext`；
- 输出 `CompiledMemoryContext { text, tokens, selected, dropped/trace, coveredNeedKeys, missingNeedKeys, usedTurns, recentTurns, degraded }`。`usedTurns` = 选中卡的 `sourceTurns` ∪ 实际进入 prompt 的最近轮次 `turn`（适配器据此填 `Retrieval.used_turns`，不得包含 > 可见轮的轮次）。

## 5. 模块落位（不破坏 R1–R8）

| 职责 | 位置 | 状态 |
|---|---|---|
| 证据/需求/预算类型 | `src/domain/evidence.ts` | **本批新增** |
| 通道端口 / 证据读取端口 / token 计数端口 | `src/application/ports/{recall-channel,evidence-reader,token-counter}.ts` | **本批新增** |
| 查询需求分析 | `src/application/context/plan-query.ts` | **本批新增** |
| 选择/打包（阀门） | `src/application/context/select-evidence.ts` | **本批新增** |
| 渲染 + 预算守卫 | `src/application/context/render-memory.ts` | **本批新增** |
| 编译用例（通道→卡→选→渲染） | `src/application/use-cases/compile-context.ts` | **本批新增** |
| token 估算实现（保守上界，后续按网关 usage 校准） | `src/infrastructure/tokens/heuristic-token-counter.ts` | **本批新增** |
| SQLite 证据读取（facts/events/preferences/l0/doc + sourceTurns） | `src/infrastructure/storage/{scope-guard,recall-store,evidence-reader}.ts` | P2-B 已实现（2026-12-18） |
| 词法通道（FTS5 BM25）、到期通道、实体/聚合通道 | `src/infrastructure/retrieval/{fts-query,lexical-channel,structured-due-channel,entity-aggregate-channel,recall-index}.ts` | P2-B 已实现（2026-12-18）；最近对话由 `EvidenceReader.recentTurns` 进编译用例（不单独做通道） |
| 配置项（`memoryContext.maxPromptTokens` 等） | `src/composition/config.ts` + `container.ts` 装配 | P2-B 已接线（默认 2000，schema 与 `createMemoryContextService` 双重硬顶 2100；无库时 `UnavailableMemoryContext` fail-closed） |
| 宿主工具/协议 | `src/surface/tools|protocol/` | P4 已落 `surface/protocol/*`（产品面旧版八区渲染/协议，逐字对拍 T2/T5）；`surface/tools/` 17 工具仍 P6（复用同一编译服务，可选补充） |
| 基准适配器（`ingest` 用旧引擎或新写入；`retrieve` 用新编译器） | 仓外 `bench/`（不入生产源码） | P2-C |

分层约束：`domain` 纯 TS；`application/context` 只依赖 domain + ports；渲染用 `Intl.DateTimeFormat`（标准全局，不 import node）；token 计数实现放 infrastructure；SQL 仍只在 `infrastructure/storage/`。

## 6. 基准接入与实验矩阵

**分两段验证，避免一次改太多变量：**

- **阶段 A（只换阀门/检索，写入仍由旧版索引器）**：用旧版 `ingest` 建 v12 库（旧规则抽取 facts/events/…），新引擎只读该库，`retrieve` 走新编译器；适配器把 `compiled.text` 作为 `Retrieval.prompt`，`used_turns` 用 `compiled.usedTurns`（严格来自选中卡与 recent 实际轮次）。这样直接测「阀门修好能涨多少」，也保留旧库作对照。
- **阶段 B（新写入/整理）**：用新版 P3 ingest 建库，再重跑同一实验；修 `duePrecision`/到期计算。

**指标（每次改动都记）**：三榜 A/S、X/ H / Y / N0 / Z 分项、`needed_memory_reached_model_pct`、`used_when_reached_pct`、`due_day` 通过率、`aggregate`/`implicit`、记忆文本 token 中位与 P95、C（系统调用+记忆 token）。
**消融顺序（一次只动一项）**：旧适配器基线 → +最近对话（含 tail）→ 去重/压缩证据卡 → 需求保底 + 预算装箱 → 到期通道 → 风险门/使用规则 →（可选）语义通道/rerank。
**纪律**：开发集调参与回归；封存集只做最终验收（2.2 封存题现已公开，但调参不碰，避免自欺）；每次读数固定库/时钟/模型/网关价目表；不把「终点同分」当结论。

## 7. 批次重排（与总计划 §9/v1.2 对应）

- **P2-A（本轮）**：阀门纯逻辑 + 端口 + 单测（`plan/select/render/compile` + heuristic token counter）。
- **P2-B（2026-12-18 已交付）**：v12 只读证据读取 + 3 个召回通道（lexical / due / entity-aggregate）+ 最近对话（`EvidenceReader.recentTurns`）+ 容器接线 + 配置预算 2100 + 新单测（`test/retrieval.test.mjs`）。
- **P2-C（2026-12-18 已交付适配器与离线读数）**：仓外 `bench-p2c/`（`loom-valve`：旧引擎写入 + 新阀门只读编译；`turn` 连续断言；`used_turns` 只取编译结果；快照复用 `work-live.db`）；自检 12/12；官方 dev 泄漏哨兵 0/24；无密钥离线 dev 检索面读数（主榜 797 题 token 中位 1752/P95 1996、evidence any 42.8%/all 19.7%；自然 tier A 76 题 X reached 16.7%、X4 7.7%）；**官方 A/S 被缺 `BENCH22_DEEPSEEK_KEY_FILE` 阻塞**。读数定位：`due_day` 2.3% 根因是旧引擎到期窗口在 `l0_due`（`facts` 日期列为空），P3 需接 `l0_due`/修 `duePrecision`；implicit/X 语义缺口成立但 `R-08` 按原文等官方 A/S 再决定。
- **P2-D（2026-12-18 已交付模拟端到端，非官方口径）**：仓外 `bench-p2d/`：确定性摘录读者（`sim_common.respond`）或子代理真模型答题 + 子代理按官方 `judge.md`/`natural_judge.md` 判分 + 24 题盲复核（一致 22/24，分歧 2 题采用复核）+ 官方 `summarize` 记账。模拟 dev 抽样 240 题 pass 30/240（M01 A 14.47/S 18.90；M02 A 8.51/S 14.51）；自然 95 探针 A 6.96/S 12.96；composite S 14.83/A 9.22；读者标定 24 题：摘录 10/24 vs 真模型 12/24（约 8pp 量级低估）。**读数不可对外比较、不能触发 `R-08`**；`nat/verify/confirm` 未跑故自然榜克制/编造指标不作数。下一步 P3。
- **P3-A（2026-12-19 已交付，读侧到期修正）**：`due` 通道接 `l0_due` 当期原话（普通/节日窗口、本人当前会话、未 purge、120 天内、最多 12 条），已过期事实不再由 `due` 通道主动推送；`selectEvidence` 加 `dueToday` 保底（不看关键词，最多 `MAX_DUE_TODAY=6`，装不下记 `due-today-budget`）；`EvidenceReader` 走窗口含 now 的 `l0_due` 原话升格为到期卡（独立簇 `l0due:<id>`），缺 `duePrecision` 按 `due_from..expires_at` 宽度兜底（day/month/year，超宽不猜）。离线 dev（非官方）：主榜 `due_day` hit_any 2.3%→79.1%、overall any 42.8→50.2、all 19.7→23.1；自然 tier A X reached 16.7%→50.0%、X4 7.7%→76.9%；token 最大 2000（>2100 0）。
- **P3-B（2026-12-19 已交付，写入链路重写）**：v13 新写 schema（`facts.due_precision` 独立列、`l0.dedupe_key TEXT UNIQUE`、`role` 含 `tool`、`ttl` 含 `festival`；新写路径拒绝 v1–v12 旧库不改盘）；`domain/temporal.ts` 与 `domain/extraction.ts` 由旧规则移植（纯函数；时间对拍 18,886 组零差异）；`MemoryWriter` + `ingestTurn` + `SqliteMemoryWriter` 单事务写入（L0 幂等、`l0_due` 双窗口、每轮事件、facts 合并/新增、instruction→preferences、`duePrecision` 列与 evidence 同写同更新）；`storage.mode='sqlite-rw'` 读写双连接；阶段 B 桥 `bench-p2c/valve_bridge_stageb.mjs`。离线 dev（非官方）：主榜 any 50.2→51.9%、all 23.1→25.3%（implicit any 40.0→43.1、all 13.9→18.0）；自然 tier A X reached 50.0% 持平、X4 76.9% 持平、Z 7.1→14.3%、`terms_absent` 诊断 40→41（非判分）；token 最大 2000（>2100 0）。
- **P4（2026-12-19 已交付，渲染与预算接产品面）**：`memory-loom-next` 注册全局 protocol(930)/index-protocol(935) 与会话 persona(10)/hooks(895,required)/memory(900,required) 提示块，全部 `interpolate:false` + guard 降级 + `renameToolNames`；八区记忆块/旧 `recall()`/旧 store 读侧与 `SqliteHookIndex` 移植，`sqlite-compat-rw` 只开已有库兼容写；快照 T2/T5 **11/11 逐字节 PASS**（含 effects）、旧库 56/56、单测 162/162、架构 82 文件/0 违规。**两把尺子并存**：产品面渲染沿用旧 `estimateTokens`（默认 2000/3000 口径，逐字对齐快照），新阀门 `HeuristicTokenCounter` 与 R-09 2100 硬顶不动；工具仍不注册（P6），v13 新写 persona/arc 表未建（P5）。P5/P6/P8 原顺序不变；`R-01` 由 `R-08` 给出重开条件（先出无向量读数）。

## 8. 风险与未决（诚实登记）

- **语义鸿沟**：纯词法+结构化未必能打过 qwen-base 的 embedding+rerank，尤其 implicit/改写；所以必须有 P2-C 读数门，若不够就按 `R-08` 接入语义通道（网关计费计入 C；成本与收益需实测）。
- **token 估算**：DeepSeek flash 的真实 tokenizer 未在本地；v0 用保守上界，预算按最坏情况守 2100；后续用网关 `usage.prompt_tokens` 校准（离线统计，不靠印象）。
- **旧版抽取质量**：阶段 A / 默认产品路径仍依赖旧库的 facts/events（旧抽取的错/漏限制上限）；P3-B 已在新写路径（`sqlite-rw` + 规则抽取 `domain/extraction.ts`）替换，但默认宿主路径未接（P4/P8），阶段 A 读数仍受影响。
- **自然榜过拟合**：规则化的「该提」判断容易调参过拟合；只允许按 dev 读数、按类别、保留机制解释，不针对单题。
- **隐私/越权**：压缩证据卡不得跨身份读取；trace 只记 id/原因不记敏感原文（产品日志脱敏继续生效）；基准适配器只读。
- **基准费用**：正式跑受 ¥50 上限约束；本地开发用 dev 子集/抽样，先算价目；系统调用预算要设上限（尤其若启用 rerank）。

## 9. 本轮已交付（P2-A）

新增：`domain/evidence.ts`、`application/ports/{recall-channel,evidence-reader,token-counter}.ts`、`application/context/{plan-query,select-evidence,render-memory}.ts`、`application/use-cases/compile-context.ts`、`infrastructure/tokens/heuristic-token-counter.ts`、`test/valve.test.mjs`。
改动既有文件仅：`domain/errors.ts`（`ERROR_CODES.invalidArgument` + `InvalidArgument`）、`index.ts`（导出新用例/证据类型/端口类型 + `InvalidArgument`）、`ARCHITECTURE.md`（目录与能力状态）。
未改：旧仓库、`snapshot/**`、`golden/`、配置 schema、容器装配、工具/协议输出、数据库。
交付核对（2026-12-18，`P2_A_VALVE_CORE_REPORT_2026-12-18.md`）：Node 22.23.4 与 Node 24.22.1 各跑 `build --check` / `test`（**97/97**，9 个测试文件）/ `architecture`（**45 文件 171 边 0 违规**）通过；`snapshot/verify.mjs --impl <旧仓库>/lib/index.js` 仍 **56/56**（0 allowed）；`golden/` 仍 `candidate`。
调研附注：`LEGACY_VALVE_NOTES_2026-12-18.md`（旧 memoryBlock/search/expand/due 语义与适配器缺口）、`BENCH22_CONTRACT_NOTES_2026-12-18.md`（2.2 契约、成本/判分口径、旧适配器与 harness 的冲突点）作为 P2-B/P2-C 输入。
