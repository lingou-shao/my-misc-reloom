# P6 补尾：滚动快照备份 tick / 宿主 LLM 桥 —— 交付报告（2026-12-20）

> 范围：补齐 P6 剩余的两项小型收尾。① 维护 tick 的滚动快照备份（旧 `src/engine/backup.ts` + tick 备份段：`VACUUM INTO`、`backup.lastAt` 节流、保留 `keep` 份、空库跳过、目录丢失立刻补）；② 宿主 LLM 流式桥（旧 `host.ts#createLlmBridge`：`ctx.get("llm", false)` 懒取、自动/配置/请求路由解析、流式拼接为整段补全、失败抛 `Unavailable`）并接入插件与补别名链路。
> 不含（后续）：整合 tick（旧 `engine.consolidate` 模型抽取/摘要/日记/叙事）与 P8 v1–v12→v13 迁移/默认切换、两把 token 尺子统一；官方 A/S 仍缺 `BENCH22_DEEPSEEK_KEY_FILE`。

## 0. 结论

- **滚动快照备份**：新增 `domain/backup.ts`（`SNAPSHOT_PATTERN`、`snapshotFileName`、`snapshotNames`、`snapshotsToPrune`）、`application/ports/backup.ts`（`BackupStore`/`BackupFiles`/`BackupSettings`/`BackupRunResult`/`MemoryBackup`）、`application/use-cases/backup.ts`（旧 `snapshotStore`/`pruneSnapshots` 逐行：空库跳过、`backup.lastAt` 仅当备份目录仍有快照时可信、`everyHours` 节流、同分钟同名目标已存在只记时间不覆盖、写入成功后修剪到最新 `keep` 份且逐文件容错）、`infrastructure/storage/sqlite-backup.ts`（`SqliteBackupStore`：`l0+facts+events` 计数、meta 读写、`VACUUM INTO` 转义引号）、`infrastructure/fs/backup-files.ts`（`NodeBackupFiles`：`resolveDir` 显式目录/相对库目录/默认库旁 `backups/`、读取列表、最新 mtime、建目录、存在性、删除）。`composition/config.ts` 增 `backup{enabled=true, keep=7(1..60), everyHours=24(1..720), dir=""}`（与旧默认逐键一致）；容器在可写连接且 `backup.enabled` 时装配 `memoryBackup`；插件维护 tick 顺序为 maintain → intake refresh → backup → index rebuild（eval 提前返回不拍）。
- **宿主 LLM 桥**：新增 `infrastructure/llm/host-llm-bridge.ts`（`createHostLlmBridge(service, configured)` 返回 `complete`/`health`/`available`/`resolve`）与 `composition/host-llm.ts`（组合层出口，host 只依赖 composition）。路由：请求自带 provider+model → 配置 `consolidation.provider/model` → 自动发现（遍历 `listProviders()`，逐个 `listModels` 容错跳过失败 provider 并缓存首个可用路由；只给了 provider 时再查该 provider 的模型）。流式：`llm.stream({provider, model, system, messages:[{role:"user", content:[{type:"text", text: prompt}]}], maxTokens, signal?})`，拼接 `text-delta`，`finish` 的 error/aborted 与空文本都抛 `Unavailable`（不返回空串）。`CompletionRequest` 增可选 `provider?/model?`，容器补别名调用透传；插件 `apply` 用 `ctx.get("llm", false)` 懒取构造桥并传给容器，`services.llm` 与补别名链路从此可用真实宿主模型（无服务时调用失败按 `failed` 分支，与旧插件一致；直接 `createLoomNext` 无 `overrides.llm` 仍是 `no-model`）。
- **验证**：构建 **144 源文件 / 288 产物**，`build --check` 通过；架构 **144 文件 / 563 边 / 0 违规**；单测 **289/289**（23 文件；Node 22.23.4 与 24.22.1 各一次；新增 `test/p6-backup-bridge.test.mjs` 4 用例）；快照适配器 `snapshot-adapter-p6.mjs` **56/56 PASS**；旧库基线 **56/56**；旧仓库 `git status --short` 空；源码工作树 HEAD 仍 `98f1f18`（未 commit/push）；`git -c core.whitespace=cr-at-eol diff --check` 无输出。
- 未决不变：`S-01` 墓碑未签不引入；`R-08` 维持有条件重开；`R-09` 两把 token 尺子并存；`PR-01` 宿主认证留宿主主体验证。

## 1. 改动文件

### 新增

| 文件 | 行数 | 职责 |
|---|---|---|
| `src/domain/backup.ts` | 28 | 快照命名/识别/排序/修剪候选纯函数 |
| `src/application/ports/backup.ts` | 46 | 备份端口：`BackupStore`（计数/meta/VACUUM INTO）、`BackupFiles`、`BackupSettings`、`MemoryBackup` |
| `src/application/use-cases/backup.ts` | 54 | `createBackupService`：空库/节流/目录丢失补拍/同名只记时间/成功后修剪 |
| `src/infrastructure/storage/sqlite-backup.ts` | 46 | `SqliteBackupStore`：内容计数、meta upsert、`VACUUM INTO` |
| `src/infrastructure/fs/backup-files.ts` | 50 | `NodeBackupFiles`：目录解析与 node:fs 文件操作 |
| `src/infrastructure/llm/host-llm-bridge.ts` | 169 | 宿主 LLM 流式服务 → `LanguageModel` 适配（自动发现/配置/请求路由、流拼接、失败语义、health/available） |
| `src/composition/host-llm.ts` | 6 | 组合层转出 `createHostLlmBridge` 与类型 |
| `test/p6-backup-bridge.test.mjs` | 403 | 4 个用例：快照节流/保留/目录丢失/VACUUM 副本可读；空库/禁用/默认目录；LLM 桥路由与失败语义；插件端到端（补别名走宿主流 + 维护 tick 拍快照） |

### 修改

| 文件 | 改动 |
|---|---|
| `src/composition/config.ts` | `consolidation` 增 `provider`/`model`（默认空串）；新增 `backup{enabled,keep,everyHours,dir}` 旧默认切片 |
| `src/application/ports/language-model.ts` | `CompletionRequest` 增可选 `provider?/model?` 路由偏好 |
| `src/composition/container.ts` | 补别名调用透传路由偏好；可写连接且 `backup.enabled` 时装配 `memoryBackup` 并导出 |
| `src/host/dsh/plugin.ts` | `apply` 构造宿主 LLM 桥并传入容器；维护 tick 在 intake refresh 后拍快照并按旧格式记 info / 失败 warn |
| `src/index.ts` | 导出备份用例/域函数/类型与宿主 LLM 桥工厂/类型 |

## 2. 行为与设计要点

- **备份触发条件**：`countContent() > 0` 才继续；`previous = 目录有快照 ? (backup.lastAt ?? 最新文件 mtime) : null`；`now - previous < everyHours*36e5` 跳过（正好等于拍）；目录为空时不受旧 meta 节流，立刻补一份；目标文件名 `loom-YYYY-MM-DD-HHmm.db`（部署时区，`formatDateTime` 去空格与冒号）。
- **备份写入与记录**：`meta.backup.lastAt` 只在值与库中不同才写；`files.exists(target)` 时不覆盖只记录；`VACUUM INTO` 失败不记录 meta；修剪只在成功写入后执行，保留按字典序最新的 `keep` 份，单文件删除失败吞掉。
- **eval/只读**：`memoryBackup` 仅在可写连接（`sqlite-rw`/`sqlite-compat-rw`）装配；eval 相插件 tick 在开头提前返回，因此不拍快照（旧版通过关配置实现同等效果）。
- **LLM 桥路由**：`resolve(preference)` 中空串按未给处理；自动发现只在第一次成功前反复尝试（失败不缓存），成功后缓存 `{provider, model}`；`complete` 用 `language-model` 整段返回，`usage` 填 0（旧桥也不解析 token，配额记账由调用方按字符估算）；`health()` 只检查宿主服务对象是否存在且带 `stream`；流中非对象/非文本块忽略，error/aborted finish 优先于已收到的部分文本。
- **插件接线差异**：旧版引擎始终拿到 bridge.complete；新版插件同样始终把桥传入容器，因此无宿主 LLM 服务时补别名会走 `failed` 报告（一次调用失败），而直接 `createLoomNext` 不注入 `llm` 时仍走 `no-model`（既有测试语义保留）。

## 3. 验证记录

| 项目 | 命令 / 结果 |
|---|---|
| 构建 | `node tools/build.mjs` → 288 产物；`node tools/build.mjs --check` → ✓ |
| 单测（Node 22） | `node tools/test.mjs` → **289/289**（23 文件） |
| 单测（Node 24） | `"C:/Program Files/nodejs/node.exe" tools/test.mjs` → **289/289**（23 文件） |
| 架构 | `node tools/architecture.mjs` → 文件 144，依赖边 563，**0 违规** |
| 快照（P6 适配器） | `node ../snapshot/verify.mjs --impl tools/snapshot-adapter-p6.mjs` → **pass=56 allowed=0 fail=0** |
| 旧库基线 | `node ../snapshot/verify.mjs --impl <旧仓库>/lib/index.js` → **56/56** |
| 空白检查 | `git -c core.whitespace=cr-at-eol diff --check` → 无输出 |
| 旧仓库 | `git status --short` 空 |

## 4. 已知差异与未决

- **未做**：整合 tick（模型抽取/批量抽取/冲突判定/日记/叙事/印象/别名生成等 `consolidate` 全链路）；P8 v1–v12→v13 迁移与默认切换、两把 token 尺子统一；官方 A/S（缺 `BENCH22_DEEPSEEK_KEY_FILE`）。
- **宿主 LLM 协议假设**：桥按旧版 `listProviders()/listModels()/stream()` 形状实现；若宿主实际返回 Promise 的 `listProviders` 或不同 chunk 形状，需按宿主真实类型再适配（单测覆盖旧版形状与错误分支）。
- **备份路径**：`backup.dir` 相对路径按库文件所在目录解析，默认 `backups/`；未做跨平台路径大小写等额外测试（沿用 Node path 语义，与旧版一致）。
