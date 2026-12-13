# 01 基线核对与复跑结果

## 1. 基线

| 项 | 值 | 证据 |
|---|---|---|
| 仓库 | `C:\Users\shaoz\Documents\GitHub\dsh-memory-loom` | — |
| 分支 | `feat/testmode-port-01` | `logs/00_git.txt` |
| HEAD | `6d11c443cee8fee475fb5525efb507f062970566` | 同上 |
| 与 origin 差异 | `0 0`（无领先、无落后） | 同上 |
| 工作树 | 仅 `?? next/`，无 M/D/R | 同上 |
| 旧版构建产物 | `lib/index.js` 973,209 B / 20,796 行 / sha `8deddd2b…` | `logs/13_old_build_check.txt` |
| Node（默认） | v22.23.4 | `logs/00_git.txt` |

**结论：审的就是你冻结的那一版**；`next/` 是唯一未跟踪内容，其余零改动（`git diff --stat HEAD -- src parts lib test package.json .github` 输出为空）。

## 2. 三闸复跑（本次，不是上次报告的复述）

| 闸 | 命令 | 结果 | 原始输出 |
|---|---|---|---|
| 架构 | `node next/tools/architecture.mjs` | 32 文件 / 107 边 / 0 违规 | `logs/10_architecture.txt` |
| 构建 | `node next/tools/build.mjs` | 64 产物，退出码 0 | `logs/11_build.txt` |
| 测试 | `node next/tools/test.mjs` | **37 / 37 pass，0 fail，473ms** | `logs/12_test.txt` |
| 旧版闸 | `node .github/scripts/build.mjs --check` | 三闸全过，sha 不变 | `logs/13_old_build_check.txt` |

## 3. 客观指标（可复核）

| 指标 | 旧版 | 新版 `next/` | 口径 |
|---|---|---|---|
| 源文件 | 27 `.ts`（21,513 行，含 engine） | 32 `.ts`（1,702 行） | `find src -name '*.ts'` |
| 测试 | 12 文件 6,598 行，CI 只跑 4 个 | 6 文件 601 行，37 用例 | 同上 |
| `export` 数 | 0（共享顶层作用域） | 每文件显式导出 | — |
| `as X` 断言 | 171 | 2 | `grep -o '\bas [A-Z]\w*'` |
| 空 `catch {}` | 32 | 2 | `grep -o 'catch {}'` |
| 端口（port） | 无此概念 | **11 个文件** | `ls src/application/ports/*.ts` |
| `TODO` 标记 | — | 27 | `grep -o TODO` |
| `NotImplementedYet` 出现 | — | 26 | 同上 |

> 注意：README 第 1 节与第 3 节写"10 个 port"，实际 11 个（`logger.ts` 未计入）。
> 见 `04_RISK_CANDIDATES.md` P2-1。
>
> 另一处计数修正：交付报告写"43 个文件"，实测 **44**（`find next -type f` = 108，
> 减去 `dist/` 64 = 44；构成为 32 `.ts` + 6 `.mjs` + 3 工具 + README + tsconfig + .gitignore）。
> 不影响结论，但既然要逐项验收，先把可数错纠正。

## 4. 新版结构性事实（供你判断"是不是只有漂亮架构"）

- 新版**不注册**任何工具、systemPrompt section、宿主事件处理器：
  `grep -rn "ctx\.on\|systemPrompt\.\|defineTool" next/src` 返回 **0 行**。
- 新版唯一完整用例 `recordTurn` **没有生产调用方**，只有 `test/ports.test.mjs:70/88/97/106/110`。
  （与旧版 `ensureSession({identityId})` 零调用者是同一种"写好了但没接线"形态——
  区别在于旧版是**遗漏**，新版是**声明过的刻意空**，见 `host/dsh/plugin.ts:8-20`。）
- 默认装配全部指向显式失败实现：`composition/container.ts` 里
  `refusingAuthorizer` / `UnimplementedMemoryRepository` / `UnconfiguredEmbedding` /
  `UnconfiguredLanguageModel` / `UnimplementedRanker`。
  这一点我复核为**真实成立**，不是注释承诺。
