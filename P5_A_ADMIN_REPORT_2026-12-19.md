# P5-A 人设 / 身份 / 删除核心 —— 交付报告（2026-12-19）

> 范围：在 `next-src-6d11c44` 中落地 P5 的第一子批（旧 T1 快照可直接覆盖的管理面）：v13 补齐 v12 同名表、`MemoryAdminStore`/`MemoryAdmin` 端口、`SqliteMemoryAdminStore` 适配器、`domain/persona.ts` 规则、`createMemoryAdminService` 用例、`surface/tools/admin-p5.ts` 文本面、容器装配与 `ownerName`/`roles` 配置。
> 本批**不含**：ARC02 受限接管 `ctx.compaction`、归档事件写入 `arc_event/arc_tool/arc_l0/arc_ref`、`memory_expand` 取回、钩子索引 rebuild/gc、维护 tick（降级/过期清理）、`memory_identity export`、归档验证/访客 purge 编排、17 工具注册（均留 P5-B/P5-C/P6）。

## 0. 结论

- 人设（五区默认值/新建/修改/覆盖层/锁定/解锁）、身份（认领/裁决/合并）、删除（访客立即清除、非访客冷静期、事实与偏好忘记）在**可写库**（新建 v13 `sqlite-rw` 或快照/兼容的 `sqlite-compat-rw`）上闭环；只读模式（`sqlite-readonly`/`none`）`memoryAdmin` 为 `null`，不提供管理面。
- v13 `write-schema.ts` 补齐 v12 其余全部同名表与索引（列定义同名同 CHECK），kebab `P4` 的「缺表降级空」在 v13 库上不再出现；旧库 v1–v12 仍只读（`G-02`）。
- 历史缺陷 `E-10`（`UPDATE OR IGNORE persona_overlays` 静默丢覆盖层）已修：合并身份时对目标已存在的 overlay **显式删除源行**并计入 `overlaysDropped`，非冲突行迁移计入 `overlaysMoved`；单测覆盖。
- 验证：单测 **196/196**（16 文件；Node 22.23.4 与 24.22.1 各一次）、构建 174 文件且 `build --check` 通过、架构 **87 文件 / 333 边 / 0 违规**、快照 T1 管理 7 条 + T2/T5 11 条 **18/18 逐字节 PASS**、旧库基线 **56/56**、旧仓库 `git status --short` 为空。
- 未决与边界不变：`S-01` 墓碑仍未签（本批不假设墓碑）、`R-08` 维持有条件重开（官方 A/S 仍缺 `BENCH22_DEEPSEEK_KEY_FILE`）、`export` 分支暂抛未开放、两把 token 尺子仍并存。

## 1. 改动文件

### 新增

| 文件 | 行数 | 职责 |
|---|---|---|
| `src/domain/persona.ts` | 170 | 五区默认文案/元数据（`DEFAULT_PERSONA_ZONES`）、`PERSONA_ZONE_MAX_CHARS=800`、`planPersonaWrite`（create/overlay/update/refuse 判定与原因文案）、`planPersonaLock`（`persona.lock`/`persona.unlock`） |
| `src/application/ports/memory-admin.ts` | 276 | `MemoryAdminStore`（低层 DML/savepoint/清理/改属/审计）与 `MemoryAdmin`（高层门面）契约及记录类型 |
| `src/application/use-cases/memory-admin.ts` | 383 | `createMemoryAdminService(store,{now,pendingDeleteDays,ownerName})`：seed、人设读写锁、认领/裁决/合并、清除、忘记事实/偏好、查询透传 |
| `src/infrastructure/storage/sqlite-memory-admin.ts` | 589 | `SqliteMemoryAdminStore`：表行映射、savepoint 嵌套、`moveIdentityLayers`、`purgeIdentityLayers`、`deleteL0ForIdentity`、`scheduleL0Purge`/`scheduleArchivePurge`、`audit` |
| `src/surface/tools/admin-p5.ts` | 187 | `memory_persona` / `memory_identity` / `memory_forget` 文本面（`runAdminTool`），逐字对齐旧工具输出 |
| `tools/snapshot-adapter-p5.mjs` | 138 | 快照适配器：容器外装配 `createMemoryAdminService(SqliteMemoryAdminStore)` + `seed()`；`call` 走 `runAdminTool` |
| `test/p5-store.test.mjs` | 862 | 12 个用例：只读拒接、identities/claims/persona/facts/preferences、savepoint 嵌套回滚、`moveIdentityLayers` 冲突计数、purge/schedule/audit、容器三种 mode |
| `test/p5-usecase.test.mjs` | 1325 | 22 个用例：内存 `FakeStore`（可注入故障）覆盖用例全部分支 |

### 修改

| 文件 | 改动 |
|---|---|
| `src/infrastructure/storage/write-schema.ts` | v13 补齐 v12 其余同名表：`narrative`、`impressions`、`diary`(+idx)、`persona_zones`、`persona_overlays`、`persona_history`、`identity_claims`(+idx `claims_status`)、`audit`(+idx)、`usage_daily`、`jobs`(+idx `jobs_due`)、`traces`(+idx `traces_at`)、`arc_event`(+3 idx)、`arc_tool`(+idx)、`arc_l0`(+idx，`l0_id REFERENCES l0(id) ON DELETE CASCADE`)、`arc_ref`(+idx `arc_ref_identity`)；头部注释改为 P5-A 已补 |
| `src/composition/config.ts` | 新增 `ownerName`（默认“主人”）与 `roles{visitorPurgeHours=48, pendingDeleteDays=7, promotionVisits=3, demotionDays=5}`（`natural().min(1/2)`） |
| `src/composition/container.ts` | 在可写连接（`compatConnection` 或 `writeConnection`）上装配 `SqliteMemoryAdminStore` + `createMemoryAdminService` 并 `seed()`；`LoomNext.memoryAdmin: MemoryAdmin \| null`；只读/none 为 `null` |
| `src/index.ts` | 导出 `createMemoryAdminService` 与 `memory-admin` 相关类型 |
| `ARCHITECTURE.md` | 更新目录/集中点/§4 状态到 P5-A（并修正未实现清单） |

## 2. 行为规则摘要

- **人设写入**：单区上限 800 字（trim 后空内容拒绝）；AI 不能新建区，master 新建区 `editableBy=master`、`locked=false`、`source=master`；AI 改 `ai/both` 区可无证据，改 `master/none` 区被拒；AI 修改必须带证据；master 改已锁定区必须 `confirmUnlock`；覆盖层写入记 `history.source = "ai:overlay"` 等（`historySource` 带 `:overlay`），主区写入记 `source`。拒绝返回 `没有修改：<reason>` 且不写 history/audit。
- **锁定**：`lockPersona(zone, locked, confirmed)`，解锁需二次确认，加锁/解锁写 `persona.lock`/`persona.unlock` 审计。
- **认领与裁决**：`claimIdentity` 写 pending claim、claimant 置 `pending_review` 并记录 `metadata.claimedName`、写审计 `identity.claim`；`reviewClaim` 外层 savepoint 内完成——批准且无同名 active friend 时提升为 `friend/active` 并更新 claim + `identity.claim.approve` 审计；存在同名 active friend 时调用 `doMerge(claimant, existing)`（合并改属 + 源身份 `merged/mergedInto/purgeAt=null` + `identity.merge` 审计）返回既有 `identityId`；拒绝时 claimant 回 `active` 并写 `identity.claim.reject`；合并在中途抛错时外层 savepoint 全量回滚（含 claim 状态、claimant、改属层）。
- **清除**：`visitor` 立即：先派生层 `purgeIdentityLayers`，后 `deleteL0ForIdentity`；`keepFacts=false` 删事实，`keepFacts=true` 把事实压暗（`weight=min(w,0.4)`、`evidence.fromVisitor=true`）并保留行。非 visitor（含 master）：进入冷静期 `deadline = now + pendingDeleteDays*86400000`，事实置 `pending_delete/weight=0`、`scheduleL0Purge`/`scheduleArchivePurge`（只提前不推后：`WHERE purge_at IS NULL OR purge_at > ?`）、身份 metadata 记录 `deletionScheduledAt/deletionDeadline`、写 `identity.delete.schedule` 审计。
- **忘记**：`forgetFact` 需 owner 或 master；master 跨身份忘记访客来源事实须 `evidence.public === true`，否则拒绝且不改状态不写审计；软忘记 `pending_delete/weight=0` + `fact.forget`，永久 `purgeFact`（连带清 `memory_edges`）+ `fact.purge`。`forgetPreference` 仅 owner（master 也不行）；软退役 `active=false` + `preference.retire`，永久删除 + `preference.purge`，返回原文 `text`。
- **身份查询**：`listIdentities` 按 `created_at ASC`、`claims(status?)`、`personaOverlays(id)`、`personaHistory(limit=50)`、`getSession`；`upsertIdentity` 不更新 `created_at`。

## 3. 验证记录

| 项目 | 命令 / 结果 |
|---|---|
| 构建 | `node tools/build.mjs` → 174 文件；`node tools/build.mjs --check` → ✓ 类型检查通过（未写产物） |
| 单测 | `node tools/test.mjs`（Node 22.23.4）→ **196/196**（16 文件）；`"C:/Program Files/nodejs/node.exe" tools/test.mjs`（Node 24.22.1）→ **196/196** |
| 架构 | `node tools/architecture.mjs` → 文件 87，依赖边 333，0 违规 |
| 快照（新适配器） | `snapshot/verify.mjs --impl next-src-6d11c44/tools/snapshot-adapter-p5.mjs --only T1-PERS-01,T1-PERS-02,T1-IDENT-01,T1-IDENT-02,T1-IDENT-03,T1-FORGET-01,T1-FORGET-02,T2-BLOCK-01..04,T5-PREFIX-01/02,T5-PROMPT-01..05` → **18 pass / 0 allowed / 0 fail**（7 条管理 + 11 条 P4 回归；含副作用表逐字节） |
| 旧库基线 | `snapshot/verify.mjs --impl <旧仓库>/lib/index.js` → **56/56**，0 allowed，0 fail |
| 旧仓库 | `git -C dsh-memory-loom status --short` → 空（未修改） |
| 未触碰 | `snapshot/**`、`golden/**`、旧仓库 `lib/index.js` 均未改 |

## 4. 决策、差异与边界

- **E-10 修复方式**：`moveIdentityLayers` 先处理 `persona_overlays`——目标已存在的 `(identity_id, zone)` 源行 `DELETE` 并计 `overlaysDropped`，其余 `UPDATE` 改属计 `overlaysMoved`；不再使用 `UPDATE OR IGNORE` 静默成功。该选择是对旧行为的**有意偏离**，由 `E-10` 记录授权。
- **`updateFactState` 只写端口约定列**：`status/superseded_by/weight/expires_at/due_from/ttl/expired_at/confidence/pinned/evidence/updated_at` 按需更新，不顺手刷新其它列；当前用例只依赖 status/weight/updatedAt/evidence。
- **`deleteL0ForIdentity` 不调用 `bumpL0`**：新存储无进程内召回缓存；外部缓存失效由上层负责。
- **`moveIdentityLayers(fromId===toId)` 直接返回全零**：防自合并把源行删掉。
- **`SqliteMemoryAdminStore` 拒绝只读连接**：构造时 `connection.readOnly` 抛 `DataCorruption`；不校验 schemaVersion（`compat` fixture 为 v12、`sqlite-rw` 新建 v13，由打开连接一侧负责版本闸门）。
- **`memory_identity export` 未开放**：`runIdentityTool` 的 `export` 分支抛 `memory-loom: export 尚未在本批开放`，等 P5-B/P6 归档导出一起接。
- **`export` 之外的文本面逐字对齐旧 `tools.ts`**：包含 master 校验文案、缺参文案、无人设区/无身份文案、忘记引用解析（`F3/P3/E/D/L/T` 来自 `domain/prompt/hook-index.ts`，`clip(…,40)` 来自 `domain/prompt/tokens.ts`）。`memory_forget` 的 `parseRef` 归一到 `resolved` 完整 `IdentityRecord` 再进用例。
- **装配位置**：`memoryAdmin` 在 storage try 块内装配，只读/none 跳过；`seed()` 失败随容器既有清理路径回滚/关闭。`sqlite-rw` 下新建 v13 库 seed 5 区 + master；`sqlite-compat-rw` 保留 fixture 已有 5 区不覆盖。
- **两把尺子 / R-08 / S-01**：本批未触及 token 预算；`R-08` 维持有条件重开；`S-01` 墓碑未签，本轮未引入 tombstone（删除仍靠 `status/ purge_at / schedule*Purge` 现有语义）。
- **未做（明示）**：ARC02 受限接管 `ctx.compaction`、`archive` 14+ 事件归档与 `arc_*` 写入、`memory_expand A*` 取回、钩子索引维护、维护 tick（`visitorPurgeHours`/`promotionVisits`/`demotionDays` 配置已落但消费逻辑未接）、`memory_identity export`、`archiveVerify`/`exportSession`、访客 purge 编排、17 工具注册与宿主认证（P6）、v1–v12→v13 迁移（P8）。
- **测试口径**：快照 18 条只覆盖新适配器路径；其余 38 条 T1/T3/T4 属读/写/检索/抽取，留待 P5-B/P6 适配器覆盖。`test/p5-store.test.mjs` 的容器集成用 `withFixtureCopy` 拷贝库，不改 `snapshot/fixture`。

## 5. 下一步建议

1. **P5-B**：ARC02 受限接管 `ctx.compaction`（`ARC02_UNLOADABLE` 白名单、安全前缀、不碰 surface 第 0 节点）、`archive.ts` 事件归档写入 `arc_event/arc_tool/arc_l0/arc_ref`（fidelity/`purge_at`）、`memory_expand A*` 取回、`archiveVerify`/`exportSession`、钩子索引 rebuild/gc（以旧 `arc02.mjs`/`archive-01.mjs`/`b0a-*` 为行为驱动验证）。
2. **P5-C**：维护 tick（访客 purge、pending delete 到期清理、降级/升级判定）与钩子索引维护、`memory_identity export`。
3. **P6**：17 工具注册/schema/宿主认证/`toolPrefix` 改写（`admin-p5.ts` 文本面接入统一注册）。
4. **P8**：v1–v12→v13 迁移与默认切换、两把 token 尺子统一。
5. 官方 A/S 仍缺 `BENCH22_DEEPSEEK_KEY_FILE`；`R-08` 维持有条件重开。`R-09` 阀门尺子未校准。

## 6. 归档

- 报告：`P5_A_ADMIN_REPORT_2026-12-19.md`
- 哈希清单：`P5_A_FILES_2026-12-19.sha256`（含本报告、3 份根文档、`ARCHITECTURE.md`、P5-A 源码与测试共 17 个文件）
- 源码工作树：`C://Users//shaoz//Desktop//re-loom//_pkg-build//p0a1//next-src-6d11c44`（git worktree HEAD `98f1f18`，本批未 commit/push 源码）
- 归档仓库：`C://Users//shaoz//Documents//GitHub//my-misc-reloom`（本批 commit 见 git log）
