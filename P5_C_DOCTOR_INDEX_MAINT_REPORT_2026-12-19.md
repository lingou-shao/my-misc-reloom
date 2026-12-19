# P5-C 诊断 / 索引 / 维护 tick / 身份导出 —— 交付报告（2026-12-19）

> 范围：P5 第三子批。把旧 `memory_doctor`、`memory_index`、周期维护 `runMaintenance` 与 `memory_identity export` 迁入新分层（domain/application/infrastructure/surface/host/composition），补启动 meta 占位与宿主维护定时器。
> 不含（P6/P8 后续）：17 工具注册/参数 schema/宿主认证、eval 只读闸门、宿主 `session/event` 的 L0 捕获与 `arc_l0` 链接、其余工具文本面、v13 迁移与默认切换。

## 0. 结论

- `memory_doctor` 全段落纸面移植：版本/时区/农历/库文件/WAL/日志模式/完整性/数据计数/引用核对/别名覆盖/抽取统计/模型预算/待导入/计划与矛盾/时间/最近召回/块用量/原话索引/prompt 块/日记目录/归档/压缩后端 + hints 汇总；**快照 T1-DOC-01 逐字节 PASS**（含启动占位造成的 WAL 16.1 KB 行）。
- `memory_index` 文本面：`view`（无驻留行先 rebuild）/`search`/`promote`/`rebuild`/`gc`；**快照 T1-INDEX-01/02 逐字节 PASS**（写 `loom_hooks` 副作用一致）。
- 周期维护 `runMaintenance` 全段移植：删除冷静期到期清理、TTL 过期、矛盾扫描（disputed + CONTRADICTS 边）、访客 L0/归档清理与事实压暗、全局 L0 过期清理、待删事实物理删除、临时朋友降级、`pendingAccess` 稳定性增长、30 天近重复清扫、14 天 trace 裁剪、DLQ 溢出提醒（每天一次）、清理后 stale `arc_ref` 失效；维护定时器接插件 `maintenanceIntervalSeconds`，并按旧口径每 `index.rebuildMinutes` 重建已有驻留行索引。
- `memory_identity export` 开放：`MemoryAdmin.exportData` + `ExportData` 旧行形状（`exportedAt/identity/persona/overlays/narrative/impression/facts/events/diary/preferences`），工具层授权「只能导出自己的记忆」与 `clip(…, 20000)`。
- 验证：单测 **264/264**（20 文件；Node 22.23.4 与 24.22.1 各一次）、构建 109 个源文件（218 产物）且 `build --check` 通过、架构 **109 文件 / 411 边 / 0 违规**、快照已支持 **31/31 PASS**（新增 3 条 + 原有 28 条无回归）、旧库基线 **56/56**、旧仓库干净。
- 未决不变：`S-01` 墓碑未签不引入；`R-08` 维持有条件重开（官方 A/S 仍缺 `BENCH22_DEEPSEEK_KEY_FILE`）；两把 token 尺子并存（R-09）。

## 1. 改动文件

### 新增（源码 12 个 + 测试/适配器 2 个）

| 文件 | 行数 | 职责 |
|---|---|---|
| `src/domain/diagnostics.ts` | 108 | doctor 纯工具：`BUILD_VERSION="0.2.79"`、`LUNAR_MONTH_NO`、`humanSize`、`dayKey`、`formatDateTime`（Intl `en-US` + `hourCycle:h23`，无效时区回落 UTC） |
| `src/domain/maintenance.ts` | 53 | 维护报告类型与常量：`DAY_MS`、`TRACE_RETENTION_DAYS=14`、`DEDUP_SWEEP_DAYS=30`、`MaintenanceReport`/`DeadLetterQueueReport` |
| `src/application/ports/diagnostics.ts` | 178 | `DoctorStore`/`DoctorEnvironment`/`DoctorDeps`/`MemoryDoctor` 等端口与契约 |
| `src/application/ports/maintenance.ts` | 80 | `MaintenanceStore`/`HookIndexMaintenancePort`/`MaintenanceOptions`/`MemoryMaintenance` |
| `src/application/use-cases/diagnose.ts` | 549 | `createMemoryDoctorService`：逐段 try/catch 复现旧 `diagnose()` 全行/hint/结论/下一步（含归档 verify、压缩后端报告、时区提示、引用摘抄等） |
| `src/application/use-cases/product-stamps.ts` | 48 | 启动占位：`ensureRuntimeVersionStamp`（`runtime.version`/`previousVersion`）、`ensureIntakeScanStamp`（`intake.scanAt`/`intake.scan="[]"`，已有不覆盖） |
| `src/application/use-cases/maintenance.ts` | 225 | `createMaintenanceService`：旧 `runMaintenance` 全段顺序/计数/审计文案，`sweepDuplicates` 与访客事实压暗 |
| `src/infrastructure/storage/sqlite-doctor-store.ts` | 239 | doctor 只读探针：版本/时区/日志模式/quick_check/各表计数/引用核对/别名覆盖/抽取统计/计划/时间/最近 trace/块用量（`PLAN_PASS1` 逐字） |
| `src/infrastructure/fs/doctor-environment.ts` | 54 | `DoctorEnvironment` 实现：文件 stat（可注入固定 mtime）、`resolveDiaryMirrorRoot`、时区与时钟注入 |
| `src/infrastructure/storage/sqlite-maintenance-store.ts` | 342 | 维护写适配器：旧 SQL 逐条移植（含 `arc_ref` stale 失效与只读拒绝） |
| `src/surface/tools/doctor.ts` | 13 | `memory_doctor` 文本面入口 |
| `src/surface/tools/index-tool.ts` | 69 | `memory_index` 文本面：view/search/promote/rebuild/gc（testMode eval 白名单留 P6） |
| `test/p5c-maintenance.test.mjs` | 410 | 2 个用例：维护全段 SQLite 端到端（清理/过期/矛盾/访客/去重/访问增长/降级/trace/DLQ/审计/二次运行）+ 只读拒绝与钩子索引重建 |
| `tools/snapshot-adapter-p5c.mjs` | 239 | 快照适配器（P5-B + 启动占位/pragmas/arc02 报告/doctor/index） |

### 修改

| 文件 | 改动 |
|---|---|
| `src/domain/prompt/hook-index.ts` | 新增 `HookSearchRow` |
| `src/infrastructure/storage/sqlite-hook-index.ts` | 新增 `search`（LIKE 转义 + ORDER BY score DESC LIMIT 20）/`promote`（重写 score/cold_until 后 rebuild）/`countHooks`/`distinctIndexedIdentities` |
| `src/infrastructure/storage/connection.ts` | 新增 `applyProductWritePragmas`（`synchronous=NORMAL`、`busy_timeout=5000`；只读跳过） |
| `src/composition/config.ts` | 新增 `maintenanceIntervalSeconds`、`consolidation{enabled,dailyLlmCalls,aliasCount,dlqItems,dlqDays}`、`diary{mirror,mirrorDir}`、`decay.retrievalBoost`（默认与旧版一致） |
| `src/composition/container.ts` | 任意可读库装配 `memoryDoctor`；可写连接装配 `maintenance`；`compat-rw`/`sqlite-rw` 启动执行版本戳与 intake 占位；`LoomNext` 增 `memoryDoctor`/`maintenance` |
| `src/application/ports/memory-admin.ts` | 新增 `ExportData`/`ExportPreferenceRow`；`FactStatePatch` 扩全量字段；`audit` 的 `entityId` 允许 `null`；`MemoryAdmin.exportData` |
| `src/application/use-cases/memory-admin.ts` | `exportData` 透传存储并注入 `options.now()` |
| `src/infrastructure/storage/sqlite-memory-admin.ts` | 实现 `exportData`（旧查询/排序/行形状）；`updateFactState` 改旧全列 SQL；`audit` 接受 `null` entityId |
| `src/infrastructure/storage/product-recall-store.ts` | 导出 `factFrom` 供维护存储复用 |
| `src/surface/tools/admin-p5.ts` | `memory_identity export` 开放（授权 + `clip(JSON.stringify(…, null, 2), 2e4)`） |
| `src/host/dsh/plugin.ts` | 新增维护定时器（`maintenanceIntervalSeconds`）与索引每 `index.rebuildMinutes`（实时钟）定时重建 |
| `src/index.ts` | 导出维护/诊断用例与端口/报告类型、`createMaintenanceService` |
| `test/p5-store.test.mjs` | 新增导出端到端用例（行形状/过滤/排序/授权/缩进） |
| `ARCHITECTURE.md` | 目录、容器/配置说明、§4 P5-C 能力状态更新 |

## 2. 行为与设计要点

- **doctor 分层**：`DoctorStore` 只读探针（版本戳/时区异常/quick_check/引用核对/别名覆盖/抽取统计/计划/时间/最近 trace/块用量）与 `DoctorEnvironment`（文件 stat/时区/diary 目录/时钟）分离；归档段调用 `MemoryArchive.verify`（只读模式为 null 时该行报「读不到：归档服务不可用」）；压缩后端经 `DiagnoseCallContext.compressor` 可被宿主实时状态覆盖；`hints` 去重取前 2、去尾「。」、`；` 连接，无 hint 用固定兜底。
- **启动占位**：容器在可写产品连接上调用 `ensureRuntimeVersionStamp`（相同版本不写；不同版本写 `runtime.previousVersion`）与 `ensureIntakeScanStamp`（仅当 `intake.scan` 不存在时写 `intake.scanAt` 与 `"[]"`），写后 WAL 增量与旧版一致（doctor 显示 `WAL 16.1 KB`）。
- **`memory_index`**：`view` 无驻留行先 `rebuild`（与旧 eval 只读跳过分支的区别留给 P6 的 testMode 配置）；`search` 对 `%_\` 做 LIKE 转义；`promote` 不存在返回 `索引里没有 REF。`；`gc` 走 `orphanDocs` + `delete` + rebuild；文本逐字对齐 T1-INDEX-01/02。
- **维护 tick**：严格按旧顺序执行 10 段（删除冷静期→TTL→矛盾→访客 L0→全局 L0→因删待删→临时朋友降级→pendingAccess→去重→trace/DLQ）；`pendingAccess` 用后清空；审计 detail/entityId 均逐字（`identity.purge.layers` 传计数对象、`fact.purge` 无条件写、`dedup.sweep`/`dlq.overflow` entityId=null）；清理过期 L0/归档后仅当 `archive > 0` 调 stale `arc_ref` 失效（`archive-cleared`）。
- **导出**：`exportedAt = new Date(now).toISOString()`；事实只取 `active/disputed/pending_delete` 按 `updated_at DESC`、事件只取 `status='active'` 按 `ended_at DESC`、日记按 `created_at DESC`，均限 10000；`preferences` 为原始扁平行 `{id,text,created_at,active}`；字段顺序与旧 `factFrom`/`eventFrom`/`narrativeFrom`/`getImpression`/`recentDiary` 一致。
- **边界**：维护存储只接受可写连接；容器只读/无库时 `maintenance=null`（定时器不装）；快照适配器不改变产品代码行为；未改旧仓库/`snapshot/**`/`golden/**`。

## 3. 验证记录

| 项目 | 命令 / 结果 |
|---|---|
| 构建 | `node tools/build.mjs` → 109 源文件 / 218 产物；`node tools/build.mjs --check` → ✓ |
| 单测 | Node 22.23.4：`node tools/test.mjs` → **264/264**（20 文件）；Node 24.22.1：`"C:/Program Files/nodejs/node.exe" tools/test.mjs` → **264/264** |
| 架构 | `node tools/architecture.mjs` → 文件 109，依赖边 411，**0 违规** |
| 快照（新适配器） | `snapshot/verify.mjs --impl next-src-6d11c44/tools/snapshot-adapter-p5c.mjs --only <31 条已支持>` → **31/31 PASS**（新增 T1-DOC-01、T1-INDEX-01、T1-INDEX-02；allowed=0/ fail=0/pending=25） |
| 旧库基线 | `snapshot/verify.mjs --impl <旧仓库>/lib/index.js` → **56/56** |
| 旧仓库 | `git status --short` 空 |
| 未触碰 | `snapshot/**`、`golden/**`、旧仓库源码均未改；源码工作树 HEAD 仍 `98f1f18`（未 commit/push） |

## 4. 测试修复与实现差异记录

- 新增单测初稿失败均为测试夹具/期望问题（实现无缺陷）：`l0` 插入缺 `tokens`；待整合访客 L0 带到期 `purge_at` 会被全局清理段按旧行为删除（测试改为 `purge_at=null`）；矛盾对 `overlap` 期望 0.67 → 实际 0.70（`Number(x.toFixed(2))`）。
- `sqlite-memory-admin.ts` 的 `updateFactState` 扩为旧全列 UPDATE（保持「省略=保留旧值」与 `Date.now()` 缺省）；`audit` 允许 `null` entityId 以复现旧 `dedup.sweep`/`dlq.overflow`。
- `memory_index` 的 eval 只读白名单（`testMode.mode="eval"`）随 P6 的 `testMode` 配置迁入；当前新 `LoomConfig` 尚无 `testMode` 键。
- `maintenance` 仅覆盖旧 `runMaintenance` 本身（不含旧 tick 的 intake 扫描、backup 快照、模型整合调用）；这些属于 P6/P7 宿主接线。
- 未改 `config.ts` 默认产品行为（新增键只供 doctor/维护使用，默认与旧逐键一致）。

## 5. 下一步建议

1. **P6**：17 工具注册/参数 schema/宿主认证与 `testMode` eval 只读闸门；宿主 `session/event` 的 L0 捕获（`recordMessage` 语义）与 `arc_l0` 链接；其余工具文本面（search/write/settle/resolve/profile/pack/attribution/episodes/import/demo/handoff）。
2. **P7/P8**：intake 扫描/backup 快照/整合调用接线；v1–v12→v13 迁移与默认切换；两把 token 尺子统一。
3. 官方 A/S 仍缺 `BENCH22_DEEPSEEK_KEY_FILE`；`R-08` 维持有条件重开；`R-09` 阀门尺子未校准。

## 6. 归档

- 报告：`P5_C_DOCTOR_INDEX_MAINT_REPORT_2026-12-19.md`
- 哈希清单：`P5_C_FILES_2026-12-19.sha256`
- 源码工作树：`C://Users//shaoz//Desktop//re-loom//_pkg-build//p0a1//next-src-6d11c44`（`git worktree`，HEAD `98f1f18`，本批未 commit/push 源码）
- 归档仓库：`C://Users//shaoz//Documents//GitHub//my-misc-reloom`（本批 commit 见 git log）
