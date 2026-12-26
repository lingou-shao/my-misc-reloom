# 打包交付报告（dsh-memory-loom 0.3.2）· 2026-12-26

> 触发：语义向量补召回通道（`bge-small-zh-v1.5` q8 ONNX）与 `embedding` 配置落地，`src/`/`dist/`/`models/` 相对 0.3.1 变化，按「交付包与工作树一致」重新打包。
> 产物：`C:/Users/shaoz/Desktop/re-loom/dsh-memory-loom-0.3.2.tgz`（**332 文件**，16,628,724 字节，sha256 `321293f899257eacefa9d45939001107478fe23d1851f9a5a50fbe6eb02b54f2`）。

## 0. 结论

**0.3.2 已打包并通过全部校验（未发布 npm / GitHub Release）。** 原 `dsh-memory-loom-0.3.0.tgz`（319 文件）与 `0.3.1.tgz`（319 文件）保留。`BUILD_VERSION` 仍为 `0.2.79`（behavior snapshot 兼容标识不变）。

## 1. 包元数据与文档变更

| 文件 | 变更 |
|---|---|
| `package.json` | `version: 0.3.1 → 0.3.2`；`files` 增 `models`；新增 `optionalDependencies: {"onnxruntime-node": "^1.22.0"}`；其余 name/exports/engines/deps/peer/devDeps/prepack 不变 |
| `models/bge-small-zh-v1.5/` | 新增 3 文件：`model_quantized.onnx` 24,010,842 B（sha256 `15b717c3…cd19bcc`）、`tokenizer.json` 439,125 B（`48cea5d4…e26`）、`config.json` 716 B（`d4193ead…42f`） |
| `README.md` | 标题 0.3.2；单测 `355/355`；源码 162 `.ts`、编译 162 `.js` + 162 `.d.ts`（324 文件）；`npm install ./dsh-memory-loom-0.3.2.tgz`；配置表增 `embedding.mode` 默认 `off` 说明；边界更新语义通道范围 |
| `ARCHITECTURE.md` | 目录清单补 `embedding/{bert-tokenizer,local-bge}.ts`、`retrieval/{semantic-index,semantic-channel}.ts`、`storage/sqlite-semantic-index.ts`；config schema 与能力状态补语义通道/读数 |

## 2. 构建与测试（工作树 `_pkg-build/p0a1/next-src-6d11c44/`）

- `node tools/build.mjs --check`：类型检查通过。
- `node tools/build.mjs`（`npm pack` prepack 也执行）：`dist/` **324 文件**（162 `.js` + 162 `.d.ts`，无 sourcemap）。
- `node tools/test.mjs`：**355/355**（29 文件；新增 `test/semantic.test.mjs` 11 用例）。
- `node tools/architecture.mjs`：**162 文件 / 647 边 / 0 违规**。
- `node ../snapshot/verify.mjs --impl tools/snapshot-adapter-p6.mjs`：**pass=56 allowed=0 fail=0**，`search-sequences.json (11 cases)` 通过。

## 3. 包内容与检查

- tar 文件数 **332** = `dist/` 324 + `models/bge-small-zh-v1.5/` 3 + `package.json` + `README.md` + `LICENSE` + `cordis.patch.yml` + `ARCHITECTURE.md`；无 `test/`、`tools/`、`node_modules/`、`out/`、`*.db`、`*.diff`（bad dirs 0）。
- 本机绝对路径扫描（`Users/shaoz`、`Desktop/re-loom`、`dsh-memory-loom-work`，排除 onnx 二进制）：**0 命中**。
- 密钥强模式扫描（`sk-`、`ghp_`、`AKIA`、私钥块，排除 onnx 二进制）：**0 命中**。
- 外部运行时导入：既有 `@deepseek-ai/*`（`schemastery` 配置、`dsh-tools`/`cordis` 宿主契约）与 Node 内置 `node:fs/path/sqlite`；新增 `onnxruntime-node` 仅在 `LocalBgeEmbedding` 以变量说明符动态导入（`optionalDependencies`），不装不影响 `embedding.mode="off"` 默认路径。
- 解包位置：`_pkg-build/p0a1/p10-pkg-032/package/`。
- 包体积：tgz 16.6 MB（压缩后），解包 26.3 MB，主体为 q8 ONNX 模型 24.0 MB。

## 4. 默认行为与启用方式

- 默认 `embedding.mode="off"`：0.3.1 的检索/工具/提示块/快照行为不变（既有 344 用例与 56 快照通过）。
- 启用：宿主配置 `embedding: { mode: "local" }`（可选 `modelDir/modelId/queryPrefix/maxHits/minSimilarity/strengthWeight/maxDocs/batchSize/threads`），并安装可选依赖 `onnxruntime-node`；仅阀门 `memoryContext.compile` 生效（产品面 `recallProductMemory`/714 路径不变）。
- 2.2 dev 全量 797 题（`mode=local` 默认参数）：any 51.9→58.1%、all 25.3→28.8%、tokens 中位/P95 1968/1998、leak 0/degraded 0（详见 `SEMANTIC_CHANNEL_REPORT_2026-12-26.md`）。

未做：npm publish / GitHub Release / 真实宿主 profile 安装验证；未装 `onnxruntime-node` 的干净环境启用 `mode=local` 仅验证了降级路径（单测 fake embedding/缺模型目录，真实缺 ORT 未在本机剥离后测）。

## 5. 交付物

| 文件 | 位置 |
|---|---|
| 安装包 | `re-loom/dsh-memory-loom-0.3.2.tgz`（sha256 见上） |
| 报告 | `SEMANTIC_CHANNEL_REPORT_2026-12-26.md`、`PACKAGE_READY_2026-12-26.md` |
| 归档 | `lingou-shao/my-misc-reloom`（报告、清单、tgz、探针/对比脚本与摘要） |
| 校验清单 | `SEMANTIC_CHANNEL_FILES_2026-12-26.sha256` |
