# 补齐说明（3 份缺失材料 + 2 项附件）

## 1. 结论：不是有意省略，包内本来就齐

三份文件在打包时**都存在且已写进包**（本地 `AUDIT_PKG_2026-12-13\`）：

| 文件 | 本地大小 | 状态 |
|---|---|---|
| `01_BASELINE.md` | 3,231 B | 在 |
| `02a_TOOL_SURFACE_RAW.md` | 6,725 B | 在 |
| `MANIFEST.sha256` | 见下方清单（本次重建） | 在 |

缺口发生在上传环节，不在打包环节。**上传这一步不是我做的**，也不由我控制：
本机到 GitHub 的出网被代理挡死（`CONNECT tunnel failed, response 502`），
`git ls-remote` 对 `dsh-memory-loom` 与 `my-misc-reloom` 都是这个结果，
所以我没有推送能力，只能把该传的东西备齐。

上传时为什么会漏这三份，我无法从仓库侧复现（没有本地副本、拉不到远端）。
最可能的形态是"按文件清单逐个添加"时漏选，或一次批量添加中断——
`00/02/03/04/05/zip` 五个在、`01/02a/MANIFEST` 三个不在，
这不像任何按扩展名或按目录的规则，只能逐个人工核对。

## 2. 这次要放进仓库根目录的东西（7 个文件 + 1 个目录）

你点名的三份之外，还有 3 个脚本和日志目录也没出现在仓库里——它们同样被正文引用，
缺了会让对应结论变成"只有转述、没有证据"：

| 文件 | 为什么必须有 | 被谁引用 |
|---|---|---|
| `01_BASELINE.md` | 你点名缺失 | `00_INDEX` 第 1 节 |
| `02a_TOOL_SURFACE_RAW.md` | 你点名缺失；17 工具参数原文 | `00_INDEX` / `02_OLD_SURFACE` |
| `MANIFEST.sha256` | 你点名缺失（已重建，见第 4 节） | `00_INDEX` |
| `extract-surface.mjs` | `02a` 的生成脚本，`02a` 首行写明"脚本随包" | `02a_TOOL_SURFACE_RAW.md:1` |
| `open-version-probe.mjs` | v11/v12/v13 打开行为的实测脚本 | `05_DATA_COMPAT.md` §4.1 |
| `wal-readonly-probe.mjs` | WAL 只读打开的实测脚本 | `05_DATA_COMPAT.md` §4.2 |
| `verify-package.mjs` | 自检脚本（新增） | 本文件第 3 节 |
| `logs/`（5 个 txt） | 三闸与旧构建的原始输出 | `01_BASELINE.md` 第 2 节 |

```
01_BASELINE.md
02a_TOOL_SURFACE_RAW.md
MANIFEST.sha256
extract-surface.mjs
open-version-probe.mjs
wal-readonly-probe.mjs
verify-package.mjs
logs/
  ├─ 00_git.txt
  ├─ 10_architecture.txt
  ├─ 11_build.txt
  ├─ 12_test.txt
  └─ 13_old_build_check.txt
README_FILL.md            ← 本说明，放不放都行
```

`logs/` 不是可选项：`01_BASELINE.md` 第 2 节的"原始输出"列就指向这五个文件，
不放进去，那三闸的结果在仓库里就只剩我的转述，等于没证据。

**放置位置必须是仓库根目录**。`verify-package.mjs` 用相对路径找文件，
放进子目录会全部报"缺失"，那是路径问题、不是内容问题。

## 3. 上传后怎么确认（一条命令）

```bash
node verify-package.mjs
```

期望输出：

```
清单条数 67：一致 61 / 不一致或缺失 0 / 跳过 6（外部参照 6 条）
PASS：包与清单一致
```

`跳过 6` 是 `external/` 那 6 个旧仓库参照文件（`src/tools.ts` 等），
它们属于 `dsh-memory-loom`，不在本仓库，属预期。

只要出现任何一条"缺失/不一致"，**先别开始审查**，把输出贴回来。
尤其注意：若 `next/...` 的 44 条报缺失，通常是 ZIP 被重新压缩过
（字节变了）或文件名编码变了，不是清单错。

## 4. 关于 `MANIFEST.sha256`：为什么是"重建"而不是原件

原件把 3 类路径混在一个文件里（根文件 / ZIP 内快照 / 旧仓库参照），
在仓库根目录直接 `sha256sum -c` 会因为后两类全部报"没有那个文件"。所以重建为：

| 分区 | 条数 | 说明 |
|---|---|---|
| A. 包根文件 | 12 | 7 份文档 + 3 个探针/提取脚本 + `verify-package.mjs` + ZIP 本体 |
| A2. 日志 | 5 | `logs/*.txt` |
| B. 源码快照 | 44 | 路径带 `next/` 前缀，须在 ZIP 内比对 |
| C. 旧仓库参照 | 6 | 路径带 `external/` 前缀，本包不含 |

合计 67 条。**已上传的七份材料一个字节都没动**（`00/02/03/04/05/zip` 的哈希与原清单一致），
所以 `8e631c4` 仍可作为审查基线；本文件与 `MANIFEST.sha256`、`verify-package.mjs` 是**追加**。
本说明自己**不进清单**（它是封面，删掉不影响校验），清单只覆盖 A / A2 / B / C 四类。

一处口径偏差：`00_INDEX.md` 表格里写"MANIFEST 含 44 个交付文件 + 6 个旧版参照"，
新清单实际是 67 条（多了上述 A/A2 的 17 条）。`00_INDEX.md` 已上传、按纪律不改字节，
以本清单为准；你审查时若发现差异，属已知偏差，不是篡改。

## 5. 版本纪律（对你的建议）

- 仓库里若出现 `00/02/03/04/05/zip` 的**任何字节变化**，说明混进了另一版，
  请按 `MANIFEST.sha256` 的 A 区回退，别继续审。
- 本次追加后，建议在仓库打一个轻量 tag（例如 `audit-pkg-r2`），
  把 `8e631c4`（第一版）与"补齐后"分开，避免下一轮把两版文件混读。
