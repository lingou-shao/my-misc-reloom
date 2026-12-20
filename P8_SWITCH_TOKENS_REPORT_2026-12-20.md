# P8-2 切换 / 回滚演练 + 两把 token 尺子统一 —— 交付报告（2026-12-20）

> 范围：收掉 P8 剩余两项。① **P8-2 默认切换与回滚**：`storage.mode=sqlite-rw` 打开已存在的 v1–v12 旧库时默认自动迁移（先强制 `VACUUM INTO` 迁移前快照，失败源库不变；`storage.autoMigrate=false` 可关闭）；新增 `rollbackV13` 与零依赖 CLI `tools/migrate-v13.mjs`（`plan` / `migrate [--dry-run]` / `rollback` / `drill`）。② **两把 token 尺子统一**：产品面各记忆相关提示块（memory / hooks / persona）的**最终输出守卫**统一改用与阀门同一个保守上界 `TokenCounter`（`heuristicTokenCounter` 单例），旧 `legacyEstimateTokens` 降级为仅复现 golden 布局配额/落库标签的兼容数字。
> 不含：`S-03`/`E-01`/`E-07` 未签字项（按建议默认执行）；双平台 CI（本机仅 Windows）；官方 A/S 与自然榜判分（仍缺 `BENCH22_DEEPSEEK_KEY_FILE`）。

## 0. 结论

- **默认切换（P8-2）**：`LoomConfig.storage.autoMigrate` 默认 `true`。容器在 `sqlite-rw` 模式下若目标文件已存在且 `planV13Migration` 判定 `ready`（v1–v12），先调用 `migrateV13` 就地迁移并记 `storage.migrated` 日志（含 `from/to/snapshot/rows/bytes`），随后才 `openOrCreateWriteDatabase`；已是 v13 直接打开（不重复迁移/不再落快照）；`autoMigrate:false` 保持旧行为（拒绝旧库且不改盘）；`sqlite-readonly` / `sqlite-compat-rw` 不迁移；`G-02` 不变（迁移器只读打开源库，写只发生在临时库与原子替换）。
- **回滚（P8-2）**：新增 `rollbackV13({ dbPath, snapshotPath })`（导出到 `index.ts`）：校验快照存在、版本为 1–12、`integrity_check=ok`，复制到同目录临时文件后原子替换目标（清理目标 `-wal/-shm`），恢复后再校验版本与完整性；失败不动目标/不留临时文件；快照保留可再次迁移。**实测回滚 9–15 ms**（`drill` 多次：迁移 47–90 ms、回滚 9–15 ms，远低于 5 分钟上限）。
- **迁移/回滚 CLI**：`tools/migrate-v13.mjs`（241 行，零依赖，薄包装 `dist/index.js`）：
  - `plan --db <path> [--json]`：只读计划（不改盘、不落文件）；
  - `migrate --db <path> [--out] [--snapshot] [--overwrite] [--dry-run] [--json]`；
  - `rollback --db <path> --snapshot <path> [--json]`（要求先停插件/关连接）；
  - `drill [--db <path>] [--json]`：在临时副本上「计划 → 就地迁移 → 校验 `already-current` + 快照存在 → 回滚 → 校验 `ready`」，不改源库；输出 `migrationMs`/`rollbackMs`/`rollbackUnderLimit`（`<300000`）与逐步 `steps`，不达标退出码非 0。
- **两把尺子统一**：
  - 新增 `fitTextToTokenBudget(text, estimate, maxTokens)`（`domain/prompt/tokens.ts`）：超预算时从末尾整行裁剪（保前部高优先区）并清掉只剩 `【标题】` 的空段；单行超长按字符二分截断；确定且保证 `estimate(text) <= maxTokens`。
  - `renderMemoryBlock(..., guard?)` 增加可选 `PromptTokenGuard { counter, maxTokens }`；`composition/prompt-surface.ts` 统一用 `heuristicTokenCounter` 作为最终守卫：memory 上限 `memoryContext.maxPromptTokens`（默认 2000、硬顶 2100），hooks 上限 `index.hooksBudgetTokens`（300），persona 上限 `memoryContext.maxPromptTokens`；render trace 的 `tokens` 改记保守上界。容器 `memoryContext` 的 `TokenCounter` 也改用同一 `heuristicTokenCounter` 单例。
  - **快照零变化**：旧估算器仍留在八区布局配额/`loom_hooks.tokens` 等会被 golden 逐字节比较的位置（实测整块替换会让 T2-BLOCK-01/03、T5-PREFIX-02、T5-PROMPT-04/05 等 8 项失败，故不可整体换尺）。所有 golden 记忆/钩子块在保守尺子下均未触发守卫（T2 四块最大 576 ≤ 2000；hooks 239 ≤ 300），快照 **56/56 PASS** 逐字节不变。新守卫只在超限时生效（单测用 `maxPromptTokens=80` 与 `hooksBudgetTokens=220` 验证确实裁剪到 ≤ 上限且是原块前缀）。
  - 诚实口径：这是「预算裁决统一到同一把保守尺子，旧尺子降级为兼容布局数字」；产品面各块分别受守卫（非跨块总账协调器），阀门 `compileMemoryContext` 仍是对整段编译文本的 2100 硬顶；`R-09` 默认 2000/硬顶 2100 不变。

## 1. 改动文件

### 新增

| 文件 | 行数 | 职责 |
|---|---|---|
| `tools/migrate-v13.mjs` | 241 | 迁移/回滚/演练 CLI（plan、migrate、rollback、drill；`--json` 机器可读） |
| `test/p8-switch.test.mjs` | 259 | 4 个用例：默认切换自动迁移、开关/compat/readonly 不迁移、回滚与再迁移、CLI 全命令与错误码 |
| `test/p8-unify-tokens.test.mjs` | 132 | 4 个用例：`fitTextToTokenBudget`、memory/hooks 守卫封顶、golden 不触发守卫 |

### 修改

| 文件 | 变更 |
|---|---|
| `src/infrastructure/storage/v13-migrator.ts`（580→665） | 新增 `rollbackV13` + `V13RollbackOptions/V13RollbackResult` + `assertIntegrity`（快照/恢复完整性校验） |
| `src/composition/config.ts`（290→296） | `storage.autoMigrate: z.boolean().default(true)`（P8-2 切换开关） |
| `src/composition/container.ts`（705→729） | `sqlite-rw` 打开已存在旧库前按 `autoMigrate !== false` 执行 `planV13Migration`→`migrateV13`（`now: () => clock.now()`）并记 `storage.migrated`；`memoryContext` 的 counter 改用 `heuristicTokenCounter` 单例 |
| `src/composition/prompt-surface.ts`（138→156） | 统一最终守卫：memory/hooks/persona 输出经 `fitTextToTokenBudget` + `heuristicTokenCounter`；`renderMemoryBlock` 传入 guard；render trace `tokens` 记保守值 |
| `src/surface/protocol/memory-block.ts`（355→375） | 导出 `PromptTokenGuard`；`renderMemoryBlock` 增可选第 5 参 `guard`，冷启动文案与最终文本都过守卫 |
| `src/domain/prompt/tokens.ts`（25→71） | 文档明确旧估算器不再是安全上界；新增 `fitTextToTokenBudget` + `FittedPromptText` |
| `src/infrastructure/storage/write-schema.ts` | 拒绝文案更新为「旧库需先经 v13 迁移器迁移（容器 sqlite-rw 默认自动迁移）」（错误码/`details` 不变） |
| `src/index.ts` | 导出 `rollbackV13` 与 `V13RollbackOptions/Result` |

## 2. 验证记录

| 项 | 命令 | 结果 |
|---|---|---|
| 构建 | `node tools/build.mjs` / `node tools/build.mjs --check` | 155 源文件 / 310 产物；`--check` ✓ |
| 单测（Node 22.23.4） | `node tools/test.mjs` | **339/339**（28 文件） |
| 单测（Node 24.22.1） | `"C:/Program Files/nodejs/node.exe" tools/test.mjs` | **339/339**（28 文件） |
| 架构 | `node tools/architecture.mjs` | 文件 155，依赖边 616，**0 违规** |
| 快照（P6 适配器） | `node ../snapshot/verify.mjs --impl tools/snapshot-adapter-p6.mjs` | **pass=56 allowed=0 fail=0** |
| 旧库基线 | `node ../snapshot/verify.mjs --impl <旧仓库>/lib/index.js` | **56/56** |
| CLI 演练（实测） | `node tools/migrate-v13.mjs drill --json` | `ok:true`；迁移 47–90 ms、回滚 9–15 ms（上限 300000 ms）；`restoredVersion:12` |
| 旧仓库 | `git status --short` | 空（HEAD `cbe5ab8` 未改） |
| 空白检查 | `git -c core.whitespace=cr-at-eol diff --check` | 通过 |

### 新增测试用例

`test/p8-switch.test.mjs`（4）
1. 默认切换：`Config({}).storage.autoMigrate === true`；fixture v12 经 `createLoomNext(sqlite-rw)` 自动迁到 v13、快照 `<db>.pre-v13-20260115-040000-000.bak` 为 v12 且内容同原库、`storage.migrated` 日志 `from=12/to=13/rows=88`、`memoryAdmin` 正常装配；第二次启动无迁移、无新快照。
2. 开关：`autoMigrate:false` 拒绝 v12（`data-corruption`/`schemaVersion:12`）且源库哈希不变、不落快照；`sqlite-readonly` 不改字节、`sqlite-compat-rw` 不迁移，均无快照。
3. 回滚：停库后 `rollbackV13` 恢复 v12、与快照逐字节相同、facts 行一致、`integrity_check=ok`、`planV13Migration` 回到 `ready`、快照保留、无 `.rollback-` 残留；缺失快照与 v13 快照被拒绝且目标不动；快照保留后可再次迁移（新快照名 `…pre-v13-20260115-040001-000.bak`）。
4. CLI：`plan`/`migrate --dry-run` 不改盘不落快照；`migrate` 成功；`plan` 显示 `already-current`；`rollback` 回 v12；`drill` `ok && rollbackUnderLimit && rollbackMs < 300000` 且三步全 ok；缺失库返回非 0 且 JSON `error.code=data-corruption`。

`test/p8-unify-tokens.test.mjs`（4）
1. `fitTextToTokenBudget`：不超预算原样返回；超预算末尾整行裁剪、清空标题段、保前缀；单行二分截断；0 预算返回空；确定性。
2. `memoryText` 在 `memoryContext.maxPromptTokens=80` 下保守 tokens ≤ 80、是 golden 前缀、重复调用一致。
3. `hooksText` 在 `index.hooksBudgetTokens=220` 下保守 tokens ≤ 220、是 golden 前缀。
4. golden 记忆四块保守 ≤ 2000、T5 hooks 239 ≤ 300、其余 T5 块 ≤ 2000（守卫不触发→快照逐字节不变）。

## 3. 未决与剩余

- **未签字项按既有建议默认执行**：`S-03`（强制迁移前快照 + dry-run + 回滚包=快照）、`E-01`（真 ESM + tsc 多文件产物）、`E-07`（目录名/包名/最终切换方式——本轮未改包名与入口，只做运行期默认自动迁移）。
- **双平台 CI**：本机仅 Windows（Node 22/24 双版本全绿）；无 Linux/macOS runner 可跑，未宣称双平台通过。
- **官方 A/S 与自然榜**：仍缺 `BENCH22_DEEPSEEK_KEY_FILE`，未重跑；`R-08` 维持有条件重开。
- **保留项**：`S-01` 墓碑未签不引入；`PR-01` 宿主认证留宿主主体验证；`rebuildAliases` 仅 import 链路；`R-09` 默认 2000/硬顶 2100 不变；产品面各块守卫是逐块上限（未做跨块总账协调），阀门整段 2100 硬顶不变。
- **归档**：`P8_SWITCH_TOKENS_FILES_2026-12-20.sha256`；同步更新 `ARCHITECTURE.md`、`REFACTOR_MASTER_PLAN`（v1.18）、`DECISION_REGISTER` 签字流水、`.workbuddy/memory/2026-12-20.md`，推送 `lingou-shao/my-misc-reloom`。
