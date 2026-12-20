# P8-1 v1–v12 → v13 迁移器 —— 交付报告（2026-12-20）

> 范围：P8-1 迁移器 `src/infrastructure/storage/v13-migrator.ts`：只读扫描旧库给出计划（`planV13Migration`，dry-run 不写任何文件）；执行迁移（`migrateV13`）——就地迁移先以 `VACUUM INTO` 落强制迁移前快照，再用 v13 DDL 建临时库、逐表复制（补齐新列、回填 `facts.due_precision`）、重建四张 FTS、校验行数/`integrity_check`/`foreign_key_check`、原子替换；非 v13 附加表（`loom_docs`/`loom_hooks`/`loom_links` 等）原样保留；另导出 `readSnapshotVersion` 供确认快照版本。
> 不含（后续）：P8-2 默认切换（插件/CLI 默认库版本切换与正式回滚演练文档）、两把 token 尺子统一；官方 A/S 仍缺 `BENCH22_DEEPSEEK_KEY_FILE`。

## 0. 结论

- **只读计划**：`planV13Migration(sourcePath)` 只读打开源库（`G-02`；不存在抛 `DataCorruption("迁移源库不存在")`），输出 `V13MigrationPlan`：`status: "ready" | "already-current" | "unsupported"`、`sourceVersion/targetVersion`、逐表 `tables`（`kind: core|extra`、`sourceRows`、`columnsAdded`、`missingSourceColumns`）、`tablesRebuilt`、`indexesDropped`/`indexesAdded`、`ftsRebuilt`、`duePrecisionBackfilled`、`notes`、`warnings`。fixture v12 计划：`status ready`、重建表 `l0/facts/event_facts`、丢弃索引 `l0_pending`、`duePrecisionBackfilled 3`、保留附加表 `loom_docs/loom_hooks/loom_links`、`warnings []`。
- **校验闸门**：`user_version === 13` → `already-current`（迁移为 no-op，返回 `migrated:false`）；`<1` 或 `>13`/非整数 → `unsupported`（计划给 warning；`migrateV13` 抛 `DataCorruption("不支持的 schema 版本 N：无法迁移到 v13")`）；源库缺失直接抛错；未知虚拟表跳过并 warning。
- **强制快照**：就地迁移默认在源库旁生成 `<source>.pre-v13-YYYYMMDD-HHmmss-SSS.bak`（UTC 时间戳，可注入 `now` 或显式 `snapshotPath`），通过只读连接 `VACUUM INTO` 创建并校验非空；快照已存在则拒绝覆盖（`迁移前快照已存在，拒绝覆盖`）。快照本身可读（`readSnapshotVersion` 返回 12），回滚 = 将该快照复制回原位。
- **原子构建与替换**：在目标目录建临时库 `.<name>.v13-<pid>-<ms>.tmp`，`PRAGMA journal_mode=WAL`、`synchronous=NORMAL`、`foreign_keys=OFF`，单事务 `BEGIN IMMEDIATE` 内：执行 v13 全量 DDL（`applyWriteSchema`）→ 逐表复制（core 按目标列∩源列参数化插入；`facts` 源无 `due_precision` 时从 `evidence.duePrecision` 回填——仅 `day/week/month/year/fuzzy/window` 合法值，其余 NULL；`l0.dedupe_key` 为 NULL；extra 表重放源 `CREATE TABLE` SQL、逐行复制并重放其索引与触发器）→ 四张 FTS `('rebuild')` → `PRAGMA user_version = 13` → `COMMIT`（失败 `ROLLBACK` 并清理临时文件）。提交后逐表断言行数一致、`integrity_check = ok`、`foreign_key_check` 无行，再 `wal_checkpoint(TRUNCATE)`、关闭连接、清理临时旁路文件，最后 `rename` 原子替换目标；替换失败先删目标重试，仍失败且有快照则复制快照回目标再抛错。out-of-place 迁移源库全程只读且不变；目标已存在默认拒绝（`目标库已存在；拒绝覆盖…`），仅 `overwrite:true` 允许覆盖（目标非源库时）。
- **v13 结构差异全落地**：`facts.due_precision` 新列 + `facts.ttl` CHECK 含 `festival`；`l0.role` CHECK 含 `tool`、`l0.dedupe_key TEXT UNIQUE`；`event_facts` 去掉 `REFERENCES events(id) ON DELETE CASCADE`；`l0_due_ad` 并入 `l0_ad`（删除 L0 时 `DELETE FROM l0_due WHERE l0_id = old.id`）；丢弃 `l0_pending`；补 `facts_slot` 索引（`write-schema.ts` 同步补上并导出 `applyWriteSchema`，新增库初始化复用同一 DDL）。
- **验证**：构建 **155 源文件 / 310 产物**，`build --check` 通过；架构 **155 文件 / 613 边 / 0 违规**；单测 **331/331**（26 文件；Node 22.23.4 与 24.22.1 各一次；新增 `test/p8-migrate.test.mjs` 514 行 8 用例）；快照适配器 `snapshot-adapter-p6.mjs` **56/56 PASS**；旧库基线 **56/56**；迁移后 fixture 重放 56 个快照用例：**状态 56/56 一致、输出 55/56 与 golden 逐字节一致**（唯 `T1-DOC-01 memory_doctor` 如实显示 `库 schema v13` 与迁移后库文件大小）；旧仓库 `git status --short` 空（HEAD `cbe5ab8` 未改）；源码工作树未 commit/push。
- 未决不变：`S-03`/`E-01`/`E-07` 未签（迁移器按建议默认：强制快照、dry-run、回滚包=快照）；`S-01` 墓碑未签不引入；`R-08` 维持有条件重开；`R-09` 两把 token 尺子并存；`PR-01` 宿主认证留宿主主体验证。

## 1. 改动文件

### 新增

| 文件 | 行数 | 职责 |
|---|---|---|
| `src/infrastructure/storage/v13-migrator.ts` | 580 | `planV13Migration` / `migrateV13` / `readSnapshotVersion` 及计划/结果类型：只读计划、快照、临时库事务构建、回填与 FTS 重建、校验与原子替换 |
| `test/p8-migrate.test.mjs` | 514 | 8 个单测/集成用例（见 §3） |

### 修改

| 文件 | 变更 |
|---|---|
| `src/infrastructure/storage/write-schema.ts` | 增加 `facts_slot ON facts(identity_id, subject, attr)` 索引（与旧 v5 迁移一致）；新增导出 `applyWriteSchema(db)`；`openOrCreateWriteDatabase` 新库分支改用它 |
| `src/index.ts` | 导出 `migrateV13`、`planV13Migration`、`readSnapshotVersion` 及 `V13MigrationOptions/Plan/Result/Status/TablePlan` 类型 |

## 2. 行为要点

- **就地 / 异地**：`destinationPath` 缺省等于源库（就地，先快照后替换）；指定其他路径时源库只读不动、不产生快照、失败不落地目标。`dryRun:true` 在计划校验之后立即返回（不建目录/快照/目标，返回 `bytes` 为源库大小）。
- **精度回填**：`precisionFromEvidence` 解析 `facts.evidence` JSON，仅当 `duePrecision` 属于合法 CHECK 集合才回填，非法/缺失为 NULL；fixture 中 fact 3/4/5 回填 `day`，其余 NULL（`duePrecisionBackfilled=3`）。
- **附加表**：不在 25 张 core 表内、非 `sqlite_*`、非已知虚拟表（四张 FTS 及其影子表、`l0_vocab`）的表按 `extra` 原样保留（DDL、行、索引、触发器）；重放前先按 `quoteIdent` 白名单校验列名，非法标识符直接失败并经事务回滚。
- **失败原子性**：事务内任何异常（DDL/复制/CHECK/标识符校验）→ `ROLLBACK` → 关闭连接 → 清理临时库及其 `-wal/-shm` → 原样抛出；out-of-place 不产生目标文件，in-place 源库字节不变（已落盘的迁移前快照按设计保留，可用于回滚）。替换目标失败时尝试复制快照恢复目标后再抛错。
- **兼容与校验**：迁移后目标可直接被 `openExistingDatabase({ knownSchemaVersions: READABLE_SCHEMA_VERSIONS })` 只读打开；`PRAGMA foreign_key_list(event_facts)` 为空；`l0_ad` 含 `DELETE FROM l0_due` 且无独立 `l0_due_ad`；`facts_fts/l0_fts/events_fts/preferences_fts` 行数与 `MATCH` 结果与源库一致；行数逐表等于计划 `sourceRows`。

## 3. 验证记录

| 项 | 命令 | 结果 |
|---|---|---|
| 构建 | `node tools/build.mjs` / `node tools/build.mjs --check` | 155 源文件 / 310 产物；`--check` ✓ |
| 单测（Node 22.23.4） | `node tools/test.mjs` | **331/331**（26 文件） |
| 单测（Node 24.22.1） | `"C:/Program Files/nodejs/node.exe" tools/test.mjs` | **331/331**（26 文件） |
| 架构 | `node tools/architecture.mjs` | 文件 155，依赖边 613，**0 违规** |
| 快照（P6 适配器） | `node ../snapshot/verify.mjs --impl tools/snapshot-adapter-p6.mjs` | **pass=56 allowed=0 fail=0** |
| 旧库基线 | `node ../snapshot/verify.mjs --impl <旧仓库>/lib/index.js` | **56/56** |
| 迁移后重放 | 迁移 fixture 副本后以 `snapshot/lib/runner.mjs` 重放 56 用例 | 状态 **56/56**、输出 **55/56** 逐字节等于 golden；`T1-DOC-01` 仅 `库 schema v13` 与库文件大小不同 |
| 旧仓库 | `git status --short` | 空（HEAD `cbe5ab8` 未改） |

### 新增测试用例（`test/p8-migrate.test.mjs`，8 个）

1. `planV13Migration`：fixture v12 计划字段完整（重建表/丢弃索引/回填 3/保留 3 张附加表/notes/warnings 空）、不修改源库。
2. `dry-run`：返回计划 `migrated:false`、不建目标与快照、无临时文件。
3. `out-of-place`：源库哈希与版本不变、目标 v13、可被 `openExistingDatabase` 打开、逐表行数与共同列内容一致、v13 schema 特征（DDL/外键/触发器/索引/CHECK 行为/精度回填/dedupe_key）、`integrity_check`/`foreign_key_check`、四张 FTS 行数与 `MATCH`、附加表 DDL/行/索引原样、二次迁移返回 `already-current`。
4. `in-place`：默认快照名 `…pre-v13-20260115-040000-000.bak`、快照可读 v12 且逐表行数/内容一致、源库变 v13、`already-current`、复制快照即回滚为可读 v12，自定义快照路径，快照已存在拒绝且不触碰源库。
5. 目标已存在保护：默认拒绝且保留原文件/源库不变；`overwrite:true` 覆盖成功。
6. 缺失源库、版本 0 与 14：`unsupported` 计划与 warning、`migrateV13` 正确拒绝且不产生目标。
7. 失败原子回滚：附加表非法列名触发迁移中失败——out-of-place 无目标落地、无 `.tmp` 残留、源库哈希不变；in-place 保留 v12 快照、源库字节与版本不变、无临时文件残留。
8. 迁移后库重放 56 个快照用例：状态全部与 golden 一致，除 `T1-DOC-01`（doctor 如实显示 v13/文件大小）外 55 个输出逐字节一致，doctor 输出含 `库 schema v13` 与 `库文件`。

## 4. 已知差异与未决

- **未接线**：迁移器当前以库 API 形式导出（`migrateV13`/`planV13Migration`/`readSnapshotVersion`），插件/CLI 的默认切换、迁移入口命令、`--dry-run` CLI 包装与正式回滚演练（<5 分钟计时）留 **P8-2**。
- **未做**：两把 token 尺子统一（`R-09` 并存）；官方 A/S 与自然榜（缺 `BENCH22_DEEPSEEK_KEY_FILE`）；`rebuildAliases` 保持仅在 import 链路；`S-01` 墓碑未签不引入；`R-08` 有条件重开；`PR-01` 留宿主主体验证。
- **默认口径**：`S-03`/`E-01`/`E-07` 未签，迁移器按建议默认执行（强制迁移前快照、`dryRun` 不发任何写操作、回滚包=快照文件）；汇报口径不变（注入顶 ≤2100，1950–2000 的 297/797 题按 `R-09` 澄清不处理）。
- **归档**：`P8_MIGRATION_FILES_2026-12-20.sha256`；同步更新 `ARCHITECTURE.md`、`REFACTOR_MASTER_PLAN`（v1.17）、`DECISION_REGISTER` 签字流水、`.workbuddy/memory/2026-12-20.md`，推送 `lingou-shao/my-misc-reloom`。
