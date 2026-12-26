# bench-p2c — Benchmark 2.2 · P2-C 阶段 A 适配器与离线读数

`loom-valve` = **旧引擎写入（`ingest`）＋ 新阀门读取（`retrieve` 走 `memoryContext.compile`）**。
仓外工具，不入生产源码；不修改官方 harness。

## 文件

| 文件 | 作用 |
|---|---|
| `valve_bridge.mjs` | Node 行协议常驻桥：`open/turn/compile/mark/rewind/close`。`turn` 走旧仓库 `loom-e2e/harness.mjs#createLoom`；`compile` 用新仓库 `dist/index.js` 的 `createLoomNext`（`storage.mode=sqlite-readonly`）读同一份 v12 库；`mark/rewind` 走整库快照（`VACUUM INTO` → 固定 `work-live.db` 复用）。断言评测给的 `turn` 号连续。 |
| `valve_system.py` | 官方 `System` 适配器（注册名 `loom-valve`）：`Retrieval.prompt = compiled.text`、`used_turns = compiled.usedTurns`、`meta` 带 tokens/selected/covered/missing/degraded。 |
| `run_p2c.py` | 注册 `loom-valve` 后原样调用官方 `bench22.runner` / `bench22.natural`（同旧 `bench-22/run_dev.py` 手法）。 |
| `selfcheck_p2c.py` | 无密钥离线自检（12 项）：读旧引擎库、硬顶、`used_turns≤cutoff`、确定性、mark/tail/rewind。 |
| `offline_probe.py` | 无密钥离线检索面读数：主榜 dev 797 题 + 自然榜 dev tier A 76 题（不调答题/判分模型）。 |
| `valve_probe.mjs` | Node 进程内主榜 dev 离线检索面探针（`ingestTurn` v13 写 + 新阀门 `memoryContext.compile` 读；不调任何模型）：`--out <dir> [--personas M01,M02] [--limit N] [--trace] [--replace]`；`--replace` 传 `admissionReplace:true` 启用 2c 受约束替换；输出行含 `recent_turns` 与 `replacements{candidates,admitted,accepted,reject_reasons,accepted_pairs}`。 |
| `admission_eval.mjs` | 方向 2 影子评估：`--shadow <dir> --base <dir> --out <file>`；汇总证书/替换拒绝码，把 `accept_replace` 应用到 `used_turns` 重算命中（positives/negatives），并检查影子输出与基线逐字段一致（`shadow_identical_to_base.diffs`）。 |
| `_stubs/numpy.py` | 本机未装 numpy 时顶住 `bench22.systems` 顶层 import；真用到 numpy 属性立即抛错（官方 harness 只在 qwen-base 运行期用）。 |
| `out/dev-offline/` | 离线读数产物：`summary.json`、`main-dev-retrieval.jsonl`、`natural-dev-tierA-retrieval.jsonl`。 |
| `out/dev-offline-p9/`、`out/dev-sentinel-p9/` | 0.3.0 交付包（解包后 `dist/index.js`）经阶段 B 桥复跑：离线读数与阶段 B 逐行一致；哨兵 0/24（报告 `../BENCH22_E2E_030_REPORT_2026-12-24.md`） |
| `out/valve-probe-{base,shadow,shadow2,after}/`、`out/admission-eval.json` | 方向 2 四轮探针产物与影子评估（报告 `../ADMISSION_VALVE_REPORT_2026-12-25.md`）：base any 51.9%/all 25.3%、after 52.4%/25.5%、tokens 1967/1999→1964/1998、+3/−0；`after/vs-base-delta.json` 为紧凑差异 |

## 环境变量（都有默认值）

| 变量 | 默认 | 说明 |
|---|---|---|
| `P2C_OLD_HARNESS` | `C:/Users/shaoz/Documents/GitHub/dsh-memory-loom/loom-e2e/harness.mjs` | 旧引擎（写入）入口 |
| `P2C_NEXT_INDEX` | `<re-loom>/_pkg-build/p0a1/next-src-6d11c44/dist/index.js` | 新阀门（读取）构建产物 |
| `P2C_TMP_ROOT` | `<re-loom>/_pkg-build/p2c-tmp` | 每个系统实例一个临时任务目录（结束即删） |
| `P2C_MAX_PROMPT_TOKENS` | `2000`（≤2100） | 注入硬顶 |
| `P2C_RECENT_LIMIT` / `P2C_INCLUDE_RECENT` / `P2C_LIMIT_PER_CHANNEL` / `P2C_TIME_ZONE` | `6` / `1` / `40` / `Asia/Shanghai` | 编译参数 |
| `P2C_LOOM_CONFIG` | `{}`（桥内置 `consolidation.triggerTokens=0`、`backup.keep=2`） | 旧引擎配置覆盖 JSON |
| `BENCH22_HARNESS` | 本机工作区 `cmb-2.2/benchmark-2.2/harness` | 官方 harness 路径 |

## 不需要密钥的命令（已在本机跑过）

```sh
# 自检
python bench-p2c/selfcheck_p2c.py
# 官方泄漏哨兵（只检索、无模型调用；dev）
python bench-p2c/run_p2c.py --release <dataset> --system loom-valve --split dev --run p2c-dev-sentinel --sentinel
# 离线检索面读数（无答题/判分模型）
python bench-p2c/offline_probe.py --release <dataset> --out bench-p2c/out/dev-offline
# 方向 2 四轮（无模型；base/shadow2/after 与首版 shadow 均在 out/valve-probe-*/）
node bench-p2c/valve_probe.mjs --out bench-p2c/out/valve-probe-base
node bench-p2c/valve_probe.mjs --out bench-p2c/out/valve-probe-shadow2 --trace
node bench-p2c/valve_probe.mjs --out bench-p2c/out/valve-probe-after --replace --trace
node bench-p2c/admission_eval.mjs --shadow bench-p2c/out/valve-probe-shadow2 --base bench-p2c/out/valve-probe-base --out bench-p2c/out/admission-eval.json
# 确定性小样（两次输出 main-dev-retrieval.jsonl 应逐字节相同）
node bench-p2c/valve_probe.mjs --personas M01 --limit 24 --replace --out bench-p2c/out/det-a

# 语义补召回通道（2026-12-26，bge-small-zh-v1.5 q8，默认 embedding.mode=off；--semantic 即 mode=local）
# 需源码树 node_modules 有 onnxruntime-node（可选依赖；实验期用 junction 指向 bench-sem/node_modules）
node bench-p2c/valve_probe.mjs --semantic --out bench-p2c/out/sem-full-01 --tmp _pkg-build/valve-probe-tmp-sem
node bench-p2c/sem_diff.mjs bench-p2c/out/valve-probe-base bench-p2c/out/sem-full-01 > bench-p2c/out/sem-full-01/diff-vs-base.json
# 可选参数：--sem-k <maxHits=8> --sem-min <minSimilarity=0.4> --sem-weight <strengthWeight=0.6> --sem-maxdocs <20000>
# 定向复跑（负向/收益样本，配合 --trace）：--ids "M01-G148/a,M02-G189/b,M02-G152/h,M02-F16/b"
# 确定性：同 --semantic 参数两次输出 main-dev-retrieval.jsonl 去掉 compile_ms 后应逐字节相同
# 读数（dev 主榜有证据 628 题）：any 51.9→58.1%（+42/−3）、all 25.3→28.8%（+24/−2）、tokens 中位/P95 1968/1998、leak0/degraded0
```

## 需要密钥的官方读数（本机当前环境缺凭据，未执行）

官方 `runner` / `natural judge` 中答题与判分模型是 `deepseek-v4.1-flash`（`gateway.py` 顶部：
`BENCH22_DEEPSEEK_KEY_FILE` 指向一个只含一行 opencode/DeepSeek 密钥的文件）。
`loom-valve` 本身不调 embedding/rerank，所以**只跑 `loom-valve` 只需要这一个密钥**；
`DASHSCOPE_API_KEY` 只在要跑 `qwen-base` 参照时（百炼向量/重排，以及 dash 路由对话）才需要。
网关：`python -m bench22.gateway --port 18877 --cap-usd 9.5`，`OPENAI_BASE_URL=http://127.0.0.1:18877/v1`。

```sh
export OPENAI_BASE_URL=http://127.0.0.1:18877/v1
# 主榜 dev（先 --limit 20 冒烟）
python bench-p2c/run_p2c.py --release <dataset> --system loom-valve --split dev --run p2c-dev-main
python -m bench22.report --release <dataset> --run p2c-dev-main --split dev --out out/
# 自然榜 dev：run → judge → confirm → summarize
python bench-p2c/run_p2c.py natural run --release <dataset> --natural <dataset>/natural \
    --system loom-valve --split dev --run p2c-dev-natural
python -m bench22.natural judge --release <dataset> --natural <dataset>/natural --split dev --run p2c-dev-natural
python -m bench22.natural confirm --release <dataset> --natural <dataset>/natural --split dev --run p2c-dev-natural
python -m bench22.natural summarize --release <dataset> --natural <dataset>/natural --split dev --run p2c-dev-natural
```

注意：官方运行输出目录由 harness 固定为 `harness/runs/bench22/<run>/<system>/<split>`。
