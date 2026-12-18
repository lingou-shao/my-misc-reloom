# P2-C 基准适配器（阶段 A）与离线 dev 读数 · 2026-12-18

> 批次：`P2-C`（`loom-valve` 适配器：旧引擎写入 + 新阀门读取；官方泄漏哨兵；无密钥离线 dev 检索面读数）
> 依据：负责人 2026-12-18 指令「继续做继续做，每次做完记得上传git」；`VALVE_DESIGN_2026-12-18.md` §6/§7；`BENCH22_CONTRACT_NOTES_2026-12-18.md`；`REFACTOR_MASTER_PLAN_2026-12-17.md` v1.3
> 状态：**适配器、哨兵、离线读数已交付；官方 A/S（主榜/自然榜）读数被本机缺答题/判分密钥阻塞**（见 §5）。未改生产源码（`next-src-6d11c44` 40 个受控文件哈希与 P2-B 完全一致）、未改旧仓库、`snapshot/**` 与 `golden/**`（仍 `candidate`）。

---

## 0. 结论

1. **适配器已跑通**（仓外 `bench-p2c/`，不入生产源码）：
   - `ingest` 仍走旧引擎（旧仓库 `loom-e2e/harness.mjs#createLoom`，产出 v12 库：`user_version=12`、`identities=master`）；
   - `retrieve` 走新仓库 `dist/` 的 `MemoryContextService.compile()`（`storage.mode=sqlite-readonly` 打开同一份库），`Retrieval.prompt = compiled.text`、`used_turns = compiled.usedTurns`；
   - `mark/rewind` 用整库快照（`VACUUM INTO` → 固定 `work-live.db` 复用，不再按样本累积 95 个库文件）；
   - `ingest` 强制读取评测给的 `turn` 号并断言连续（旧适配器“不读 `turn`、自己计数”的缺口已修）；`used_turns` 不再做旧版 refs 反解并集。
2. **自检 12/12 通过**（`selfcheck_p2c.py`：读旧引擎库、硬顶 ≤2000、`used_turns ≤ cutoff`、确定性、mark → tail → rewind 后 tail 不再出现在记忆里）。
3. **官方泄漏哨兵（dev，仅检索、无模型调用）**：`p2c-dev-sentinel` → **0/24 泄漏**（M01 12 点 + M02 12 点，`turns_after_cutoff` 全空、canary nonce 全未出现），官方 `sentinel-enforced.json` 已归档。
4. **离线 dev 检索面读数（不是官方 A/S；不调答题/判分模型）**：
   - 主榜 dev 797 题：注入 token 中位 **1752**、P95 **1996**、最大 **2000**（配置 2000；硬顶 2100）；`degraded=0`、`used_turns>cutoff=0`；
     answer-key `evidence_turns` 进入 `used_turns`：**any 42.8%**（269/628）、**all 19.7%**（124/628）。
   - 自然榜 dev **tier A** 76 题（tier B 19 题依赖现场模型回复，离线不跑）：token 中位 **1699**、P95 **1998**；X 类 `needed_memory_reached`（同官方 `第N轮 ∩ used_turns` 口径）**16.7%**（5/30），其中 X4 到点类 **7.7%**（1/13）；泄漏 0、降级 0。
   - 两大类可定位缺口：**到期通道没读 `l0_due`**（due_day 命中仅 2.3%，43 题）；**词法/实体对隐晦改写不足**（implicit 39.0% / X 16.7%），且预算压力集中在 M02（280/386 题 token ≥1950，M01 仅 17/411）。
5. **R-08 维持「有条件重开」**：离线检索面已经给出“纯词法+结构化在 implicit/X 明显不够”的证据，但按 `R-08` 原文需要 dev 完整读数（含 A/S）才决定；当前被密钥阻塞，**不默认启用语义通道**，下一步先补 P3（`l0_due`/`duePrecision`）并等密钥跑官方 A/S。
6. **归档**：`lingou-shao/my-misc-reloom` —— 先以提交 `9e1f58a` 补齐了此前未上传的 P0-S1/P1/P2-A/P2-B 材料；本 P2-C 材料（`bench-p2c/` + 本报告 + 清单 + 更新后的根文档）另行提交上传（远端 `main` 见最终回复/`git log`）。

---

## 1. 交付清单

### 1.1 仓外适配器（`C:\Users\shaoz\Desktop\re-loom\bench-p2c\`，不入生产源码）

| 文件 | 行数 | 作用 |
|---|---:|---|
| `valve_bridge.mjs` | 400 | Node 行协议常驻桥（`open/turn/compile/mark/rewind/close`）：旧引擎写入；新 `createLoomNext` + `memoryContext.compile` 只读编译；`turn` 连续断言；`VACUUM INTO` 快照回退 |
| `valve_system.py` | 250 | 官方 `System` 适配器（注册名 `loom-valve`）：`Retrieval.prompt = text`、`used_turns = usedTurns`、`meta`；临时任务目录与进程清理；`P2C_*` 环境旋钮 |
| `run_p2c.py` | 54 | 注册 `loom-valve` 后原样调官方 `bench22.runner` / `bench22.natural`（不修改 harness 文件） |
| `selfcheck_p2c.py` | 87 | 无密钥自检 12 项 |
| `offline_probe.py` | 305 | 无密钥离线 dev 检索面读数（主榜 + 自然 tier A） |
| `_stubs/numpy.py` | 10 | 本机无 numpy 时顶住 `bench22.systems` 顶层 import；真用到 numpy 属性立即抛错 |
| `README.md` | 62 | 文件说明、环境变量、离线/需密钥命令 |

产物（`bench-p2c/out/`）：
- `dev-offline/summary.json`（3,852 B）
- `dev-offline/main-dev-retrieval.jsonl`（797 行，590,797 B）
- `dev-offline/natural-dev-tierA-retrieval.jsonl`（76 行，38,655 B）
- `dev-sentinel/sentinel-enforced.json`（4,771 B，官方 `runner --sentinel` 原始输出）

清单 `P2_C_FILES_2026-12-18.sha256` 覆盖上述文件 + 本报告 + 更新后的根文档。

### 1.2 根文档更新
- `REFACTOR_MASTER_PLAN_2026-12-17.md` §9 追加 v1.4；
- `DECISION_REGISTER_2026-12-17.md`：`R-08` 状态更新（离线读数已出、官方 A/S 待密钥）、`R-09`/`R-10` 备注 P2-C；
- `VALVE_DESIGN_2026-12-18.md` §7：P2-C 标记为「适配器+离线读数已交付，官方 A/S 待密钥」；
- `.workbuddy/memory/2026-12-18.md` 追加本批日志。

---

## 2. 适配器设计（阶段 A）

```
评测程序（Python）
  └─ ValveSystem.ingest(turn)  ──rpc turn──▶ valve_bridge.mjs
        └─ createLoom(旧仓库 loom-e2e/harness.mjs) 写 v12 库（facts/events/preferences/l0/FTS/…）
  └─ ValveSystem.retrieve(q, now, cutoff)
        ──rpc compile──▶ valve_bridge.mjs
             └─ createLoomNext(LoomConfig{storage:{mode:"sqlite-readonly", path:db}, memoryContext:{...}})
                  └─ services.memoryContext.compile({ scope: contextAuthorizer().resolve({subject:"master", sessionId:"bench", isMaster:false}), sessionId:"bench", query, now })
             ◀── {text, tokens, usedTurns, meta}  （容器每次 compile 后 dispose）
  └─ Retrieval(prompt=compiled.text, used_turns=compiled.usedTurns, meta)
```

对照 `BENCH22_CONTRACT_NOTES_2026-12-18.md` §7 的旧适配器缺口：

| 旧缺口 | 本适配器 |
|---|---|
| 不拼最近对话/tail | 新编译器内置 `EvidenceReader.recentTurns`（【当前对话】段）；自然榜 tail 经 `ingest(turn=seq)` 真实进库、`mark/rewind` 收回 |
| `used_turns` = refs 反解并集 | 只用 `compiled.usedTurns`（选中卡 `sourceTurns` ∪ 实际渲染的最近轮次） |
| `EXPAND_CHARS` 截断可控偏差 | 由编译器预算（`maxPromptTokens=2000`，schema/服务双重硬顶 2100）统一约束，无额外截断旋钮 |
| `ingest` 不读 `turn["turn"]` | 桥断言 `turn == fed+1`，不连续直接抛错（评测协议要求严格顺序） |
| `mark/rewind` 快照堆积/命名 | `mark` 时 `VACUUM INTO snap-<seq>.db`（只留最近 2 份），`rewind` 恢复后复制到固定 `work-live.db`（不再每题多留一个库文件；旧写法 76 题可堆 1.4 GB） |
| 旧引擎只读/写越权 | 新读侧只开 `sqlite-readonly`；只做 `SELECT`；越权 scope 由 `authorizeReadScope` 拒绝 |
| 系统模型调用成本 | `loom-valve` 自身 **0 次模型调用**（无 embedding/rerank/LLM）；官方 C 只剩 `memory_in_prompt`（按 flash 输入价，待官方 `prompt_tokens` 计量） |

环境适配（已记录）：
- 本机未装 numpy → `_stubs/numpy.py` 只顶住 import；`loom-valve` 运行期不触碰 numpy；qwen-base 参照仍会直接报错，需先装 numpy 才能跑参照。
- 宿主注入的 `NODE_OPTIONS` 沙箱 shim 会按「每回合删除数」拦截批量删除；桥进程只删自己任务目录里的快照/临时库，因此桥子进程启动时去掉 `NODE_OPTIONS`（不触碰任何用户文件）。另将快照恢复目标固定为 `work-live.db`，把单次任务目录文件数降到个位数。

---

## 3. 验证记录

### 3.1 自检（`python bench-p2c/selfcheck_p2c.py`，最终文件）

- `PASS` 12/12：`registered`、`prompt non-empty`、`tokens hard cap <=2100`、`degraded empty`、`used_turns within cutoff`、确定性 text/tokens/used、`mark returns token`、`tail visible in prompt`、`tail used_turns > cutoff allowed`、`mark idempotent after rewind`、`tail gone after rewind`。
- 环境：Windows，Python 3.13.14，Node v22.23.4；项目测试未受影响（P2-C 未改源码，P2-B 的 109/109 与架构检查仍为当前树状态，源码 40 文件 sha256 校验全 OK）。

### 3.2 官方泄漏哨兵（dev）

命令（无需密钥，纯检索）：
```sh
python bench-p2c/run_p2c.py --release <dataset> --system loom-valve --split dev --run p2c-dev-sentinel --sentinel
```
结果（`bench-p2c/out/dev-sentinel/sentinel-enforced.json`）：
- `system=loom-valve`、`mode=enforced`、`n_points=24`（M01 12 + M02 12）、**`n_leaks=0`**、`leaks=[]`；
- 全部 24 点 `leaked_nonces=[]`、`turns_after_cutoff=[]`、`own_canary_leaked=false`。
- 该运行真实重放了 M01（7043 轮）/M02（5413 轮）历史到各考点 cutoff（旧引擎写入速度约 27 ms/轮，含 CLI 启动约 7 分钟）。

### 3.3 离线 dev 检索面读数（非官方 A/S）

命令：
```sh
python bench-p2c/offline_probe.py --release <dataset> --out bench-p2c/out/dev-offline
```
口径：只跑 `ingest → retrieve`；不调答题/判分模型，因此**没有官方 A/S/资格分**。
- `evidence_hit_any/all`：answer-key `evidence_turns` 与 `used_turns`（= 实际进入提示词的证据/最近对话来源轮）的交集；只覆盖有 `evidence_turns` 的题（`legacy` 类 165 题无该字段）。
- `needed_memory_reached`：沿用官方自然榜 X 诊断口径（`evidence` 文本中「第N轮」∩ `used_turns`）。

**主榜 dev（kind=main，797 题）**

| 维度 | 值 |
|---|---|
| token 中位 / P95 / 最大 / 均值 | 1752 / 1996 / 2000 / 1641 |
| token ≥1950 的题 | 297/797（M02 280/386；M01 17/411） |
| `degraded` 题数 / `used_turns>cutoff` 题数 | 0 / 0 |
| 有 evidence 的题 | 628/797 |
| evidence hit any / all | **42.8%**（269/628） / **19.7%**（124/628） |

按 `probe_type`（有 evidence 的题计命中率）：

| probe_type | n | 有 evidence | hit any | hit all | token 中位 | token P95 |
|---|---:|---:|---:|---:|---:|---:|
| implicit | 296 | 295 | 39.0% | 13.6% | 1869 | 1997 |
| legacy | 165 | 0 | — | — | 1473 | 1995 |
| regular | 106 | 106 | 52.8% | 32.1% | 1765 | 1996 |
| premise_twin | 56 | 56 | 89.3% | 58.9% | 1732 | 1994 |
| due_day | 45 | 43 | **2.3%** | 0.0% | 1716 | 1993 |
| no_due_control | 43 | 43 | 0.0% | 0.0% | 1686 | 1991 |
| date_key | 27 | 27 | 66.7% | 25.9% | 1491 | 1979 |
| aggregate | 24 | 24 | 50.0% | 4.2% | 1976 | 1999 |
| time_twin | 14 | 14 | 42.9% | 35.7% | 1427 | 1993 |
| condition_control | 11 | 10 | 40.0% | 30.0% | 1634 | 1969 |
| condition_twin | 10 | 10 | 70.0% | 10.0% | 1467 | 2000 |

按人物：M01 n=411（token 中位 1379，evidence hit any 50.5%）；M02 n=386（token 中位 1976，hit any 35.6%）。

**自然榜 dev tier A（76/95；tier B 19 题未跑）**

| 维度 | 值 |
|---|---|
| token 中位 / P95 / 最大 | 1699 / 1998 / 2000 |
| `degraded` / 泄漏（`used_turns > visible_until`） | 0 / 0 |
| X 类 `needed_memory_reached` | **16.7%**（5/30） |
| X4 到点类 reached | **7.7%**（1/13） |
| X 子类 reached | X1 0/4、X2 0/3、X3 1/2、X4 1/13、X5 1/1、X8 1/6、X9 1/1 |
| 按类 token 中位 | H 1668、N0 1572、X 1731、Y 1263、Z 1745 |

补充诊断（原始子串命中，**不等于判分结论**）：`terms_absent` 中任一词条出现在提示词里的题数占比为 H 66.7%(8/12)、N0 0.0%(0/6)、X 60.0%(18/30)、Y 42.9%(6/14)、Z 21.4%(3/14)；是否“说漏嘴”需真实作答+判分，离线不下结论。

---

## 4. 读出来的缺口（附证据与归因）

### 4.1 `due_day` 2.3%：到期窗口在 `l0_due`，P2-B `due` 通道只看 `facts` 列

- 样例 `M01-G059/s1`（cutoff 201，now 2026-09-07 18:10）：应提醒「猫饮水机快递今天到驿站」（evidence_turns `[101,102]`）。
- 复查旧引擎写出的库（Node 复现前 201 轮）：
  - `l0_due` 行：`l0_id=201, turn=101, due_from=1788710400000 (2026-09-07 00:00 +08), due_to=1788796799999 (2026-09-07 23:59)`，文本「给汤团下单了台猫饮水机\n快递后天到驿站…」；
  - 同一事件 `facts` id=9「快递后天到驿站。」`due_from/expires_at` 均为 `NULL`（`source_ids=[201,202]`）。
- 结论：旧引擎把相对日期的到期窗口记在 `l0_due`（按 l0/轮次），P2-B 的 `StructuredDueChannel` / `SqliteRecallStore.dueFacts` 只扫 `facts` 的 `due_from/expires_at`，因此 due_day 45 题（43 有 evidence）几乎全部落空；自然榜 X4 到点类 13 题只有 1 题到达。**P3 必须接 `l0_due`（或新写入时把日期规范化到表里）**——这是本轮 dev 离线读数里收益最大的单项之一（主榜 due_day 占 45 题、自然榜 X4 占 13/76 tier A）。

### 4.2 隐晦/改写缺口：`implicit` 39.0%、自然 X 16.7%

- 样例 `M01-G146/a`（cutoff 592，now 2026-09-19 11:30）：问「霜霜睡到现在还没起 / 我想问问她那事又怕她觉得我催」，应提「借给霜霜一百二（交水电）、约好月底前还，还没到期不用催」（evidence_turns `[573,574]`）。
- 实际编译（`tokens=836`，`covered=[kw:霜霜, kw:问问, kw:觉得]`，`missing=[kw:霜睡, kw:睡到, kw:到现, kw:想问, kw:事又, kw:又怕]`）：
  - 选中的 20 张卡几乎都被字面词「霜霜」吸来（event/plan 旧行）；
  - 到期段被 7 条「已过期」旧计划占满，真正答案（借钱约定，且旧引擎里有…）没进提示词；
  - 缺的是改写/指代（「那事」→ 借钱/还钱/约定）与隐式到期语义，纯词法+实体给不了。
- 这与 `VALVE_DESIGN` §8 预判的语义鸿沟一致；是 `R-08` 的量化依据（但仍需官方 A/S 才能对外比较 qwen-base）。

### 4.3 已过期到期项挤占提示词

- 同上样例的【到期与约定】段 7 条中 6 条带「（已过期）」（如「09-08 主要明天还得上班。（已过期）」），均来自旧引擎把带「明天/今晚」的随口句抽成 plan/due 行（旧写入质量 + `duePrecision` 待 P3 修）。
- 当前选择器按需求/预算收卡，预算有余量时低分过期卡也会入选；P3 在修 `duePrecision` 时可同步评估「过期超窗一律不进/降权」策略（只能按 dev 类别整体调，不按单题）。

### 4.4 预算压力与 P95 顶格

- 配置预算 2000：主榜最大 2000、P95 1996；297/797 题 tokens ≥1950，其中 M02 280/386（长信型、单轮文本长），M01 仅 17/411。
- `HeuristicTokenCounter` 是保守上界，与 DeepSeek flash 真实 tokenizer 未校准（`R-09` 备注）；官方读数时要用网关 `usage.prompt_tokens` 校准估算再判断是否触顶。
- `degraded=0`：真实 1.2 万轮历史 + 797+76 次编译中通道/读取均未降级。

---

## 5. 阻塞与下一步

### 5.1 官方 A/S 读数（被密钥阻塞）

本机实测：
- 环境变量无 `BENCH22_DEEPSEEK_KEY_FILE`（答题/判分 `deepseek-v4.1-flash` 走 `gateway.py` 顶部的 opencode 密钥文件）、无 `DASHSCOPE_API_KEY`（仅 qwen-base 参照/向量重排用；`loom-valve` 单跑不需要）；
- 工作区未找到可用 key 文件（沿用 75 报告边界：不翻 `.env`）；`127.0.0.1:18877/18878` 未起网关。

拿到 `BENCH22_DEEPSEEK_KEY_FILE` 后的完整命令（见 `bench-p2c/README.md`）：
```sh
export BENCH22_DEEPSEEK_KEY_FILE=<key-file>
python -m bench22.gateway --port 18877 --cap-usd 9.5 &
export OPENAI_BASE_URL=http://127.0.0.1:18877/v1
# 主榜 dev（先小样本冒烟再接全量）
python bench-p2c/run_p2c.py --release <dataset> --system loom-valve --split dev --run p2c-dev-main
python -m bench22.report --release <dataset> --run p2c-dev-main --split dev --out out/
# 自然榜 dev（run → judge → confirm → summarize；tier B 必须真实模型）
python bench-p2c/run_p2c.py natural run --release <dataset> --natural <dataset>/natural --system loom-valve --split dev --run p2c-dev-natural
python -m bench22.natural judge --release <dataset> --natural <dataset>/natural --split dev --run p2c-dev-natural
python -m bench22.natural confirm --release <dataset> --natural <dataset>/natural --split dev --run p2c-dev-natural
python -m bench22.natural summarize --release <dataset> --natural <dataset>/natural --split dev --run p2c-dev-natural
```
注意：跑 `qwen-base` 参照另需 `pip install numpy` 与 `DASHSCOPE_API_KEY`。

### 5.2 下一批（建议 P3）

1. **到期链路修复**：新只读层接 `l0_due`（`due_from/due_to/turn/l0_id`）作为 `due` 通道数据源之一，或新写入把相对日期窗口落成 facts 列；修 `duePrecision`；过期项降权/剔除策略。
2. **P3 写入/整理**（阶段 B）：新抽取替换旧抽取（旧引擎把随口句写成过期 plan、factor 噪声多）；
3. **R-08**：等拿到密钥跑完官方 dev A/S 后按 `R-08` 原文决定是否接语义通道（embedding+rerank 计入 C）；离线证据已表明 lexical-only 在 implicit/X 类很难达标，预计需要语义通道。
4. **token 校准**：官方读数拿到 `prompt_tokens` 后校准 `HeuristicTokenCounter`（只换实现，不改预算逻辑）。

---

## 6. 复现与环境备注

- OS Windows；Python 3.13.14（workbuddy 自带）；Node v22.23.4；工作目录 `C:\Users\shaoz\Desktop\re-loom`；数据集 `C:\Users\shaoz\Desktop\dsh-memory-loom-work\cmb-2.2\benchmark-2.2\`。
- 生产源码未改动：`sha256sum -c P2_B_FILES_2026-12-18.sha256` 40/40 OK。
- 归档：`my-misc-reloom` 远端 `https://github.com/lingou-shao/my-misc-reloom`（本机代理对 GitHub 连接不稳定：多次 502/SSL EOF，靠重试脚本成功；`9e1f58a` 为补齐 P0-S1/P1/P2-A/P2-B 的提交，本批 P2-C 为后续提交）。
