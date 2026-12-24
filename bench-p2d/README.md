# bench-p2d — Benchmark 2.2 · P2-D 模拟端到端（无密钥）

`loom-valve`（阶段 A：旧引擎写入 + 新阀门读取）在**没有 `BENCH22_DEEPSEEK_KEY_FILE`** 时的端到端演练：
答题由**确定性摘录读者**（`sim_common.respond`）或**子代理真模型**完成，判分由**子代理按官方提示词**完成，
再用官方 `bench22.scoring` / `runner.summarize` / `natural.aggregate` / `natural.cmd_summarize` 记账。
**这是模拟口径，不是官方 A/S 读数，不可对外与 qwen-base 比较**（见 `../P2_D_SIM_E2E_REPORT_2026-12-18.md`）。

## 文件

| 文件 | 作用 |
|---|---|
| `sim_common.py` | 公共：路径/样本常量、`est_tokens`、记忆段解析 `_parse_memory`、确定性摘录读者 `respond(answer_prompt)`（按 IDF/稀有词/日期匹配从提示词里摘 1–3 条原话引用；无匹配则 hedge/闲聊）、`_GLOBAL_DF` 全历史文档频率 |
| `collect.py` | 调官方 `runner.run_persona`（主榜）与 `natural.run_item`（自然 tier A）采集 `contexts.jsonl` / `answers.jsonl` / `turns.jsonl`（读者=确定性摘录） |
| `answer.py` | 由 `contexts.jsonl` 生成读者回答（冒烟/重跑用） |
| `judge_batches.py` | 把待判题/轮次按官方 `judge.md` / `natural_judge.md` 模板拆成给子代理的批次文件（`work/<run>/{main,natural}/in/*.md`） |
| `judge_finalize.py` | 校验子代理判分输出（required 长度/取值、hits 范围）→ 写官方行格式 `judgments.jsonl`（含 `scoring.judge_pass`/`points`） |
| `audit.py` | 抽 24 题（通过/未通过各半）盲复核：`--prepare` 生成批次，`--compare` 比较与初判的一致率 → `audit-report.json` |
| `adjudicate.py` | 把盲复核结论写回指定 id 的 `judgments.jsonl` 并重算 `pass/points`（`--follow-second`） |
| `calib.py` | 读者标定：同 24 题让子代理真模型只读提示词答题 → 子代理按 `judge.md` 判分 → 对比确定性读者通过率（`calib-report.json`） |
| `sim_summarize.py` | 组装 `out/report.json`：官方 `runner.summarize`（主榜）+ `natural.cmd_summarize`（自然）+ 50 题抽样口径 + dev qwen-base `C_ref` + 综合分 `S` |
| `out/report.json` | 最新一次汇总（当前为 `p9-sim-dev`：0.3.0 包全链路，非官方模拟口径） |
| `out/report-p9-sim-dev.json` / `out/report-p2d-sim-dev.json` | 两次运行的报告副本（P9 全链路 0.3.0 / P2-D 阶段 A，同抽样同比） |
| `out/evidence/`、`out/evidence-p9/` | 两次运行的最终校验与盲复核证据 |
| `work/` | 运行期中间批次文件与标定/审计证据（不全部入库，关键报告在 `out/evidence/`） |

## 环境变量（都有默认值）

| 变量 | 默认 | 说明 |
|---|---|---|
| `BENCH22_HARNESS` | `~/Desktop/dsh-memory-loom-work/cmb-2.2/benchmark-2.2/harness` | 官方 harness |
| `P2D_SAMPLE_PER_PERSONA` | `120` | 主榜每人物抽样题数（`pick_sample`，seed 20261109） |
| `P2C_TMP_ROOT` | `<re-loom>/_pkg-build/p2d-tmp` | 桥临时库目录 |

## 已执行流程（全部无密钥）

```sh
# 0) 依赖 P2-C：给 harness 运行目录建空 spend ledger（无网关调用时官方 summarize 需要）
#    harness/runs/bench22/spend-ledger.jsonl
#    harness/runs/bench22/natural/spend-ledger.jsonl

# 1) 采集 contexts + 确定性读者 answers（主榜 240 题）+ turns（自然 95 探针/150 轮）
python bench-p2d/collect.py --run p2d-sim-dev --what all

# 2) 生成子代理判分批次（主榜 8 批 × 30 题；自然 8 批）→ 子代理写出 out/*.jsonl
python bench-p2d/judge_batches.py --run p2d-sim-dev

# 3) 校验并落官方格式 judgments.jsonl
python bench-p2d/judge_finalize.py --run p2d-sim-dev --kind main
python bench-p2d/judge_finalize.py --run p2d-sim-dev --kind natural

# 4) 盲复核 24 题 → 子代理写 out/batch-audit-01.jsonl → 比较 → 分歧题采纳复核
python bench-p2d/audit.py --run p2d-sim-dev --prepare
python bench-p2d/audit.py --run p2d-sim-dev --compare
python bench-p2d/adjudicate.py --run p2d-sim-dev --follow-second "M01-G083/d000,M01-G150/e"

# 5) 汇总
python bench-p2d/sim_summarize.py --run p2d-sim-dev

# 6) 读者标定（确定性摘录 vs 子代理真模型答题）
python bench-p2d/calib.py --run p2d-sim-dev --prepare
# 子代理把回复写到 work/p2d-sim-dev/calib/out/NN.txt
python bench-p2d/calib.py --run p2d-sim-dev --judge-prepare
# 子代理判分写到 work/p2d-sim-dev/calib/judge.jsonl
python bench-p2d/calib.py --run p2d-sim-dev --report
```

## P9：用 0.3.0 打包产物跑一轮（2026-12-24）

同一套协议换被测实现：把 `dsh-memory-loom-0.3.0.tgz` 解包到 `_pkg-build/p0a1/p9-pkg-030/package/`，
设 `P2C_BRIDGE=<re-loom>/bench-p2c/valve_bridge_stageb.mjs`、`P3B_NEXT_INDEX=<解包>/dist/index.js`、
`P2C_TMP_ROOT=<re-loom>/_pkg-build/p9-tmp-e2e` 后，依次执行 `collect.py --run p9-sim-dev --what all` →
`answer.py --run p9-sim-dev` → `judge_batches.py --run p9-sim-dev --kind all` → 子代理判分 →
`judge_finalize.py --run p9-sim-dev --kind main|natural` → `audit.py --run p9-sim-dev --prepare|--compare` →
`sim_summarize.py --run p9-sim-dev`。报告见 `../BENCH22_E2E_030_REPORT_2026-12-24.md`（**非官方模拟口径**）。

## 拿到官方密钥后

正式读数仍走 `bench-p2c/README.md` 的命令（`BENCH22_DEEPSEEK_KEY_FILE` + 网关 + `bench22.runner/report/natural`）。
本目录只用于无密钥期间验证链路与量化确定性读者的下限，不替代官方读数。
