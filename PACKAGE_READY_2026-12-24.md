# 打包交付报告（dsh-memory-loom 0.3.0）· 2026-12-24

> 负责人批准「打包前建议」并要求：再次检查有无本机绝对地址、检查 bug、检查依赖，确认可直接交付后打包。
> 产物：`C:/Users/shaoz/Desktop/re-loom/dsh-memory-loom-0.3.0.tgz`（315 文件，508,480 字节，sha256 `b03a6b72c321c7032caf08e5a41d8712e84eeaee271ac71088691bf1450d0843`）。

---

## 0. 结论

**可以直接交付，已打包（未发布到 npm / GitHub Release）。**

- 新增包元数据/启动配置/文档：`package.json`（`name: dsh-memory-loom`、`version: 0.3.0`、`main/exports → dist/index.js`、`types → dist/index.d.ts`、`files` 白名单、`dsh.bundle.patch`、依赖/peer/engines）、`cordis.patch.yml`（改为新版 `storage.mode=sqlite-rw` + `storage.path` 配置形状）、新 `README.md`、`LICENSE`（MIT，复制自 `p0a1/LICENSE`）。
- 重新构建并全量验证：`build --check` ✓、`build` 310 文件、单测 **340/340**（Node 22.23.4 与 24.22.1 各一次）、架构 **155 文件 / 616 边 / 0 违规**、行为快照 **56/56 PASS**、旧库基线 56/56 PASS、旧仓库干净。
- 解包冒烟（双 Node）：真实 `cordis` 装载 `apply` 成功，注册 **17 个工具**、2 个全局提示块，应用配置后创建 v13 库；`createLoomNext` + `promptSurface.memoryText` + `memory_search` 正常，`dispose` 正常；105 个公开导出齐全。
- 打包前检查：`dist/`、`src/`、`package.json`、`README.md`、`ARCHITECTURE.md`、`cordis.patch.yml` **无任何本机绝对路径**；包内**无密钥**（上一轮 VaultHound + 强模式复扫，本轮对包内容再扫为零）。

---

## 1. 打包前改动（仅交付元数据与文档，未改业务逻辑）

| 文件 | 变更 |
|---|---|
| `package.json`（新增） | 包名 `dsh-memory-loom`、版本 `0.3.0`；`type: module`；`main: dist/index.js`、`types: dist/index.d.ts`、`exports`（`.` / `./cordis.patch.yml` / `./package.json`）；`files: ["dist","cordis.patch.yml","LICENSE","README.md","ARCHITECTURE.md"]`（**不含 `test/`、`tools/`**）；`engines.node: "^22.19.0 || >=24.0.0"`、`engines.dsh`；`dsh.bundle.patch: ./cordis.patch.yml`；`dependencies: @deepseek-ai/schemastery ^3.18.5`；`peerDependencies: @deepseek-ai/dsh-tools >=0.2.1-rc.2 <0.3.0`；开发依赖沿用旧包（cordis 4.0.5 / dsh-* 0.2.1-rc.3 / @types/node 26.6.6 / typescript 5.9.3）；`scripts.prepack: node tools/build.mjs` |
| `cordis.patch.yml`（新增） | 沿用旧包 bundle 结构（id `memory-loom`、name `dsh-memory-loom`），但配置改为新版 schema：`storage: { mode: sqlite-rw, path: !!js dshHomePath('memory','loom.db') }`（旧 patch 只写顶层 `path`，新版 schema 不识别且 `storage.mode` 默认 `none`，不改会导致插件装上后不打开库） |
| `README.md`（重写） | 旧的「新骨架（第一批）…本批不做检索/整合」已过时；改为 0.3.0 实际能力、安装与 patch 配置、工具/提示块、常用配置、源码开发验证命令、边界说明 |
| `LICENSE`（新增） | MIT（复制 `_pkg-build/p0a1/LICENSE`） |

说明：`BUILD_VERSION` 仍为 `0.2.79`（`memory_doctor` 版本文本需与 golden 快照逐字节一致）；包版本 `0.3.0` 与行为快照兼容标识分离。

## 2. 本机绝对地址检查

| 范围 | 结果 |
|---|---|
| 交付包内容（`dist/` 310 文件、`src/` 155 文件、`package.json`、`README.md`、`ARCHITECTURE.md`、`cordis.patch.yml`） | **0 处**机器绝对路径（Windows 盘符、`Users/shaoz`、`/home/shaoz`、`Desktop/re-loom`、`dsh-memory-loom-work` 均无命中） |
| 运行时路径行为 | `src/` 只有 2 处路径来源：`intake-scan.ts:63` 读 `DSH_HOME` 环境变量；`intake-scan.ts:470` 用 `process.cwd()` 拼 `.dsh/storages`（旧版兼容扫描行为，非硬编码）。数据库路径由配置显式给出；日记镜像相对库目录解析 |
| `test/`（不随包） | 仅有测试假路径：`C:/definitely/not/here.db`（2 处）、测试字符串 `/home/shaoz/private.db`；非真实依赖 |
| `bench-e2e-714/`（不随包、仓外评测脚本） | `build_packets.mjs` 与 `answer/judge_deepseek.py` 硬编码 `C:/Users/shaoz/Desktop/dsh-memory-loom-work/...`（数据集、prompt 与 key 路径）；仅本机评测用，不入包，后续如复用建议改环境变量 |
| 打包后 tar 内容复核 | 解包到临时目录后再 grep 本机路径：0 命中；包内无 `.db`/`.tgz`/`.diff`/`node_modules`/`test`/`tools` |

## 3. Bug / 行为回归检查

- `node tools/build.mjs --check`：类型检查通过。
- `node tools/build.mjs`：`dist/` 310 文件（155 `.js` + 155 `.d.ts`，无 `.map`）。
- `node tools/test.mjs`：Node 22.23.4 **340/340**（28 文件，5.3s）；Node 24.22.1 **340/340**（28 文件，5.3s）。
- `node tools/architecture.mjs`：155 文件 / 616 边 / 0 违规。
- `node ../snapshot/verify.mjs --impl tools/snapshot-adapter-p6.mjs`：`pass=56 allowed=0 fail=0`，`search-sequences.json (11 cases)` 通过。
- 旧版基线 `lib/index.js` 同快照：56/56 PASS；旧仓库 `dsh-memory-loom` `git status --short` 干净。
- 已知非回归项（架构既定边界）：`embedding.mode` 仅 `off`（向量通道暂缓）；`recordTurn`/`recall` 兼容占位（产品面走 `memoryCapture`/产品召回与 17 工具）；无模型时走规则抽取/判断降级。
- 未发现新 bug；修复的集成问题：旧 `cordis.patch.yml` 与新配置 schema 不匹配（已按新版改写，否则交付后默认装载不建库）。

## 4. 依赖检查

- `dist/` 实际运行时外部导入仅 2 个：
  - `@deepseek-ai/schemastery`（`dist/composition/config.js`）→ 已列 `dependencies: ^3.18.5`（本机安装 3.18.5）；
  - `@deepseek-ai/dsh-tools`（`dist/host/dsh/plugin.js` 的 `defineTool`）→ 已列 `peerDependencies`（与旧包一致，宿主提供；本机 0.2.1-rc.3）。
- `@deepseek-ai/cordis` 仅作为类型出现在 `.d.ts`（运行期无 import），无需运行依赖；Node 内置：`node:crypto`、`node:fs`、`node:os`、`node:path`、`node:sqlite`。
- 无未声明依赖、无多余运行依赖；`devDependencies` 沿用旧包版本，用于源码重建（`typescript` 等）。

## 5. 包内容与验证（tar）

- 文件数 **315** = `dist/` 310 + `package.json` + `README.md` + `LICENSE` + `cordis.patch.yml` + `ARCHITECTURE.md`。
- 大小：tgz 508,480 字节（包内 1.7 MB）。
- 结构：`package/{dist/**, package.json, README.md, LICENSE, cordis.patch.yml, ARCHITECTURE.md}`；无 `test/`、`tools/`、`bench-e2e-714/`、`out/`、`node_modules/`、`*.db`、`*.diff`。
- 解包后冒烟（临时目录，Node 22.23.4 与 24.22.1）：
  - `import dist/index.js` 成功，导出 105 项；`name="memory-loom-next"`、`inject=["tools","systemPrompt"]`、`BUILD_VERSION="0.2.79"`；
  - `createLoomNext(Config({storage:{mode:'sqlite-rw',path}}))` 建 v13 库（日志 `schemaVersion:13`），`promptSurface.memoryText` 与 `memory_search` 返回字符串，`dispose` 正常；
  - 真实 cordis `Context` + `Config` 装载插件（新 `cordis.patch.yml` 同形配置）：注册 **17 个工具**、`sections=2`，销毁正常，新库生成。
- 密钥：包内复扫（`sk-`、`ghp_`、`AKIA`、私钥块等强模式）0 命中；`test` 夹具未入包。

## 6. 交付物

| 文件 | 位置 |
|---|---|
| 安装包 | `C:/Users/shaoz/Desktop/re-loom/dsh-memory-loom-0.3.0.tgz`（sha256 见上） |
| 本报告 | `C:/Users/shaoz/Desktop/re-loom/PACKAGE_READY_2026-12-24.md` |
| 校验清单 | `PACKAGE_READY_2026-12-24.sha256` |
| 归档 | `lingou-shao/my-misc-reloom`（报告 + 清单 + tgz） |

未做：npm publish / GitHub Release / 真实宿主 profile 安装验证（按「先不直接打包」后的本轮指示只出本地 tgz，未发布）。
