# 打包前检查报告（可维护 / 可重建 / 可验证 + 密钥泄露巡检）· 2026-12-24

> 范围：新源码工作树 `_pkg-build/p0a1/next-src-6d11c44` 及其配套目录；**未打包**、未改源码、未调用任何外部模型/API key。
> 目的：回答「重构后是否做到源码可维护、产物可重建、行为可验证」，并在打包前做一次密钥泄露检查。

---

## 0. 结论

| 项 | 结论 | 关键证据 |
|---|---|---|
| 源码可维护 | **PASS（有 1 项未闭环）** | 155 个源文件 / 34,691 行，分层汇总吻合（domain 30、application 56、infrastructure 42、surface 17、composition 6、host 3、index 1）；`architecture.mjs` 155 文件 / 616 边 / 0 违规（R1–R8）；最大单文件 1,723 行；`src/index.ts` 纯 re-export |
| 产物可重建 | **PASS（有布局前提）** | 独立子代理在干净临时副本中重跑 `node tools/build.mjs`：产出 310 文件（155 `.js` + 155 `.d.ts`），与工作树 `dist/` 逐文件 sha256 **0 不一致**；前提：副本需保留父目录 `p0a1/package.json`（`"type":"module"`）与 `node_modules`（tsc） |
| 行为可验证 | **PASS（离线、无 key）** | `build.mjs --check` 通过；`tools/test.mjs` Node 22.23.4 与 24.22.1 均 **340/340**（28 文件）；快照适配 56/56 PASS + `search-sequences.json` 11 例；全流程不读取 API key |
| 密钥泄露 | **未发现真实密钥** | VaultHound（v1.0.0，GitHub `ExploitCraft/VaultHound`）扫 4 个目标 + 自定义强模式扫 8,986 文件；全部命中均为明显误报/测试夹具 |

**未闭环 / 待办（打包前）**：`next-src-6d11c44` 自身没有 `package.json`（也无 `LICENSE`、`cordis.patch.yml`），打包前需补包元数据并决定 `files` 白名单；打包脚本本身未写（按要求先不打包）。

---

## 1. 源码可维护

- 规模：`src/` 155 文件 / 34,691 行，均 223.8 行/文件。
- 层分布：domain 30、application 56、infrastructure 42、surface 17、composition 6、host 3、index 1 —— 与依赖规则一致。
- 最大文件 Top 3（建议后续拆分观察项，不阻塞打包）：
  1. `src/infrastructure/storage/product-recall-store.ts` 1,723 行
  2. `src/domain/temporal.ts` 1,298 行
  3. `src/application/use-cases/consolidation.ts` 1,068 行
- 无循环依赖（`tools/architecture.mjs` R5 检查通过）；结构检查规则 R1–R8 全部机器化执行（分层只向下、domain/application 禁外部包、infrastructure 禁表面/宿主、仅 composition 可见四层、仅 `storage/` 可 `node:sqlite`、仅 `config.ts` 可 `schemastery`）。
- 入口 `src/index.ts` 为纯 re-export，无装配逻辑。
- 测试：28 个测试文件 / 340 用例；另有快照用例 56 + 检索序列 11。
- 未闭环：单文件行数最高的 `product-recall-store.ts` 与 `consolidation.ts` 属复杂业务核心，后续维护需靠 340 用例 + 快照兜底；本次不改。

## 2. 产物可重建

独立验证子代理在临时目录做了干净副本重建（复制 `next-src-6d11c44`，排除 `node_modules`、`dist`，复用/复制 `node_modules` 后执行 `node tools/build.mjs`）：

- 生成 `dist/`：310 文件（155 `.js` + 155 `.d.ts`，无 `.map`）。
- 与源工作树 `dist/` 逐文件 sha256：仅源有 0、仅副本有 0、内容不一致 **0**。
- 复测 `tools/test.mjs`（重建后的副本）：两版 Node 均全绿。
- **前提/注意**：
  - `next-src-6d11c44` 没有自己的 `package.json`；tsc 依据父目录 `_pkg-build/p0a1/package.json` 的 `"type":"module"` 判定模块格式，脱离该布局单独拷源码会报 TS1287/TS1295。
  - 构建依赖 `p0a1/node_modules` 中的 `typescript`；消费方只需 `dist/`，维护方重建需保留该布局。
  - 当前 `dist` 与源一致（无手工改动残留）。

## 3. 行为可验证（离线、无 key）

- `node tools/build.mjs --check`：通过（exit 0）。
- Node 22.23.4 `tools/test.mjs`：**340/340 PASS**（28 文件，8.2s）。
- Node 24.22.1 `tools/test.mjs`：**340/340 PASS**（28 文件，6.2s）。
- `node tools/architecture.mjs`：155 文件 / 616 边 / 0 违规。
- `node ../snapshot/verify.mjs --impl tools/snapshot-adapter-p6.mjs`：`pass=56 allowed=0 fail=0`，`search-sequences.json (11 cases)` 通过。
- 无外部依赖：`src/` 无 `fetch/http`、无 API key 读取；快照使用 `snapshot/lib/llm-stub.mjs` 离线桩；`@deepseek-ai/schemastery` 仅为依赖库，不联网。
- 子代理结论：**全部 4 项 PASS**，未改动源文件。

## 4. 密钥泄露巡检

### 4.1 工具与范围

- 主工具：**VaultHound v1.0.0**（GitHub `ExploitCraft/VaultHound`，43 条密钥模式，支持目录递归 + git 历史；临时目录安装运行，未改项目）。
- 补充：自写强模式正则（OpenAI 风格 `sk-`、GitHub PAT、AWS AKID、Google API key、Slack token、私钥块、Bearer、硬编码 key/token 赋值）扫 `re-loom`、`my-misc-reloom`、旧仓库三个目录的文本文件（8,986 文件，跳过数据库/二进制/大文件）。
- 说明：未用 `github-keyhunter`（`fadidevv/keyhunter`）：该工具面向 GitHub 公共仓库 API 搜索并需要 GitHub token，不扫本地目录；本次选 VaultHound（两者中的另一项）。若要扫远端仓库历史可另用 KeyHunter。

### 4.2 VaultHound 结果

| 目标 | 文件数 / 历史 | 命中 | 判定 |
|---|---:|---:|---|
| `_pkg-build/p0a1/next-src-6d11c44` | 158 文件 | 1 high | **误报**：`src/application/use-cases/search-memory.ts:168` `const solidPass = solidHit(input.query, fact, solid)`，变量名 `solidPass` 被 Generic Password 正则（`pass...=`）截中 |
| `bench-e2e-714` | 485 文件 | 0 | 干净 |
| `my-misc-reloom`（含 `--git`） | 146 文件 / 31 commits | 18（11 high + 7 low） | **全部误报**：high 全是 `"pass": scoring.judge_pass(j)` / `take_pass = min(...)` / `passOf(...)` 类代码字段；low 全是报告/README 里的 `http://127.0.0.1` 本地地址 |
| 旧仓库 `dsh-memory-loom`（含 `--git`） | 404 文件 / 200 commits | 12 high | **全部误报**：`solidPass = solidHit(...)`、`rarePass = this.config...` 等旧引擎同款变量名 |

### 4.3 自定义强模式结果

- **无**私钥块（`-----BEGIN ... PRIVATE KEY-----`）、**无** GitHub PAT、**无** AWS AKID、**无** Google API key、**无** Slack token、**无**真实 `Bearer` 凭据、**无**硬编码 key/token 赋值命中。
- `sk-` 形状 151 处全在旧 checkout / 测试夹具中；**新源码工作树内仅 3 处，全部是测试字面量**：
  - `test/extraction.test.mjs:170` `'我的密码是 sk-abcdefghijklmnopqrstuvwx，请记住。'`
  - `test/p6-import.test.mjs:132` `{ text: '我的 api key 是 sk-abcdefghijklmnop', ... }`
  - `test/p6-tools.test.mjs:154` `redactSecrets('电话 13800138000，key sk-abcdefghijklmnop')`
- `dist/`、`bench-e2e-714/`、根级文档与 `.workbuddy/memory/` 均未命中。
- **无** `.env` / `.pem` / `.key` / `id_rsa` 类文件在项目内。
- 真实 DeepSeek key 位于仓外 `C:/Users/shaoz/Desktop/dsh-memory-loom-work/.keys/deepseek.txt`，不在任何项目目录内；`bench-e2e-714/{answer_deepseek.py,judge_deepseek.py}` 只有 `KEY_FILE = ".../.keys/deepseek.txt"` 的**路径字符串**、运行时读取，脚本本身不含密钥（且该目录不入包）。

### 4.4 打包前建议

1. 给 `next-src-6d11c44` 补自己的 `package.json`：`name`、`version`、`type: "module"`、`main`/`exports` 指向 `dist/index.js`、`types` 指向 `dist/index.d.ts`、`files` 白名单（仅 `dist`、`README.md`、`LICENSE`、宿主需要的 `cordis.patch.yml`）、`engines`、`dependencies`/`peerDependencies`（对照旧仓库 `package.json`，但把 `lib/` 改成 `dist/`）、`scripts`（build/test/check）。
2. 补 `LICENSE`（新工作树缺）与 `cordis.patch.yml`（若宿主打包需要）；`next-src` 有 `README.md` 与 `ARCHITECTURE.md`，确认是否随包发布。
3. 决定是否把 `test/` 打进包：建议**不打**（可避免上述 3 个 `sk-abcdef...` 夹具在扫描器/审计里产生噪声）；若必须打，可把夹具改成显眼占位符（如 `sk-REDACTED-TEST-FIXTURE` 仍可能命中，需同时确认扫描器占位符过滤规则）。
4. 不要将 `bench-e2e-714/`、`_pkg-build/p0a1/node_modules`、`*.db`、`*.tgz`、`*.diff`、`out/` 打进包。
5. 打包时从干净副本执行构建（本次已验证可复现）；本报告阶段按要求**未生成 tgz**。

---

## 5. 后续测试约定

- 不再使用真实模型 API 做基准测试（不消耗 key）；后续用子代理做脚本化作答/判分模拟，或离线桩（`snapshot/lib/llm-stub.mjs`）完成验证。
- 本轮检查未调用任何外部 API；DeepSeek 余额仍为 0.30 元。
