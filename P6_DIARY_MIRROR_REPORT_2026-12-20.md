# P6 日记镜像（旧 `diary-mirror` / `syncDiary` 全链路）—— 交付报告（2026-12-20）

> 范围：补齐 P6 剩余细项——旧 `engine/diary-mirror.ts`（`diaryMirrorRoot`/`clockIn`/`renderDiaryDay`）与 `MemoryEngine#syncDiary` 的完整移植：日记按天导出为可读 Markdown 镜像（`diary/<YYYY-MM-DD>.md`）、按天内容节流（同一天未变化不重写）、启动回写最近 `mirrorDays` 天、维护 tick 整合后刷新最近 2 天并记录/告警写失败（同错误只 warn 一次）、关闭前回写最近 1 天、配置补齐 `diary.mirrorDays`。
> 不含（后续）：P8 v1–v12→v13 迁移与默认切换、两把 token 尺子统一；官方 A/S 仍缺 `BENCH22_DEEPSEEK_KEY_FILE`。

## 0. 结论

- **领域纯函数**：新增 `domain/diary-mirror.ts`（70 行）：`renderDiaryDay(dayKey, rows, locale, timezone)` 逐字移植旧版输出（zh `# 日记 <day>` / en `# Diary <day>`，按身份首次出现顺序分组，`- HH:MM <entry>`，页脚 zh「由 memory-loom 从 diary 表导出，只读镜像；以数据库为准。」/ en 对应文案，末尾换行一致）；`clockIn` 在时区合法时用 `localParts`，无效/缺省回落本机 `new Date()` 时分（旧版口径）。
- **端口与用例**：新增 `application/ports/diary-mirror.ts`（37 行：`DiaryMirrorStore` `recentDiaryDays/diaryOnDay`、`DiaryMirrorFiles` `ensureDir/writeFile/join`、`MemoryDiaryMirror` `root/error/sync`）与 `application/use-cases/diary-mirror.ts`（66 行：`createDiaryMirrorService` 按天 `stamp = 行数:最后 created_at` 节流；`limit` 只取最新几天（≥1）；写盘或查询失败记录 `error` 并在下次成功写完时清空，不抛出，条目仍在 SQLite 中待下拍重试；`root=null` 时完全 no-op）。
- **适配器**：新增 `infrastructure/fs/diary-mirror-files.ts`（21 行：`mkdirSync(recursive)` / `writeFileSync(utf8)` / `join`）与 `infrastructure/storage/sqlite-diary-mirror-store.ts`（52 行：`recentDiaryDays` `GROUP BY day_key ORDER BY day_key DESC LIMIT ?` 过滤空键；`diaryOnDay` `LEFT JOIN identities ... COALESCE(i.name, d.identity_id)`、`ORDER BY d.created_at ASC`）。目录解析复用 `resolveDiaryMirrorRoot`（相对库目录、绝对原样、空串/`:memory:` 为 null）。
- **配置与接线**：`composition/config.ts` 的 `diary` 增 `mirrorDays: z.natural().max(365).default(14)`（旧 `diary.mirrorDays` 默认一致；`mirror=true`、`mirrorDir="diary"` 既有）；`composition/container.ts` 在可写连接（`sqlite-rw`/`sqlite-compat-rw`）且 `diary.mirror` 且非 eval 只读相时装配/导出 `memoryDiaryMirror`（root 按库目录解析，否则 null），`dispose()` 在关闭连接前调用 `sync(1)`；`host/dsh/plugin.ts` 在 apply 末尾（非 eval 相）调用 `sync(config.diary.mirrorDays)` 并 `info` 输出 `diary mirror at <root> (<n> day file(s) written)`（0 天时无括号），维护 tick 在整合段之后调用 `sync(2)`，`error` 变化时 `warn("diary mirror failed (entries stay in the database): ...")`，同一错误不重复刷；`surface` 未改动（`memory_profile`/`memory_doctor` 原有 `diaryRoot` 展示沿用）。
- **验证**：构建 **154 源文件 / 308 产物**，`build --check` 通过；架构 **154 文件 / 610 边 / 0 违规**；单测 **323/323**（25 文件；Node 22.23.4 与 24.22.1 各一次；新增 `test/p6-diary-mirror.test.mjs` 600 行 10 用例）；快照适配器 `snapshot-adapter-p6.mjs` **56/56 PASS**（allowed=0/fail=0）；旧库基线 **56/56**；旧仓库 `git status --short` 空（HEAD `cbe5ab8` 未改）；源码工作树未 commit/push。
- 未决不变：`S-01` 墓碑未签不引入；`R-08` 维持有条件重开；`R-09` 两把 token 尺子并存；`PR-01` 宿主认证留宿主主体验证。

## 1. 改动文件

### 新增

| 文件 | 行数 | 职责 |
|---|---|---|
| `src/domain/diary-mirror.ts` | 70 | `renderDiaryDay`/`clockIn`：按身份分组、部署时区 `HH:MM`、时区无效回落本机、zh/en 文案 |
| `src/application/ports/diary-mirror.ts` | 37 | `DiaryMirrorStore` / `DiaryMirrorFiles` / `MemoryDiaryMirror` 契约 |
| `src/application/use-cases/diary-mirror.ts` | 66 | `createDiaryMirrorService`：按天 stamp 节流、limit、错误记录与清除 |
| `src/infrastructure/fs/diary-mirror-files.ts` | 21 | `NodeDiaryMirrorFiles`：建目录/写文件/拼路径 |
| `src/infrastructure/storage/sqlite-diary-mirror-store.ts` | 52 | `SqliteDiaryMirrorStore`：按天查询与跨身份日记读取 |
| `test/p6-diary-mirror.test.mjs` | 600 | 10 个单元/集成用例（见 §3） |

### 修改

| 文件 | 变更 |
|---|---|
| `src/composition/config.ts` | `diary` 增 `mirrorDays`（默认 14、上限 365） |
| `src/composition/container.ts` | 装配/导出 `memoryDiaryMirror`（可写连接 + `diary.mirror` + 非 eval 相）；`dispose()` 关连接前 `sync(1)` |
| `src/host/dsh/plugin.ts` | 启动 `sync(mirrorDays)` + info 日志；维护 tick 整合后 `sync(2)` + 同错误只 warn 一次；`lastDiaryError` 状态 |
| `src/index.ts` | 导出 `renderDiaryDay`、端口/用例类型与工厂 |

## 2. 行为要点

- **渲染**：空行与末尾换行与旧版一致；无条目时只有标题、空行、页脚；同一身份多条按传入顺序（`created_at ASC`）；不同身份按首次出现顺序分组；身份未登记时回落显示 `identity_id`（`COALESCE`）。
- **节流**：`stamps` 以 `dayKey` 为键存 `行数:最后一条 createdAt`；同一天未变化不 `mkdir` 不写盘；新增/删除行会改变 stamp 并触发重写；进程重启后首次同步会按 `mirrorDays` 重写所有有日记的日子。
- **错误语义**：文件夹被锁/只读/同名文件占位时 `ensureDir` 失败被捕获到 `error`，不中断捕获或插件；重启/下一拍重试，写成功即 `error=null`；插件 tick 仅在 `error` 与上次不同时 warn，避免每拍刷屏。
- **目录隔离**：相对 `mirrorDir` 解析到数据库所在目录；eval 临时副本 phase 由容器置 `memoryDiaryMirror=null`（旧 testmode 将 `config.diary.mirror=false`），不污染产品目录；只读模式不装配（无写连接）。
- **关闭回写**：`dispose()` 在确认后台任务已退出（`report.settled`）且连接尚未关闭时先 `sync(1)`，再关连接与清理临时工作区。

## 3. 验证记录

| 项 | 命令 | 结果 |
|---|---|---|
| 构建 | `node tools/build.mjs` / `node tools/build.mjs --check` | 154 源文件 / 308 产物；`--check` ✓ |
| 单测（Node 22.23.4） | `node tools/test.mjs` | **323/323**（25 文件） |
| 单测（Node 24.22.1） | `"C:/Program Files/nodejs/node.exe" tools/test.mjs` | **323/323**（25 文件） |
| 架构 | `node tools/architecture.mjs` | 文件 154，依赖边 610，**0 违规** |
| 快照（P6 适配器） | `node ../snapshot/verify.mjs --impl tools/snapshot-adapter-p6.mjs` | **pass=56 allowed=0 fail=0** |
| 旧库基线 | `node ../snapshot/verify.mjs --impl <旧仓库>/lib/index.js` | **56/56** |
| 旧仓库 | `git status --short` | 空（HEAD `cbe5ab8` 未改） |

### 新增测试用例（`test/p6-diary-mirror.test.mjs`，10 个）

1. `renderDiaryDay`：fixture 两天 zh 逐字节、en 标题/页脚、多身份分组与顺序、非法时区回落本机时钟、空条目输出。
2. `resolveDiaryMirrorRoot`：相对目录、去空白、绝对路径、空串与 `:memory:` 返回 null。
3. `createDiaryMirrorService`：首次写两天（最新在前）、未变不写、某天新增只重写该天、limit=1、写失败记录错误并成功清除、查询失败不抛出、`root=null` 完全 no-op。
4. 配置：`diary` 默认值（`mirror:true, mirrorDir:'diary', mirrorDays:14`）、自定义值、`mirrorDays` 超 365 被 schema 拒绝。
5. `SqliteDiaryMirrorStore`：fixture 两天按最新在前/当日旧在前读取、缺日返回空、未登记身份回落 `identity_id`。
6. 容器装配：可写库默认装配 + root 为库旁 `diary/` + `sync(14)` 写出两天且内容逐字节一致。
7. 容器装配边界：`diary.mirror=false` 为 null、自定义相对目录 `notes/mirror`、eval 相为 null（产品/源库分文件）、`sqlite-readonly` 为 null。
8. `dispose` 关连接前回写最新一天（新增 2026-01-16 日记后 dispose 生成文件）。
9. 插件启动与 tick：启动写两天 + `diary mirror at <root> (2 day file(s) written)` info；tick 写入新日记日；dispose 回写最新日；无 warn。
10. 插件写失败：用同名文件占住镜像目录 → 启动不崩不 warn；tick 首次 warn 一次（含 `entries stay in the database`）、同错误第二拍不重复 warn；条目仍在 SQLite；移除阻塞后 tick 恢复写盘。

## 4. 已知差异与未决

- **未做**：P8 v1–v12→v13 迁移与默认切换、两把 token 尺子统一；官方 A/S（仍缺 `BENCH22_DEEPSEEK_KEY_FILE`）；`rebuildAliases` 保持仅在 import 链路（与旧版一致）。
- **契约约束**：`S-01` 墓碑未签不引入；`R-08` 维持有条件重开；`R-09` 两把 token 尺子并存（长期记忆注入硬顶 ≤2100）；`PR-01` 宿主认证留宿主主体验证。
- **归档**：`P6_DIARY_MIRROR_FILES_2026-12-20.sha256`；同步更新 `ARCHITECTURE.md`、`REFACTOR_MASTER_PLAN`（v1.16）、`DECISION_REGISTER` 签字流水、`.workbuddy/memory/2026-12-20.md`，推送 `lingou-shao/my-misc-reloom`。
