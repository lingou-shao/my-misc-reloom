# P5-B 归档核心 / ARC-02 受限接管 / `memory_expand` —— 交付报告（2026-12-19）

> 范围：P5 第二子批。把旧 `engine/archive.ts`、`engine/arc02.ts` 与 `tools.ts#memory_expand` 迁移到新分层（domain/application/infrastructure/surface/host/composition），并在 v13 库上接通归档读写、A 引用取回与压缩后端注册。
> 不含（P5-C/P6 后续）：`memory_doctor`/`memory_index` 工具面、钩子索引 `rebuild/gc` 维护、维护 tick（访客/到期清理、降级/过期）、`memory_identity export`、P6 17 工具注册与宿主 L0 捕获/`arc_l0` 链接。

## 0. 结论

- 归档核心等价移植：`captureEvent`（身份归属 + JSON 保真度 `exact/truncated/unserializable` + 事件/工具配对两写 + 冲突/不可序列化审计 + savepoint）、`linkArchive`、`archiveVerify`、`exportSession`、`expandRef`（A 引用取回、完整性/失效/指针计数）。
- ARC-02 受限接管：`plan` 只选可逐字取回的安全前缀（surface 边界、system/message 保护、checkpoint 跳过/不跨越、归档缺行/保真度/归属/purge/seq 断口/工具配对/身份混合闸门、`minNodes/maxNodes` 完整单位截断）；`unload` 先落 `arc_ref` 再追加 `compaction/start|summary|end` 与带 `surfaceOp: replace` 的指针消息，失败把 ref 标 `invalid` 并尽力关锁；`registerArc02` 延后一拍、槽位占用/关闭/不支持宿主/注册失败/卸载均有如实状态与 doctor 行。
- `memory_expand` 全引用文本面：A 引用走归档取回，E/F/P/D/L/T 走现有 `SqliteHookIndex.body`；分页/页脚复用 `expandFooter`/`sliceByTokens`。**快照 T1-EXP-01..10 10/10 逐字节 PASS**。
- 验证：单测 **261/261**（19 文件；Node 22.23.4 与 24.22.1 各一次）、构建 97 个源文件且 `build --check` 通过、架构 **97 文件 / 365 边 / 0 违规**、快照已支持 28 条 **28/28 PASS**（T1-EXP 10 + P5-A 7 + P4 11）、旧库基线 **56/56**、旧仓库干净。
- 未决不变：`S-01` 墓碑未签不引入；`R-08` 维持有条件重开（官方 A/S 仍缺 `BENCH22_DEEPSEEK_KEY_FILE`）；两把 token 尺子并存。

## 1. 改动文件

### 新增（源码 10 个 + 测试/适配器 4 个）

| 文件 | 行数 | 职责 |
|---|---|---|
| `src/domain/archive.ts` | 361 | 归档纯逻辑：角色/callId/正文提取、JSON 损失扫描（Map/Set/undefined/-0/NaN/Date/cycle/BigInt…）、`archiveSerialize`/`archiveBodyOf`（截断包装）、`archiveDigestMaterial`、`renderArchiveEvent`、checkpoint 识别 |
| `src/domain/arc02.ts` | 328 | ARC-02 纯逻辑：`arc02IsCheckpoint(Source)`、`arc02Scan`、`arc02ToolDelta`、`arc02BalanceBefore`、`arc02Rendered`、`arc02PointerText/Message`、`parseArcRef`、`arc02ReasonText` |
| `src/application/ports/memory-archive.ts` | 277 | `MemoryArchiveStore`（事件插入/工具 upsert/savepoint/verify/export/ref/事件区间/审计）+ `MemoryArchive` 门面类型 |
| `src/application/use-cases/memory-archive.ts` | 351 | `createMemoryArchiveService(store,{now,visitorPurgeHours,maxEventChars})`：归属（session→master→""；访客/冷静期取最早 `purge_at`）、保真度捕获、冲突审计 8 位摘要、工具结果挂接、`linkArchive`、`verify`、`exportSession`、`expandRef`（逐字错误文案 + last_read_at）、`refStats` |
| `src/infrastructure/storage/sqlite-memory-archive.ts` | 544 | SQL 适配器：`arc_event/arc_tool/arc_l0/arc_ref/audit`、`node:crypto` sha256、`savepoint` 嵌套、只读写拒绝、行映射 |
| `src/application/ports/arc02.ts` | 302 | ARC-02 端口：`Arc02Session`/`Arc02Store`/`Arc02Service`/`Arc02Backend`/`Arc02Settings`/`Arc02Record` 等 |
| `src/application/use-cases/arc02.ts` | 510 | `createArc02Service(store,{now,settings})`：`plan`（全拒绝分支与文案）、`unload`（ref upsert + 事件追加 + 失败 invalid/关锁 + 关闭失败专用错误）、`expandRef`、`refStats`、`invalidateStaleRefs` |
| `src/infrastructure/storage/sqlite-arc02-store.ts` | 263 | ARC-02 存储适配器：`arc_event/arc_tool/arc_ref` 查询、`rangeDigest`、ref upsert/更新/失效/统计、只读写拒绝 |
| `src/surface/tools/expand.ts` | 57 | `memory_expand` 文本面（ref 大写/offset/A 路由/空页文案/access_count 只读保护/页脚） |
| `src/host/dsh/arc02.ts` | 458 | `registerArc02`（WeakMap 每 ctx 状态、延迟 `setTimeout(0)`、occupied/other/disabled/takeOver/archive-off/unsupported-host/pending/register-failed/dispose、`arc02Report` 全部级别与 hint） |
| `test/archive.test.mjs` | 1450 | 28 个用例：序列化保真、capture/link/归属/审计/配对、savepoint 嵌套、verify 各计数与摘要、export、expandRef 全失败分支 |
| `test/arc02.test.mjs` | 2187 | 31 个用例：domain 纯函数、计划拒绝全分支、工具配对、unload 载荷/失败语义、compactRegion、expandRef、失效/统计、注册与报告状态机 |
| `test/p5b-integration.test.mjs` | 264 | 6 个用例：容器 compat-rw 装配与 A1 取回、readonly/none 为 null、sqlite-rw v13 归档、插件 session/event 归档捕获、插件槽位空时 ARC provide 与卸载释放 |
| `tools/snapshot-adapter-p5b.mjs` | 164 | 快照适配器（归档服务 + expand + admin 文本面） |

### 修改

| 文件 | 改动 |
|---|---|
| `src/composition/config.ts` | 新增 `capture`(true)、`archive{enabled:true,maxEventChars:0}`、`arc02{enabled:true,takeOver:true,minNodes:4,maxNodes:120}`（均与旧默认逐键一致） |
| `src/composition/container.ts` | `LoomNext` 增 `memoryArchive`/`arc02`；在可写连接（compat-rw 的 `compatConnection` 或 `sqlite-rw` 的 `writeConnection`）上装配 `SqliteMemoryArchiveStore`+`createMemoryArchiveService`、`SqliteArc02Store`+`createArc02Service`；只读/none 为 null |
| `src/index.ts` | 导出 `createMemoryArchiveService`/`createArc02Service` 与对应端口类型 |
| `src/host/dsh/plugin.ts` | 注册 `session/event` 归档捕获（`archive.enabled && memoryArchive`，失败只 warn 不抛）；调用 `registerArc02`（`loom.arc02` 非空时，settings 取 `config.arc02`，archiveEnabled 取 `config.archive.enabled`） |
| `ARCHITECTURE.md` | 目录/集中点/§4 更新到 P5-B |

## 2. 行为与设计要点

- **归档保真**：`exact` 只在损失扫描（`Map/Set/undefined/-0/NaN/Date/RegExp/ArrayBuffer/class/toJSON/array hole/extra/symbol-key/cycle/深度>64`）与 round-trip 结构比对都通过时写入；`maxEventChars>0` 且超长写 `{__truncated:true,chars,head}` 为 `truncated`；否则 `{__unserializable:true,reason}` 为 `unserializable`。失败行仍入库（不留 seq 缺口）并写 `archive.unserializable` 审计（只记 seq/type/reason）。
- **归档归属**：有 `sessions` 行用绑定 `identity_id`（即使 identities 行缺失也不回落 master）；无 session 用 master；无 master 用 `""`；`purge_at` 取 `visitor`（按事件自身时间 + `visitorPurgeHours`）与身份 `purge_at` 的最早者。
- **重放/冲突**：同 `(session,seq)` 同 digest 返回 0 不审计；不同 digest 保留首行并写 `archive.conflict`（before/after 只存 8 位摘要）；`tool/call` 无 `callId` 不建工具行；`tool/result` 挂已有 call，孤儿结果只归档事件不造 call 行；`linkArchive` 仅在事件存在时写 `arc_l0`。
- **ARC-02 计划**：`start` 跳过 `system/message` 与开头 checkpoint；`boundary` 取最后 `user/message` 与未闭合 turn 起点两者较小值；逐个按 seq 查 `arc_event`（不用 BETWEEN），遇 checkpoint 停；`maxNodes` 截断后从尾部回退到 `assistant/message` 或 `tool/result`；`minNodes` 判 `Math.max(2,...)`；日志区间校验 `covered === seqMax-seqMin+1`、`fidelity=exact`、`identity_id!=''`、未到期 purge、单一 identity、按 surface 顺序的工具 open/close 配对并交叉核对 `arc_tool`（unpaired/split）；`events=covered`，`bytes/tokens` 不含指针行。
- **ARC-02 卸载**：同 `(session,start_seq,end_seq)` 复用 ref 并重置 active/created_at/last_read_at；`append` 载荷形状与旧实现一致（`compaction/start`、`compaction/summary` 带 shadowedRange/Seqs/TokenCount/provider/model、`user/message` 指针带 `surfaceOp.replace` 与 `sourceEventSeqs`）；提交中抛错 → ref `invalid` + `commit-failed:<msg>`、尽力 append `compaction/end`(error) 后 rethrow；仅关闭事务失败抛专用错误「区间已卸载（ref=A#），但关闭事务失败：…」。
- **ARC-02 注册**：`setTimeout(0)` 延后（不靠加载顺序抢槽），`record` 状态由 `ctx.get("compaction")` 实时探针驱动；`provide` 抛错不把自己写成 `loom-arc02`；`effect` 清理定时器/释放槽位/状态 `plugin-disposed`；`arc02Report` 覆盖 loom 正常、occupied/basic、other、none 各原因及 drift 提示。
- **`memory_expand` 路由**：`ref` 先 `trim().toUpperCase()`；`/^#?\s*A\s*#?\d+$/u` 走 `MemoryArchive.expandRef`，其余走 `SqliteHookIndex.body`；`sliceByTokens` + `expandFooter` 逐字复用；`offset===0` 且非只读评测调用 `noteAccess`；未知工具返回 undefined 由宿主兜底。
- **插件捕获**：`session/event` 归档**先于一切**（失败只 warn，不阻断运行）；本批只落归档事件/工具行，L0 写入与 `arc_l0` 链接留给 P6 宿主捕获接线（新插件还没有旧 `recordMessage` 等价路径）。
- **边界**：`SqliteMemoryArchiveStore`/`SqliteArc02Store` 拒绝只读连接；容器只在可写连接装配；`sqlite-compat-rw` 针对 fixture 副本（v12），`sqlite-rw` 新建 v13；不改旧库。

## 3. 验证记录

| 项目 | 命令 / 结果 |
|---|---|
| 构建 | `node tools/build.mjs` → 97 源文件；`node tools/build.mjs --check` → ✓ |
| 单测 | Node 22.23.4：`node tools/test.mjs` → **261/261**（19 文件）；Node 24.22.1：`"C:/Program Files/nodejs/node.exe" tools/test.mjs` → **261/261** |
| 架构 | `node tools/architecture.mjs` → 文件 97，依赖边 365，**0 违规** |
| 快照（新适配器） | `snapshot/verify.mjs --impl next-src-6d11c44/tools/snapshot-adapter-p5b.mjs --only <T1-EXP-01..10,T1-PERS-01/02,T1-IDENT-01..03,T1-FORGET-01/02,T2-BLOCK-01..04,T5-PREFIX-01/02,T5-PROMPT-01..05>` → **28/28 PASS**，0 allowed/0 fail；其中 T1-EXP 10 条全 PASS（含 A1 取回 T1-EXP-06/07 与全部失败/分页） |
| 旧库基线 | `snapshot/verify.mjs --impl <旧仓库>/lib/index.js` → **56/56**（0 allowed/0 fail） |
| 旧仓库 | `git status --short` 空 |
| 未触碰 | `snapshot/**`、`golden/**`、旧仓库源码均未改 |

## 4. 测试修复与实现差异记录

- 子代理测试初稿 6 条失败均为**测试期望错误**而非实现缺陷，修正后全绿：`savepoint` 用例 INSERT 缺 `name`；`verify` 缺口数 22→21（22 个奇数 seq 只有 21 个间隔）；`exportSession` 用例 `maxEventChars` 60→120（避免 seq2 也截断导致期望 exact 不成立）；`expandRef` 用例复用同一 `(session,start,end)` 触发 UNIQUE；`fidelity` 循环结束未重置回 `truncated`；`parseArcRef(' A1')` 旧正则允许前导空白应返回 1 而非 null。
- 子代理实现检查点：`expandRef` 复用旧错误文案（`没有这个引用：…（可能已被删除）`/`A# 已失效：…`/行数不齐/非 exact/坏 JSON/只有指针/只有日志）；`arc02Report` 签名与旧 `arc02Report(store, config, record)` 略作结构化为 `(statsSource, settings, record, ctx?)`，预期 P6 `memory_doctor` 直接复用。
- 未做（明示）：`memory_doctor`/`memory_index` 工具面；`memory_identity export`；钩子索引 rebuild/gc 与维护 tick（降级、访客/到期清理、`memory_archive` 清理编排）；插件 `session/event` 里 L0 捕获与 `arc_l0` 链接（旧 `recordMessage` 语义，属 P6 宿主捕获）；`memory_pack`/`memory_handoff` 等剩余工具（P6）。
- `S-01` 墓碑未签 → 本批未引入 tombstone；`R-08` 维持有条件重开；`R-09` 两把 token 尺子未合并。

## 5. 下一步建议

1. **P5-C**：`memory_doctor`/`memory_index` 工具文本面（利用 `archiveVerify`、`arc02Report`、`HookIndex`）；钩子索引 rebuild/gc 与维护 tick（访客 purge、冷静期到期清理、缺失引用失效）；`memory_identity export`。
2. **P6**：17 工具注册/schema/宿主认证/`toolPrefix`；宿主 `session/event` 的 L0 捕获与 `arc_l0` 链接；其余工具（search/write/settle/resolve/profile/pack/attribution/episodes/import/demo）。
3. **P8**：v1–v12→v13 迁移与默认切换、两把 token 尺子统一。
4. 官方 A/S 仍缺 `BENCH22_DEEPSEEK_KEY_FILE`；`R-08` 维持有条件重开；`R-09` 阀门尺子未校准。

## 6. 归档

- 报告：`P5_B_ARCHIVE_ARC02_REPORT_2026-12-19.md`
- 哈希清单：`P5_B_FILES_2026-12-19.sha256`（本报告 + 3 份根文档 + `ARCHITECTURE.md` + P5-B 源码 15 个 + 测试/适配器 4 个）
- 源码工作树：`C://Users//shaoz//Desktop//re-loom//_pkg-build//p0a1//next-src-6d11c44`（`git worktree`，HEAD `98f1f18`，本批未 commit/push 源码）
- 归档仓库：`C://Users//shaoz//Documents//GitHub//my-misc-reloom`（本批 commit 见 git log）
