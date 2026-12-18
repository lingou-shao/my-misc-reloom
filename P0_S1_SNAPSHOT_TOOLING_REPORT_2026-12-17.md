# P0-1 行为快照工具与 fixture 报告（2026-12-17）

> 批次：`P0-1`（对应 `REFACTOR_MASTER_PLAN_2026-12-17.md` §5 与 `P0_BEHAVIOR_SNAPSHOT_SPEC_2026-12-17.md`）
> 状态：候选金标准 `gv=candidate` 已生成；`P0-2`（冻结 v1、`G-03` 白名单签认、并入回归入口）尚未开始。
> 范围：工作树根**仅新增** `_pkg-build/p0a1/snapshot/**`；未改 `next-src-6d11c44/src|test`、未改旧仓库任何文件、未写旧库/用户库、未 commit / push / reset / stash。

---

## 1. 交付物与哈希

| 交付物 | 路径（`C:\Users\shaoz\Desktop\re-loom\`） | 规模 | sha256 |
|---|---|---|---|
| 本报告 | `P0_S1_SNAPSHOT_TOOLING_REPORT_2026-12-17.md` | — | — |
| 批次起始基线 diff（相对 HEAD 累计） | `P0_S1_BASELINE_BEFORE_2026-12-17.diff` | 2001 行 | `b77e09881f1365fcdc3ae7f4ded310a6ba7b6f9a521b82e03c0d391db919d89b` |
| 最终 diff（新增 `snapshot/` 文本文件） | `P0_S1_FINAL_DIFF_2026-12-17.diff` | 3182 行 | `b1306407b493a89294e9cddd638a0bb17491f53cc528f76137846b64fb78ec7e` |
| `snapshot/` 全量文件哈希清单 | `P0_S1_SNAPSHOT_FILES_2026-12-17.sha256` | 188 文件 / 666624 字节 | `10d55cb3b091ab85f4da295291376a6d61a5de843d4375d51cc7b1bfa831a28a` |
| 候选金标准 manifest | `_pkg-build/p0a1/snapshot/golden/manifest.json` | 56 用例 | `8db9ef862de704fd9e4c0de69cd2aef3237ce5b052a76ca10f8eafe2918148f4` |
| T3 结构化搜索序列 | `.../snapshot/golden/search-sequences.json` | 271 行 | `db209afedbbfcaae8b6fc1987daa2f0aa636c973774de4f06788061d49a8e313` |
| T5 提示块元数据 | `.../snapshot/golden/prompt-surface.json` | 2586 字节 | `5926002ec0cafdabb8b260ca46f4a42d16e43d751749ab444e9c01ebab2cde0e` |
| 固定用例集 | `.../snapshot/cases/cases.json` | 56 用例 | `d38d3afc932a3671a818378bb7d26f63f7e4e4a3a9c45c0be719509f34d9dd76` |
| 白名单草稿 | `.../snapshot/allowlist.json` | 6 条（全部待签） | `801086f0910e1f2837106248fe6d531441ee09f652e7fc89e0ef60c3ba303f3f` |
| v12 fixture | `.../snapshot/fixture/base.db` | 401408 字节 | `7dcf2c302bf6e31da2c9848c7b54e9656641ab8d7d506636815744d23a43cf7f` |
| 旧版入口（未改） | `C:\Users\shaoz\Documents\GitHub\dsh-memory-loom\lib\index.js` | — | `8deddd2b9cf6bc6bc0c436b977b4d9a509d4a77c7796bee3dad83ca4e66af462` |

说明：

- `P0_S1_BASELINE_BEFORE_2026-12-17.diff` 是开工时工作树相对 HEAD `98f1f187…` 的累计 diff（15 个已修改受跟踪文件，2001 行），本批未改其中任何文件；最终相对该基线的受跟踪文件 diff 为空。
- `P0_S1_FINAL_DIFF_2026-12-17.diff` 因此只包含新增 `snapshot/` 的 16 个文本文件（README、record/verify、adapters、lib、cases、fixture/README、fixture/seed、allowlist）；候选金标准 171 个文件由 `record.mjs` 确定性生成（见 §1 哈希与 §3），二进制 `fixture/base.db` 不入文本 diff，哈希见上表及 `P0_S1_SNAPSHOT_FILES_2026-12-17.sha256`。
- `snapshot/` 共 188 文件 = 非 golden 17 文件 + `golden/` 171 文件（56 用例 × 3 文件 + `manifest.json` + `prompt-surface.json` + `search-sequences.json`）。

### 与规格 §5.1 / §5.4 的差异说明（均为增量、显式声明）

1. `golden/prompt-surface.json`：记录 T5 五块及会话块的注册元数据（`kind: section|context`、`order`、`required`、`interpolate`、`concatIndex`、`concatOrder`），满足规格 §4.3「记录块文本、类型、`required`、顺序键值、最终拼接顺序」。`result.json` 保持固定字段集不变。
2. `golden/search-sequences.json`：满足 T3「另记录结构化序列」；由 `parseSearchSequence` 从返回文本抽取，原文仍逐字留在 `output.txt`。
3. `manifest.json` 在 §5.4 字段外增记：`legacyLibSha256` 已含、`nodeVersion`（总计划验收 ③ 要求记录 Node 版本）、`promptSurfaceSha256`、`searchSequencesSha256`。跨 Node 比较时仅 `nodeVersion` 不同（见 §3.3）。
4. `result.json.effectsSha256` 恒为 `effects.json` 文件哈希（非变更用例文件内容为 `{"mutated":false}\n`）；规格 §5.3「无则 null」按「无 `effects.json` 时 null」解释，本实现恒写 `effects.json`。
5. 块用例 `result.json` 的 `tool` 记作 `prompt:<blockName>`、`args` 记作 `{block}`；`llmCalls` 本批全部为 `[]`（旧版路径未触发模型调用；LLM 桩仍按要求安装并记录）。
6. `manifest.json` 的 `allowlistSha256` 只作录制时溯源；`verify` 不把它当相等门禁（否则 `G-03` 签认白名单将被迫重录 golden，违反规格 §8 更新流程）。

---

## 2. Fixture 来源、脱敏声明与覆盖矩阵

### 2.1 来源与脱敏

- 来源采用规格 §3.1 第 2 类：**合成种子库**，非旧仓库样本库、非真实用户库。
- 生成脚本：`snapshot/fixture/seed.mjs`（先以旧版 `lib/index.js` 在临时目录建出自身 v12 schema 与预置行，再清空全部产品/运维表写入手工编排的合成行，重建 4 张 FTS，`PRAGMA wal_checkpoint(TRUNCATE)` 后复制为单文件）。
- 脱敏声明：全部文本（人名「阿林/阿周/陈姐/小吴/小辛」、杭州出差、香菜过敏、看房、健身年卡、婚礼、咖啡等）为手写合成语料，**不含任何真实用户数据**，无需额外脱敏。
- 可复现验证：`node snapshot/fixture/seed.mjs --legacy <旧仓库>/lib/index.js --out <tmp>/reseed.db` 实测输出 `bytes=401408, sha256=7dcf2c30…, user_version=12, tables=28`，与入库 `base.db` 逐字节相同。
- 只读使用：`record`/`verify` 只 `readFileSync` 复制 fixture 到临时目录，SQLite 只打开副本（`inspectFixtureCopy`）；录制前后 sha256 校验一致；fixture 目录仅 `base.db、seed.mjs、README.md`，无 `-wal`/`-shm` 残留。

### 2.2 覆盖矩阵（规格 §3.1 形状 × fixture × 用例）

| 形状 | fixture 实际内容 | 对应用例 |
|---|---|---|
| 身份 | `master`（主人, role=master）、`id-lin`（friend/阿林）、`id-zhou`（`merged_into=master`, status=merged）、`id-chen`（visitor/pending_review + claim#1「陈姐」）、`id-wu`（visitor）、`id-xin`（friend，空） | T1-IDENT-01/02/03、T1-PROF-01/02、T1-SRCH-07/09、T2 |
| 会话 | `s-master`(master,5 轮)、`s-lin`(id-lin,2 轮)、`s-mixed`(会话身份 master，L0 13-14 属 id-lin、15-16 属 master)、`s-wu`(id-wu)、`s-chen`(空)、`s-new`(id-xin)；另有未整理 L0 尾（5,6,19,20 与 11,12） | T1-EXP-09（跨身份 L0）、T1-EXP-05、T1-INDEX-02、T2-BLOCK-04 |
| facts | 1–12：含 pinned、未 pinned、tags/aliases、`source_ids`；#1 杭州出差（pinned/quote verified）；#2 香菜过敏；#3 未到期 plan（quote verified）；#4 已到期 plan（expires 01-07 23:59:59.999）；#5 plan 带 `pendingDue` 01-26（时间待确认）；#6 superseded 且 `memory_edges` 6→7 SUPERSEDES；#7 能吃辣；#8/9 属 id-lin；#10 promisor=assistant 推断；#11 evidence 空对象；#12 quoteVerified=false | T1-SRCH-01/03/11/12、T1-EXP-02/03/04、T1-SETTLE-01、T1-RESOLVE-01、T1-FORGET-01/02、T1-WRITE-* |
| preferences | P1 晚上十点后…、P2 备注不要香菜、P3 咖啡只喝无糖、P4 属 id-lin | T1-SRCH-01/10、T1-EXP-10、T1-FORGET-02、T1-HAND-01 |
| 事件/日记/叙事/印象 | events E1–E7 + event_facts、diary 1–2、narrative 1、impressions master/id-lin | T1-EPIS-01/02、T1-PROF-01、T2 |
| ARC 归档 | `arc_event` seq 1–6（s-master：user/assistant/tool call/result）、`arc_ref` id=1 active + digest、`arc_l0`、`arc_tool` call-fixture-1 | T1-EXP-06/07（A1 首段与 offset=120 分页）、T2-BLOCK-01、T5-PROMPT-04 |
| 人设 | `persona_zones`（identity/boundaries 锁定区与普通区）、`persona_overlays`（id-lin relationship） | T1-PERS-01/02、T1-HAND-01、T5-PROMPT-03、T2-BLOCK-04 |
| 文档/链接 | `loom_docs` D1「杭州出差清单」、D2「旧整理稿」（孤儿）；`loom_links` F1→D1、E99→D2 | T1-EXP-04（F1 走文档分支）、T1-PACK-01、T1-INDEX-01 |
| 到期/时间待确认 | facts #3/#4/#5（含 `pendingDue`、`ttlPhrase`）、`l0_due` 行 | T1-SRCH-11、T1-SETTLE-01、T1-RESOLVE-01、T2-BLOCK-01/03 |
| 身份认领 | `identity_claims` id=1（claimant s-chen、claimed_identity=null、pending） | T1-IDENT-03 |
| 元信息 | `meta.runtime.version=0.2.79`、meta 行（旧版 bootstrap 产生） | T1-DOC-01、全部用例 config 基准 |

### 2.3 fixture/覆盖的已知缺口

- **「已被更新」措辞**：旧版仅在 `memory_search` 命中 superseded 行时追加；本 fixture 的搜索路径过滤 superseded（#6 不出现在任何查询结果），故未触发。未删用例，也未改 fixture 去强凑；记为覆盖说明。
- **混合会话整链路整合**（`pendingL0 → toTurnUnits → consolidateSession`）：P0-1 工具面不可达（`S-09` 待定；规格 §9 第 7 项另测）。
- **同一 session 换绑 identity**：绑定发生在宿主会话事件层，P0-1 工具调用面不可达；无对应 T1 用例。
- **工具描述文案**：P0-1 快照对象为工具返回、记忆块、提示块；工具 description 未采集（若 P6 需要须新增快照对象/决定）。

---

## 3. 用例集、录制与验证结果

### 3.1 用例集（`cases/cases.json`，56 条）

| 层 | 条数 | 覆盖 |
|---|---|---|
| T1 | **45** | 17 工具全部覆盖：`memory_search` 12、`memory_expand` 10、`memory_profile` 2、`memory_persona` 2、`memory_identity` 3、`memory_doctor` 1、`memory_attribution` 1、`memory_handoff` 1、`memory_episodes` 2、`memory_write` 2、`memory_forget` 2、`memory_settle` 1、`memory_resolve` 1、`memory_pack` 1、`memory_index` 2、`memory_import` 1、`memory_demo` 1 |
| T2 | **4** | T2-BLOCK-01（s-master 全量八区可见内容）、02（s-new 空/新人设）、03（`retrieval.budgetTokens=200,hardCapTokens=200` 收紧预算触发截断/降级）、04（s-lin：关系 overlay、混合会话、非 master 场景） |
| T5 | **7** | 5 块：T5-PROMPT-01 protocol、02 index-protocol、03 persona:s-lin、04 hooks:s-master、05 memory:s-master；2 改写：T5-PREFIX-01 protocol(`toolPrefix=loom_`)、T5-PREFIX-02 memory(`toolPrefix=loom_`) |
| 合计 | **56** | 规格下限：T1 ≥40（17 工具）、T2 ≥4、T5 5 块 + ≥2 改写，均满足并超出 |

- T3：12 条 `memory_search` 用例中 11 条返回型全部抽取结构化序列写入 `golden/search-sequences.json`（1 条 T1-SRCH-07 为拒绝异常，无输出文本，记 `thrown.json`）。已抽序列摘要：SRCH-01 `F2,E4,P2`、02 `F1,E1,L1-2`、03 `F4`、04 `[]`、05 `F11`、06 `F8,E2`、08 `F9,E5,L11-12`、09 `L17-18`、10 `F2,E4,P2,L3-4`、11 `F3,E3`、12 `F11,F10,F12,F7,F1,F2,E4,E7,E3,E6,E1`。
- T4：**19 条**用例产生写入副作用（`effects.mutated=true`），逐条记录受影响表和变更行 dump；其余 **37 条**为 `{"mutated":false}`（含 T1 读类、T2-BLOCK-02、protocol 块等）。写入用例：T1-EXP-06/07（`arc_ref.last_read_at`）、T1-PERS-02（persona_zones/persona_history）、T1-IDENT-03（identities/identity_claims）、T1-WRITE-01/02（facts）、T1-FORGET-01（facts 软删）、T1-FORGET-02（preferences 硬删）、T1-SETTLE-01（facts）、T1-RESOLVE-01（facts×2）、T1-PACK-01（loom_docs/loom_links/loom_hooks）、T1-INDEX-01/02（loom_hooks，view 触发驻留状态）、T2-BLOCK-01/03（facts/l0_due 检索状态）、T2-BLOCK-04（l0_due）、T5-PROMPT-04（loom_hooks）、T5-PROMPT-05（facts/l0_due）、T5-PREFIX-02（facts/l0_due）。
- 异常用例 1 条：T1-SRCH-07（非 master 传 `identity=master`）→ `thrown.json` `{"message":"memory-loom: 只有主人可以做这个操作","name":"Error"}`。
- T5 提示块注册元数据（`prompt-surface.json`）：`protocol`(section, order=930, required=null)、`index-protocol`(section, 935, null)、`persona:*`(section, 10, null)、`hooks:*`(context, 895, required=true)、`memory:*`(context, 900, required=true)，均 `interpolate=false`；`concatOrder` 按声明 `order` 升序、同名次按 name 排序记录（示意：persona 10 → hooks 895 → memory 900 → protocol 930 → index-protocol 935；宿主实际合并逻辑未在本批运行，顺序键值已完整留档）。
- 每条用例字段超集：`id, layer, kind, tool|block, args, session, config?, setup?, precondition, expectMutating, expectedStatus, notes, relatedDecisions`；实测 `expectMutating` 与 `expectedStatus` 逐条与录制结果一致（0 不一致）。

### 3.2 Node 22.23.4（默认）

```text
record (out=golden):
recorded 56 cases -> ...\p0a1\snapshot\golden
node 22.23.4 | fixture 7dcf2c30… (user_version 12) | legacy 8deddd2b…

确定性（--out snap-a / snap-b 各录一次 + 与 snapshot/golden 比较）:
N22_TWO_RUNS_AND_GOLDEN_IDENTICAL   （diff -r 无任何差异：56 用例全部文件、manifest.json、
                                     prompt-surface.json、search-sequences.json 逐字节相同）

verify 全量（旧版自身）:
PASS prompt-surface.json (block kind/order/required + concat order)
PASS search-sequences.json (11 cases)
summary: pass=56 allowed=0 allowed-pending=0 fail=0      exit=0

verify --only T1-SRCH-01,T1-EXP-09:
summary: pass=2 allowed=0 allowed-pending=0 fail=0 pending=54   exit=0
```

### 3.3 Node 24.22.1（`C:\Program Files\nodejs\node.exe`）

```text
record --out snap-n24:
recorded 56 cases | node 24.22.1 | fixture 7dcf2c30… | legacy 8deddd2b…
diff -r -x manifest.json snap-n24 snapshot/golden → 无差异（所有用例文件、
  prompt-surface.json、search-sequences.json 与 Node 22 逐字节相同）
manifest 字段对比：唯一差异为 nodeVersion（"22.23.4" vs "24.22.1"）
verify 全量（Node 24 执行）:
PASS prompt-surface.json (block kind/order/required + concat order)
PASS search-sequences.json (11 cases)
summary: pass=56 allowed=0 allowed-pending=0 fail=0      exit=0
```

结论：Node 22/24 无 runtime-sensitive 行为差异；`manifest.nodeVersion` 记录录制所用 Node（规格 §5.4 无该字段，按总计划验收 ③ 增记）。Node 24 录制仅该字段不同，不是输出差异。

### 3.4 白名单机制自测（临时副本，不改正式 golden）

| 场景 | 期望 | 实测 |
|---|---|---|
| 差异且无白名单条目 | exit 1 | `FAIL T1-SRCH-01 …` `exit=1` |
| 差异 + 未签条目（无 approvedBy/On） | exit 1 不放行 | `… allowlist entry pending sign-off (S-07); unsigned entries never allow` `exit=1` |
| 差异 + 已签且 `newExpectedSha256` 命中实际输出 | exit 0 | `ALLOWED T1-SRCH-01 — decision S-07` `exit=0` |
| 差异 + 已签但 `newExpectedSha256` 不匹配 | exit 1 | `… newExpectedSha256 mismatch` `exit=1` |
| `--impl snapshot/adapters/next.mjs`（占位） | 不得伪通过 | 抛 `SNAPSHOT_NEXT_UNAVAILABLE`，`exit=2` |

---

## 4. 白名单草稿（全部待 `G-03` 签认，当前均未生效）

`snapshot/allowlist.json` 草稿 6 条，均带 `caseId`、`decisionRef`、`oldSha256`（旧版输出哈希）、`reason`、`status: draft-pending-G-03`；均**缺** `approvedBy/approvedOn/newExpectedSha256`，`verify` 实测不会据此放行。

| caseId | decisionRef | oldSha256 | 候选依据 / 状态 |
|---|---|---|---|
| T1-EXP-09 | `A-02` | `0386e3631789…` | 跨身份 L0 展开：master 展开混合会话中 id-lin 的 L13 被返回；新版应拒绝/空结果/缺口提示（可能需新增决定或明确 A-02 授权范围）——**待 G-03 逐条签** |
| T1-EXP-02 | `S-07` | `7b461e6a6c5c…` | E 引用展开完整性/拒绝口径候选（S-07 未定；未签不放行） |
| T1-EXP-03 | `S-07` | `bc28e7091b82…` | F 引用只返事实文本旧口径候选 |
| T1-EXP-04 | `S-07` | `c086bc054e0e…` | F 引用经 `loom_links` 展开文档旧口径候选 |
| T1-EXP-05 | `S-07` | `369583f19811…` | T 引用（最近未整理轮次）旧口径候选 |
| T1-SRCH-07 | `A-02` | `75c05319031e…` | 非 master 跨身份查询旧版拒绝文案/错误类型（新版授权层可能为 `Unauthorized`） |

规格 §7.2 其余候选类别在本批的落点（据实说明，不凭空造条目）：

- **同一 session 换绑 identity**（`A-01`）：无 P0-1 工具面用例，无条目。
- **未认领/空主体回落 master**（`A-02`）：实测 `s-chen`(pending_review) 检索返回「没有找到相关记忆。」、画像按自身 `访客-陈` 输出，**未观察到回落 master**，无差异候选条目。
- **混合 session 整合**（`S-09`）：工具面不可达，**阻塞**，不写死。
- **`eventQuote` 不再追加原话**：所有搜索用例默认 `eventQuote=0`，未出现追加原话差异，无条目。
- **工具描述/文案修正**：P0-1 未采集工具描述，无条目。

---

## 5. 确定性 / 未稳定项

- `unstable` 表：**空（0 条）**。56 条用例在 Node 22 双录、Node 24 单录（最终 golden 由 Node 22 双录产生）及跨 Node 比较均为确定性输出。
- 固定环境措施：固定时钟（`Date` 子类，`Date.now()` / `new Date()` 固定；带参构造与 `Date.parse/UTC` 保留）；`process.env.TZ=Asia/Shanghai`；locale `zh`；仅对旧版 bundle 路径生效的 `node:fs` loader hook 钉死临时目录 stat mtime（供 `memory_doctor`）；60s 定时器被捕获不启动；最小 fake 宿主不提供 `ctx.provide`（doctor 固定输出 `unsupported-host`）；LLM 桩固定文本。
- 唯一归一化：runner 自建临时目录路径（3 种写法）→ `<TMPDIR>`；写入 `manifest.normalization`。未做任何空白/标点/日期/换行/排序归一化。

---

## 6. 未覆盖项与风险

- **规格 §9 未覆盖（不在快照内，必须另测）**：农历/节气/节日日期、钟点规矩、日记镜像、快照备份、`loom_docs` 孤儿 gc、人设锁定/`E-10` overlay 静默丢失、混合身份整合全链路、`memory_forget` 恢复→硬删全生命周期、导入多分支、Windows 专属行为（`E-06`）、100+ 配置键（尤其 `S-05` 的 42 个 `retrieval.*`）、归档 ARC 不可达内部不变量、向量/Embedding（`R-01` 暂缓）。快照全绿不能宣称这些已覆盖。
- **fixture 过小/假等价风险**：fixture 为最小合成库（6 身份/6 会话/12 facts 等），只覆盖代表性形状；不覆盖真实世界长会话、多用户规模、所有过期边界、所有状态组合（如搜索 superseded 措辞不可达）。56 条是回归底线，不是等价证明。
- **时间边界风险**：固定时钟仅覆盖 `2026-01-15`（Asia/Shanghai 12:00）及固定的相对日期解析，跨月/跨年/闰年/农历边界未验证。
- **平台风险**：本批仅在 Windows（Git Bash 调用 Node 22.23.4 / 24.22.1）实测；Linux/macOS 或其它 Node 版本未运行；`E-06`（Windows CI）仍待定。
- **提示块拼接顺序**：`concatOrder` 由声明的 `order` 推导（同名次按 name），宿主真实拼接未在旧版环境中执行，顺序规则已在 `prompt-surface.json` 显式注明。
- **白名单膨胀风险**：当前仅 6 条草稿且全部待签；`G-03` 签认时须逐条复核，不允许通配或自动生成。
- **P0-2 前置**：金标准仍为 `candidate`，未冻结 `v1`；`G-03` 签认、全量回归入口接线未做。

---

## 7. 源码安全与工作树状态证据

| 项 | 开工前/后 | 结果 |
|---|---|---|
| 工作树 HEAD | `98f1f1876091cb9ca16c358bdffa1cfdb6eef1fc` | 未变 |
| 受跟踪改动 | 15 个文件（P0-A1/B/C 累计） | 未改；`git status --short` 仅原有 15 M + 未跟踪 `test/logging.test.mjs`、`node_modules/`、`package.json`、新增 `snapshot/` |
| 基线 diff 复算 | `git diff` 重生成 `P0_S1_BASELINE_BEFORE` | 一致；`git diff --check` 通过 |
| `next-src-6d11c44/src|test` 最新 mtime | 2026-12-17 20:32（早于 snapshot 创建） | 无任何 `src/`/`test/` 文件在 fixture 生成后修改（newer 计数 0） |
| 旧仓库 HEAD / 状态 | `cbe5ab806a13e4fe2d61ef8b8295aa0c6d4e37ba` / clean | 未改；`lib/index.js` sha256 `8deddd2b…` 未变 |
| fixture `base.db` | sha256 `7dcf2c30…` | 录制/验证前后一致，无 sidecar 文件 |
| 旧版访问范围 | 只读 import `lib/index.js` | 未对旧仓库/用户库开写连接；写测试仅发生临时副本并随用例删除 |
| 禁止操作 | — | 未 commit、未 push、未 reset、未 stash |

---

## 8. P0-1 验收对照（总计划 §5 + 规格 §6.2 适用项）

- [x] ① `record.mjs` 连跑两次输出字节一致（Node 22.23.4，含 manifest）；
- [x] ② T1 固定输入 45 条（≥40）且 17 工具全覆盖；T2 4 场景（≥4）；T5 5 块 + 2 `toolPrefix` 改写；
- [x] ③ `manifest.json` 记录 fixture sha256、旧版 `lib/index.js` sha256、固定时钟/时区/locale、Node 版本、逐用例 output/result/effects sha256、allowlist/提示块/搜索序列 sha256；
- [x] ④ `verify.mjs --impl <旧版 lib/index.js>` 0 差异（56/56，exit 0；`--only` 分阶段验证 2/2 + 54 pending，exit 0）；
- [x] ⑤ 白名单草稿 6 条，每条带决定编号与待签状态（未签不放行已实测）；
- [x] ⑥ Node 22.23.4 与 24.22.1 均执行：录制输出除 `manifest.nodeVersion` 外一致；两版 Node 下 `verify` 均 56/56 通过。

**未做（属 P0-2 或需额外指示）**：冻结 `goldenVersion: v1`、`G-03` 签认、补 `newExpectedSha256`、写入 P6 全量回归门禁、证据上传归档到 `my-misc-reloom`（本批未收到上传指示，全部交付物已在本地 `C:\Users\shaoz\Desktop\re-loom\` 就绪）。
