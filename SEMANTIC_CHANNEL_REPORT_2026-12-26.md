# 语义向量补召回通道（bge-small-zh-v1.5）· 2026-12-26

> 依据：负责人指令「**好的，加一条语义向量的链路，语义向量模型，就用：bge-small-zh-v1.5 是 4 层 BERT、词表仅 21128、512 维、512 token，FP32 才 95.8MB，量化 ONNX 版约 24MB**」；延续「不调真实模型 API（离线/本地推理）」「不改旧仓库 / `snapshot/**` / `golden/**`」「不调高 token 上限（默认 2000、硬顶 2100）」「每次做完记得上传 git」。
> 状态：**已实现并通过构建/单测/架构/快照校验；2.2 dev 离线检索面全量 797 题（`embedding.mode=local`，默认参数）any 51.9%→58.1%、all 25.3%→28.8%、tokens 中位/P95 1968/1998、leak 0、degraded 0；新包 `dsh-memory-loom-0.3.2.tgz`。**
> 边界：本链路只接阀门 `memoryContext.compile`，且产品默认 `embedding.mode="off"`（0.3.1 行为/单测/快照逐字节不变），需显式配置 `mode:"local"` 才启用；不调任何云端模型/API；714 端到端本轮未重跑（生产路径 `promptSurface.memoryText → recallProductMemory` 不经阀门）。

---

## 0. 结果总表（2.2 dev 离线检索面，主榜 797 题 / 分母 628 有答案键证据）

基线：`bench-p2c/out/valve-probe-base`（0.3.1，`embedding.mode=off`）；语义：`bench-p2c/out/sem-full-01`（`--semantic`，`embedding.mode=local` 默认参数）；逐行对比：`bench-p2c/out/sem-full-01/diff-vs-base.json`（脚本 `bench-p2c/sem_diff.mjs`）。

| 指标 | 基线 0.3.1 | 语义 0.3.2 | 变化 |
|---|---|---|---|
| any（金证据进入 used_turns） | 51.9%（326/628） | **58.1%（365/628）** | **+6.2pp / 净 +39 行**（新增 42、丢失 3） |
| all | 25.3%（159/628） | **28.8%（181/628）** | **+3.5pp / 净 +22 行**（新增 24、丢失 2） |
| tokens 中位 / P95 / max | 1967 / 1999 / 2000 | **1968 / 1998 / 2000** | +1 / −1 / 0（全部 ≤2000，≤2100 硬顶） |
| tokens 均值 | 1803.1 | 1823.2 | +20.1（逐行 delta：升 397 / 降 234 / 平 166，p95 +129、max +300、min −145） |
| leak_items | 0 | **0 / 797** | 持平 |
| degraded_items | 0 | **0 / 797** | 持平 |
| 语料/编译耗时 | 385.7s（797 题总） | 1243.7s（3.2×） | compile_ms：mean 915.6 / median 764 / p95 1970 / max 4992（M01 mean 618.8、M02 mean 1231.6；含各 persona 首次语料嵌入） |

- **收益归因**：42 个新增 any 行**全部**有 `semantic` 通道卡片进入 `selected`（`semantic_selected > 0`）；语义选中共涉及 763/797 行、合计 3033 张卡（均值 3.8/行、最多 8），`trace` 中带 `semantic` 的条目 6384（8–9/行，来自 `maxHits=8`）。
- **分 persona**：M01 有证据 305 题 any 61.0→71.1%（31 增 / 0 丢）、all 29.8→36.1%；M02 有证据 323 题 any 43.3→45.8%（11 增 / 3 丢）、all 21.1→22.0%。
- **分题型**（any 基线→语义；新增/丢失行数）：

| 题型 | n（有证据） | any 基线→语义 | gained/lost |
|---|---|---|---|
| implicit | 295 | 43.1% → **50.0%** | +22 / −1 |
| regular | 106 | 52.8% → **64.2%** | +12 / −0 |
| premise_twin | 56 | 92.9% → 92.9%（all 58.9→62.5%） | +0 / −0 |
| due_day | 43 | 79.1% → 79.1% | +0 / −0 |
| no_due_control | 43 | 14.0% → 14.0% | +0 / −0 |
| date_key | 27 | 70.4% → **77.8%** | +3 / −1 |
| aggregate | 24 | 58.3% → 58.3%（gained 1 / lost 1 抵消） | +1 / −1 |
| time_twin | 14 | 50.0% → **57.1%** | +1 / −0 |
| condition_control | 10 | 40.0% → **54.5%**（all 27.3→36.4%） | +2 / −0 |
| condition_twin | 10 | 70.0% → **80.0%**（all 10.0→30.0%） | +1 / −0 |
| legacy（无证据键） | 0/165 | — | — |

- **确定性**：同参数两次 `--semantic --personas M01 --limit 24`（`bench-p2c/out/sem-det-1` vs `sem-det-2`）输出 `main-dev-retrieval.jsonl` 去除 `compile_ms` 后逐字节相同、`summary.json`（除时间）相同；单测中同一请求两次 `compile` 的 `text/selected/trace` 相等。
- **负向样本（4 行，均与预算/替换竞争有关，见 §2.4）**：any 丢失 3 行（`M02-G189/b`、`M02-G152/h`、`M02-F16/b`，均在 M02）；all 丢失 2 行（`M02-G189/b` + `M01-G148/a`，后者 any 仍命中）。净收益 42 增 / 3 丢，非零负向但方向为正且量级小（0.5% 有证据题）。

---

## 1. 实现

### 1.1 新增/修改文件（`_pkg-build/p0a1/next-src-6d11c44`）

| 文件 | 内容 |
|---|---|
| `src/infrastructure/embedding/bert-tokenizer.ts`（新） | 自写 BERT WordPiece 分词器（只读模型目录 `tokenizer.json`）：清控制符、空白折叠、CJK 两侧加空格、ASCII/Unicode 标点切分、`##` 续片最长前缀、`max_input_chars_per_word=100`、`[UNK]/[CLS]/[SEP]/[PAD]`、`maxLength=512` 截断保留 `[CLS]+前 510+[SEP]` |
| `src/infrastructure/embedding/local-bge.ts`（新） | `LocalBgeEmbedding`（`EmbeddingProvider`）：`id="local:bge-small-zh-v1.5@512"`、`dim=512`；懒加载；校验 `config.json.hidden_size=512`；变量说明符动态 `import("onnxruntime-node")`（可选依赖，缺失→`Unavailable`）；`last_hidden_state` 取 `[CLS]` 池化 + L2 归一化；按 token 长度排序后分批（减少 padding）并按原索引回填；拒绝非有限/零向量；`Aborted`/`InvalidArgument` 语义；`maxSeqLength 2..512`、`batchSize 1..256` |
| `src/infrastructure/retrieval/semantic-index.ts`（新） | `SemanticIndex` 端口（`search(scope, sessionId, query, limit) → SemanticHit{ref, similarity}[]`）；授权/语料枚举留在存储实现 |
| `src/infrastructure/retrieval/semantic-channel.ts`（新） | `SemanticChannel`（`name="semantic"`）：`maxHits(1..40)`、`minSimilarity(0..1)`、`strengthWeight(0..1)`；调索引 top-`min(limit,maxHits)`，过滤 `similarity<minSimilarity` 与 NaN、按 ref 去重、按相似度降序+ref 键升序，返回 `{ref, score}`（不返文本） |
| `src/infrastructure/storage/sqlite-semantic-index.ts`（新） | `SqliteSemanticIndex`：仅接受只读连接（构造器校验，否则 `DataCorruption`）；语料=身份级 `facts(status active/disputed, isolated=0, text)` → `events(status=active, summary 否则 title)` → `preferences(active=1)`（按 id 排序，`maxDocs` 截断）；每次 search 重读语料、进程内 `Map` 向量缓存（`owner\0layer:id` + FNV-1a+长度判变化，仅新增/变化行增量嵌入，清理已删行）；查询侧 `queryPrefix+query`（LRU 128）；余弦点积 top-k（相似度降序+ref 键升序）；不写库、不索引 `l0`；越权 `Unauthorized`、嵌入异常 `Unavailable` |
| `src/application/ports/recall-channel.ts` | `RecallChannel` 增可选 `readonly strengthWeight?: number`（缺省 1） |
| `src/application/use-cases/compile-context.ts` | `ChannelOutcome` 增 `weight`；`channelStrengthWeight`（非有限→1，≤0→0，≥1→1）；合并信号强度 `(1 - index/total) * weight`（只缩放本通道，跨通道仍取最大、累加通道名）；通道异常仍只降级记 `channel:<name>:<code>`，`Unauthorized` 原样抛 |
| `src/composition/config.ts` | `embedding`：`mode: off|local`（默认 **off**）、`modelDir:""`、`modelId:"local:bge-small-zh-v1.5@512"`、`queryPrefix:"为这个句子生成表示以用于检索相关文章："`、`maxHits:8`、`minSimilarity:0.4`、`strengthWeight:0.6`、`maxDocs:20000`、`batchSize:32`、`threads:4` |
| `src/composition/container.ts` | `embedding.mode="local"` 时构造 `LocalBgeEmbedding`（或 `overrides.embedding`）、`SqliteSemanticIndex`（只读连接+当前 schema）、`SemanticChannel` 并追加为第 4 个通道；`services.embedding` 取该嵌入（否则 `UnconfiguredEmbedding("embedding.mode=off")`） |
| `package.json` | `version 0.3.1 → 0.3.2`；`files` 增 `models`；`optionalDependencies: {"onnxruntime-node":"^1.22.0"}` |
| `models/bge-small-zh-v1.5/`（新，随包） | `model_quantized.onnx` 24,010,842 B（sha256 `15b717c3…cd19bcc`）、`tokenizer.json` 439,125 B（`48cea5d4…e26`）、`config.json` 716 B（`d4193ead…42f`）；来源 `dsh-memory-loom-work/12-A桶抽样/语义探针-bge/model`（此前实测的同一 bge-small-zh-v1.5 q8） |
| `test/semantic.test.mjs`（新） | 11 用例（分词器/语义通道/权重缩放/降级/模型缺失 fail-closed/只读契约/配置默认 off/容器装配/假嵌入端到端） |
| `bench-p2c/valve_probe.mjs` | 增 `--semantic`、`--sem-k/--sem-min/--sem-weight/--sem-maxdocs`、`--ids`（定向复跑）；行增 `compile_ms`、`semantic_selected`、`semantic_selected_refs`、`semantic_trace` |
| `bench-p2c/sem_diff.mjs`（新） | 基线 vs 语义逐行对比（gained/lost、tokens delta、语义选中、耗时） |

### 1.2 链路位置与失败语义

- 阀门流程不变：`planQuery` → 并行 `RecallChannel[]`（`lexical/due/entity` + 可选 `semantic`）→ 通道内排序归一强度 × `strengthWeight` → 按 ref 合并取最大强度/累加通道名 → `EvidenceReader.loadCards` → `selectEvidence`（去重/outdated/风险门/dueToday/need 保底/贪心/2a 证书+2b 替换/2c 写回）→ 渲染 → 预算守卫（默认 2000/硬顶 2100）。
- 语义候选必须经阀门打分、need 覆盖与预算装箱才可能进入提示词；语义通道本身**不做最终裁决**。
- 失败：模型缺失/ORT 缺失/输出异常 → 抛 `Unavailable`；`compileMemoryContext` 捕获为 `degraded: "channel:semantic:unavailable"`，其它通道照常；越权由 `authorizeSessionScope` 抛 `Unauthorized`，原样抛出（fail closed）。
- 模型/词表/推理全本地，不发起任何网络请求；向量只在进程内存派生缓存，不写数据库（`G-02` 只读契约不变）。

---

## 2. 读数与负向样本解剖

### 2.1 全量运行配置

- 探针：`node bench-p2c/valve_probe.mjs --semantic --out bench-p2c/out/sem-full-01 --tmp _pkg-build/valve-probe-tmp-sem`（默认 `maxHits=8, minSimilarity=0.4, strengthWeight=0.6, maxDocs=20000, batchSize=32, threads=4, queryPrefix=中文检索指令`；模型 `models/bge-small-zh-v1.5/model_quantized.onnx`）。
- 797 行 = 797/797（M01 411 + M02 386）；with_evidence 628；elapsed 1243.7s。

### 2.2 token 与预算

- 全量 797 行 tokens 中位 1968 / P95 1998 / max 2000，>2100 为 0；均值 1803.1→1823.2；逐行 delta 中位 0、p95 +129、max +300、min −145。
- 语义卡按阀门评分/need/预算进入，未突破默认 2000 或硬顶 2100；`due_day`/`aggregate` 等题型 token 中位变化 ±几 token（见 summary by_probe_type）。

### 2.3 耗时（CPU 本地推理，不含任何远程模型）

- 全量 797 题总耗时 385.7s→1243.7s（3.2×）：主要来自每个新容器首次编译时把当前语料（M01 约千级、M02 万级行）分批嵌入并缓存，之后每问只嵌入查询 + 向量扫描；`compile_ms` mean 915.6 / median 764 / p95 1970 / max 4992（M01 mean 618.8、M02 1231.6）。
- 语义向量缓存是**进程内**的：进程重启后的首个问题会重新嵌入当前语料（本探针对每个 persona 新建容器/库，故两次首问成本计入各 persona 首个问题）。未做持久化向量表（`R-04` 选 A：纯 JS 余弦 + 内存派生缓存，不写库）。

### 2.4 负向样本（4 行）逐行原因

用 `--ids <4 行> --trace` 复跑基线与语义（`bench-p2c/out/sem-neg-base`、`sem-neg-sem`）核对：

| 行 | 影响 | 机制（trace 实证） |
|---|---|---|
| `M02-G189/b` | any & all 丢失（gold turn 1715） | 基线 `event:1715`（96 tok，lexical，score 0.4244）入选；语义下 4 张语义卡入选（`fact:352` rank、`fact:91` rank、`event:1634`/`fact:594` admission-replace，合计 130 tok）耗掉预算，`event:1715` 变 `dropped budget` |
| `M02-G152/h` | any 丢失（gold turn 3262） | 语义卡 `event:1`（112 tok，score 0.2022，仅 semantic）填补 `need:kw:日历` 并占预算；基线证据 `event:3262`（51 tok，score 0.5479，lexical,entity,semantic）变 `dropped budget` |
| `M02-F16/b` | any 丢失（gold turn 2323） | 基线 `event:2323`（60 tok）经 `need:kw:修东` 入选；语义卡 `fact:3519`（75 tok，`need:kw:几回`）与 `fact:1584`（39 tok，语义，score 0.2793 > 0.2493，覆盖 `need:kw:修东`）占位，`event:2323` 变 `dropped budget` |
| `M01-G148/a` | all 丢失（any 仍命中：gold 2403/2406 → 仅 2406） | 语义带出 `event:2159`（need:kw:小赵），继而语义卡 `fact:230`（turns [2159]）在 2b 受约束替换中替换了基线证据 `fact:259`（turns [2403]，score 0.5582→候选 0.0521，但义务严格超集 `need:kw:小赵`+`need:time`）；2403 随之丢失 |

- 共同点：**语义候选是有效补召回（大量新增命中），但在少数 M02 长上下文/大候选池题上与既有证据争预算或触发替换链**；M01 全量仅 1 行 all-only 损失、0 行 any 损失。
- **调参实验（否决）**：在 46 行子集（42 个新增行 + 4 个负向/受影响行，`bench-p2c/out/sem-subset-ids.txt`）上试 `strengthWeight=0.4` 与 `0.3`：
  - `0.4`：any 36/46（相对默认 43/46）：**负向恢复 0/3、新增丢失 7 行**（`M01-G185/d`、`M01-G175/i`、`M01-G152/b`、`M01-G158/d`、`M01-G139/e`、`M02-G195/i`、`M02-G194/b`）。
  - `0.3`：any 31/46：负向恢复 1（`M02-F16/b`）、丢失 13 个新增命中。
  - 结论：降低 `strengthWeight` 无法消除预算/替换竞争（负向卡仍被 need/替换选中），却显著损失收益；**保持默认 `strengthWeight=0.6`、`minSimilarity=0.4`、`maxHits=8`**。`0.4/0.3` 变体产物在 `bench-p2c/out/sem-subset-w04`、`sem-subset-w03`（仅调试留档，不进包）。

---

## 3. 校验

| 项 | 结果 |
|---|---|
| `node tools/build.mjs` | ✓ 构建完成：**324 文件**（162 `.ts` → 162 `.js` + 162 `.d.ts`） |
| `node tools/build.mjs --check` | ✓ 类型检查通过（未写产物） |
| `node tools/test.mjs` | **355/355**（29 文件；原 344 + 新增 11 语义用例），Node 22 |
| `node tools/architecture.mjs` | **162 文件 / 647 依赖边 / 0 违规** |
| `node ../snapshot/verify.mjs --impl tools/snapshot-adapter-p6.mjs` | **pass=56 allowed=0 fail=0**（含 `search-sequences.json` 11 例） |
| 默认 `embedding.mode="off"` | `UnconfiguredEmbedding("embedding.mode=off")`；既有 344 用例、快照、产品面路径无回归（新增配置默认逐键断言 off） |
| 单测覆盖 | 分词器（CJK 逐字/空白控制符/标点/小写/`##` 续片/`[UNK]`/截断）、语义通道阈值/去重/排序/上限/非法参数/`Unavailable` 上抛、`strengthWeight` 缩放（缺省 1/0.5/0/夹 0..1/NaN 回退）、通道降级 `channel:semantic:unavailable` 与 `Unauthorized` 透传、`LocalBgeEmbedding` 缺模型 fail-closed 与参数校验、`SqliteSemanticIndex` 只读契约、配置默认/非法值、容器 off/local 装配、假嵌入端到端（semantic 进入 selected、确定性、越权） |

说明：本轮未重跑 714 端到端——语义通道只接阀门 `memoryContext.compile` 且默认 off，714 生产路径 `promptSurface.memoryText → recallProductMemory` 不经过阀门，上轮 694/714 持平结论与 714 产物不受影响；本轮亦未调用任何真实模型 API（bge 推理为本地 onnxruntime）。

---

## 4. 包与交付

- 新包：`C:/Users/shaoz/Desktop/re-loom/dsh-memory-loom-0.3.2.tgz`（**332 文件**，16,628,724 字节，sha256 `321293f899257eacefa9d45939001107478fe23d1851f9a5a50fbe6eb02b54f2`）；包内含 `dist/` 324 + `models/bge-small-zh-v1.5/` 3 + 文档/配置/package 5；体积主要来自模型（q8 ONNX 24.0MB，压缩后 tgz 16.6MB）。
- 原 `0.3.0` / `0.3.1` tgz 保留；`BUILD_VERSION` 仍 `0.2.79`（快照兼容标识不变）。
- `package.json`：`optionalDependencies.onnxruntime-node ^1.22.0`（不装也不阻塞默认 off 路径；`mode:"local"` 才需要）。包内 `models/**` 随包分发；本机工作树用 `node_modules/onnxruntime-node` junction 指向实验目录（gitignore，不入包）。
- 归档到 `lingou-shao/my-misc-reloom`：本报告、`SEMANTIC_CHANNEL_FILES_2026-12-26.sha256`、更新后的 `REFACTOR_MASTER_PLAN_2026-12-17.md` / `DECISION_REGISTER_2026-12-17.md` / `bench-p2c/README.md` / `bench-p2c/valve_probe.mjs` / `bench-p2c/sem_diff.mjs`、语义探针摘要与逐行对比（`bench-p2c/out/sem-full-01/{summary.json,diff-vs-base.json}`、`bench-p2c/out/sem-neg-*` 摘要）、新包 `dsh-memory-loom-0.3.2.tgz`、`.workbuddy/memory/2026-12-26.md`。

## 5. 已知局限与后续可选项

1. 默认 `embedding.mode="off"`：若要让宿主默认启用，把配置默认改为 `local` 并更新既有依赖默认编译结果的测试/快照；本轮按「保持 0.3.1 默认行为不变」交付，语义收益需宿主配置 `embedding: { mode: "local" }`（或探针 `--semantic`）启用。
2. 语义通道只接阀门 `memoryContext.compile`；产品面提示块（`recallProductMemory`）未接语义（714 端到端路径不变）。
3. 负向 4 行（见 §2.4）源于预算/2b 替换竞争；`strengthWeight` 调低已实测否决（收益损失远大于恢复）。后续若继续优化，可考虑对语义候选设选择上限/与 need 覆盖解耦，或调整替换链只允许更高分候选，但需另立实验并重跑全量。
4. 无语义向量持久化表：进程重启后需重新嵌入语料（首次编译延迟）；`R-04` 仍选 A（纯 JS 余弦+内存派生缓存，不写库）。
5. 仍需 `onnxruntime-node` 本机可用才能启用 `local`；未装时该通道 `Unavailable` 降级但其它通道正常。
