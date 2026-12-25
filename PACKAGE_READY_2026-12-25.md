# 打包交付报告（dsh-memory-loom 0.3.1）· 2026-12-25

> 触发：方向 2 阀门改动（准入证明书 + 受约束替换）已落地，`src/` 与 `dist/` 相对 0.3.0 有变化，按「交付包与工作树一致」重新打包。
> 产物：`C:/Users/shaoz/Desktop/re-loom/dsh-memory-loom-0.3.1.tgz`（**319 文件**，517,263 字节，sha256 `b5ee8a3ceb4ef52a33ac0a21c4c629eddb7bac1b7a0699eac1f805d4288f832a`）。

## 0. 结论

**0.3.1 已打包并通过全部校验（未发布 npm / GitHub Release）。** 原 `dsh-memory-loom-0.3.0.tgz` 保留（对应 2026-12-24 报告）；0.3.1 与 0.3.0 的差异仅本轮源码/文档（见 `ADMISSION_VALVE_REPORT_2026-12-25.md` §5）。`BUILD_VERSION` 仍为 `0.2.79`（behavior snapshot 兼容标识不变）。

## 1. 包元数据与文档变更

| 文件 | 变更 |
|---|---|
| `package.json` | `version: 0.3.0 → 0.3.1`（其余字段不变：name/exports/files/engines/deps/peer/devDeps/prepack） |
| `README.md` | 标题版本 0.3.1；单测 `344/344`（Node 22）；源码 157 `.ts`、编译 157 `.js` + 157 `.d.ts`（314 文件）；`npm install ./dsh-memory-loom-0.3.1.tgz`；配置表新增 `memoryContext.admissionReplace` 默认 `true` 说明 |

## 2. 构建与测试（工作树 `_pkg-build/p0a1/next-src-6d11c44/`）

- `node tools/build.mjs --check`：类型检查通过。
- `node tools/build.mjs`（`npm pack` 的 prepack 执行）：`dist/` **314 文件**（157 `.js` + 157 `.d.ts`，无 sourcemap）。
- `node tools/test.mjs`：**344/344**（28 文件）。
- `node tools/architecture.mjs`：**157 文件 / 625 边 / 0 违规**。
- `node ../snapshot/verify.mjs --impl tools/snapshot-adapter-p6.mjs`：**pass=56 allowed=0 fail=0**，`search-sequences.json (11 cases)` 通过。

## 3. 包内容与检查

- tar 文件数 **319** = `dist/` 314 + `package.json` + `README.md` + `LICENSE` + `cordis.patch.yml` + `ARCHITECTURE.md`；无 `test/`、`tools/`、`bench-e2e-714/`、`out/`、`node_modules/`、`*.db`、`*.diff`。
- 本机绝对路径扫描（`Users/shaoz`、`Desktop/re-loom`、`dsh-memory-loom-work`）：包内 **0 命中**。
- 密钥强模式扫描（`sk-`、`ghp_`、`AKIA`、私钥块）：包内 **0 命中**。
- 外部运行时导入仅 `@deepseek-ai/schemastery`（dependencies）与 `@deepseek-ai/dsh-tools`（peerDependencies）；其余为 Node 内置 `node:crypto/fs/os/path/sqlite`。
- 解包位置：`_pkg-build/p0a1/p10-pkg-031/package/`。

## 4. 解包冒烟（Node 22.23.4，新库 `_pkg-build/p0a1/p10-pkg-031/smoke.db`）

- `import dist/index.js`：导出 **105** 项；`name="memory-loom-next"`、`inject=["tools","systemPrompt"]`、`BUILD_VERSION="0.2.79"`。
- `createLoomNext(Config({storage:{mode:'sqlite-rw', path}}))`：建 v13 库（`storage.opened schemaVersion:13`；`PRAGMA user_version=13`；50 张表；389,120 字节）。
- `config.memoryContext.admissionReplace === true`；`services.memoryContext.maxPromptTokens === 2000`、`compile` 为函数。
- `memoryCapture.recordMessage` 写入成功（id=1）；`promptSurface.memoryText('s1')` 返回字符串、`protocolText()` 长 544；`dispose` 正常关闭。

未做：npm publish / GitHub Release / 真实宿主 profile 安装验证。

## 5. 交付物

| 文件 | 位置 |
|---|---|
| 安装包 | `re-loom/dsh-memory-loom-0.3.1.tgz`（sha256 见上） |
| 归档 | `lingou-shao/my-misc-reloom`（报告、清单、tgz） |
| 校验清单 | `PACKAGE_READY_2026-12-25.sha256` |
