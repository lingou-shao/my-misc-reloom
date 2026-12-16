# P0-A1 定向修订报告（2026-12-15）

范围：只处理 P0-A1 独立审查提出的三项（威胁模型 / 拒绝与成功审计失败 / owner 检查与写入原子性）。
基线：`lingou-shao/my-misc-reloom` @ `98f1f1876091cb9ca16c358bdffa1cfdb6eef1fc`（工作树 `_pkg-build/p0a1`，`next-src-6d11c44/` 下）。
状态：**未 commit / 未 push / 未 merge / 未 tag**；未接入真实宿主认证；未实现 SQLite Repository；未改数据库 schema；未改 `tsconfig.json`；未开始 P0-A2。

---

## 1. 修改文件及理由（8 个，均在原允许清单内）

| 文件 | 修改内容 | 理由 |
|---|---|---|
| `src/domain/access.ts` | 文件头新增「威胁模型 / API 分层」；`issued` 与 `issueAccessScope` 注释改写 | 明确 WeakSet 只是防误用登记，**不防同进程代码主动调用签发函数**；明确公开 API / 内部模块 API / 测试专用 API 分层，以及信任边界（Host Adapter 是可信主体来源，工具参数不得成为主体来源） |
| `src/application/ports/authorizer.ts` | 文件头补威胁模型与 API 分层；`staticAuthorizer` 增加 `isTrustedScope(scope)` 前置校验 | `staticAuthorizer` 是测试专用 API，不得进入生产默认装配；且不得把伪造字面量「洗白」成可信 scope |
| `src/application/ports/memory-repository.ts` | `appendTurn` 与 `SessionOwnership` 注释补「归属可变性 / 无原子性 / 无幂等键」 | 明确 `ownerOf` 与写入非原子（TOCTOU）属已知缺口；列明生产接入前置条件 |
| `src/application/use-cases/record-turn.ts` | 新增 `withAuditCause`；`denied()` 审计失败时保留统一 `Unauthorized` 并标记 `auditFailed`；成功写入后审计失败时抛 `Unavailable` 并标出 `written: true` / `storedAt`；补充审计失败与原子性说明 | 按 `ports/audit.ts`「授权类操作审计失败即业务失败」既有契约：不吞审计异常、不改策略，同时避免审计异常掩盖授权拒绝、避免调用方把已写入误判为未写入 |
| `src/composition/container.ts` | 注释注明生产默认装配只用 `refusingAuthorizer`，本文件不导入 `contextAuthorizer` / `staticAuthorizer` | 明确 `staticAuthorizer` 不进入生产默认装配（无功能改动） |
| `src/index.ts` | 导出面注释改为「公开 / 内部 / 测试」三层并附边界声明 | 明确隐藏导出不是安全边界；公开面只含判定函数与 `refusingAuthorizer` |
| `src/application/services.ts` | 无新增改动（保留上轮 `sessionOwnership` 依赖面；本轮未动） | — |
| `test/ports.test.mjs` | 新增 5 个用例（详见 §2） | 覆盖威胁模型边界、拒绝审计失败、成功审计失败、重试重复写、TOCTOU 已知缺口 |

说明：`src/application/services.ts` 是上轮 P0-A1 的改动，本轮未再编辑；累计 diff 仍包含它。

---

## 2. 新增测试及结果（+5 用例，全部通过）

| # | 用例 | 验证点 | 位置 |
|---|---|---|---|
| 1 | 公开入口不导出 scope 签发能力；`staticAuthorizer` 只接受已签发 scope | `Object.keys(index)` 不含 `issueAccessScope` / `contextAuthorizer` / `staticAuthorizer`；伪造字面量传给 `staticAuthorizer` 抛 `Unauthorized`；默认装配 `authorizer.resolve` 抛 `Unauthorized` | `test/ports.test.mjs:498` |
| 2 | 拒绝审计失败时仍抛统一 `Unauthorized`，审计失败可见 | `denial instanceof Unauthorized`、`code=unauthorized`、文案不变；`details.sessionId` + `details.auditFailed=true`；`details.reason` 不对外；`cause` 保留审计异常；仓储 0 次、owner 查询仍发生 | `:530` |
| 3 | 写入已提交后审计失败：数据已写入，错误标出 `written/storedAt` | `Unavailable`、`code=unavailable`、`details.written=true`、`details.storedAt=4242`、`cause` 保留审计异常、`repository.appended.length===1` | `:558` |
| 4 | 写入后审计失败若直接重试会重复写入 | 第一次失败后 appended=1；关闭审计故障后重试 appended=2（特征化记录：当前契约无幂等键，未解决） | `:583` |
| 5 | `ownerOf` 与 `appendTurn` 之间非原子（已知缺口） | 模拟检查后归属从 Alice 翻转为 Bob，当前实现仍 append 1 次（特征化记录：`appendTurn` 不带 expected owner / 事务） | `:607` |

### 审计失败的最小修正（不改策略、不吞异常）

- **拒绝路径**（`record-turn.ts:98-108`）：原先审计 `record` 抛错会直接冒出，把 `Unauthorized` 拒绝决定掩盖成普通异常。现在 `denied()` 捕获审计异常后仍抛**同一个** `Unauthorized`（同文案「没有写入该会话的权限」），`details` 增加 `auditFailed: true`（仍只含 `sessionId`，不含 owner 或内部 reason），原始审计异常挂在 `cause` 上。
- **成功写入路径**（`record-turn.ts:151-176`）：`appendTurn` 后审计失败仍抛出（fail closed，遵循既有契约），但抛 `Unavailable`，`details` 显式包含 `{ sessionId, seq, storedAt, written: true }`，原始审计异常挂在 `cause` 上。防止调用方误以为未写入而重试。
- **未解决**：重试仍可能重复写入（无幂等键）；`appendTurn` 与审计不在同一事务。均为生产接入前置条件。

---

## 3. 验证（真实输出摘要）

| 检查 | 结果 |
|---|---|
| `node tools/build.mjs --check`（Node v22.23.4） | `✓ 类型检查通过（未写产物）` |
| `node tools/test.mjs`（Node v22.23.4） | `# tests 56 / # pass 56 / # fail 0`（6 个文件） |
| `node tools/test.mjs`（Node v24.22.1） | `ℹ tests 56 / ℹ pass 56 / ℹ fail 0` |
| `node tools/architecture.mjs` | `文件 32，依赖边 111 / ✓ 依赖方向、分层与无环检查通过` |
| `git diff --check` | 无空白错误 |
| 变异验证（临时改坏 `staticAuthorizer` 守卫） | `mut_exit=1`（测试变红）；还原后 56/56 |
| 禁用手段扫描 | 未引入 `any`、类型断言、`@ts-`/`eslint-disable`、空 `catch {}`（`import * as` 属正常语法） |
| 越界检查 | 修改文件 8 个，均在原允许清单内；旧仓库未改；`tsconfig.json` 未改 |

### 测试环境依赖（不在 diff 内，属工作树临时项）

1. 工作树根未跟踪 `package.json`：仅 `{"name":"my-misc-reloom","private":true,"type":"module"}`。原因：`my-misc-reloom` 快照无根 `package.json`，`tsconfig` 为 `NodeNext`，不加会报 `TS1287`（基线即如此）。**未改 `tsconfig.json`**。
2. 工作树根未跟踪 `node_modules/`：指向 `C:\Users\shaoz\Documents\GitHub\dsh-memory-loom\node_modules` 的 junction（只读复用 typescript / @types/node / cordis）。
3. 二者均不在 `git diff` 中；提交前应保持忽略或由仓库正式补 `package.json`。

---

## 4. 已实现 / 已测试 / 仅有契约 / 尚未实现（明确区分）

| 类别 | 内容 |
|---|---|
| **已实现** | 可信 scope 签发与 `isTrustedScope` 判定；`contextAuthorizer` / `staticAuthorizer` / `refusingAuthorizer`；`recordTurn` 五步写入边界校验与 fail-closed；拒绝审计；审计失败显式上报（拒绝路径不掩盖、成功路径标 `written`）；`refusingSessionOwnership`；默认装配拒绝实现 |
| **已测试** | 上轮 14 个 P0-A1 用例 + 本轮 5 个修订用例（共 56/56 通过；含 Node 22 与 24） |
| **仅有契约** | `SessionOwnership.ownerOf`（接口）、`MemoryRepository.appendTurn`（接口，无 expected owner / 事务 / 幂等键）、审计落库（仅 `InMemoryAudit`）、`HostAuthContext`→真实宿主认证的接线形状 |
| **尚未实现** | 真实宿主认证源接线；真实 `SessionOwnership` 数据源；`recordTurn` 生产调用方；SQLite Repository；工具注册；审计写 `audit` 表；归属检查与写入的原子事务；写入幂等；会话归属不可变机制 |

---

## 5. 未解决风险与生产接入前置条件

1. **宿主真实认证未接通**：`createLoomNext` 默认仍是 `refusingAuthorizer`；`host/dsh/plugin.ts` 未改，没有任何代码构造 `HostAuthContext`。`contextAuthorizer` 只是接入用实现，不是「已接通」。
2. **真实 `SessionOwnership` 未实现**：仅接口与默认 `refusingSessionOwnership`（每次抛 `Unauthorized`）；`recordTurn` 在 `src/` 内无生产调用方。
3. **TOCTOU：归属检查与写入非原子**（已特征化测试，未解决）：旧版会话归属可变（`src/engine/store.ts:621-628` rebind，`src/engine/roles.ts:135` 合并改绑）。当前 `appendTurn(turn)` 不带 expected owner，接口无事务/条件写。生产前置（二选一）：
   - 仓储提供单事务「按 expected owner 条件追加」（如 `appendTurnIfOwned(turn, expectedOwner)`）；或
   - 明确会话归属不可变并以约束/守卫强制（改绑时旧归属写入必须失败）。
4. **写后审计失败可导致重复写入**（已特征化测试，未解决）：仓储无幂等键，调用方重试会重复 append。生产前置：写入 + 审计同事务，或 `appendTurn` 支持幂等键/去重（`(sessionId, seq)` 唯一约束或结果可查询）。
5. **同进程签发边界**：能深层 import `domain/access.js#issueAccessScope` 的代码仍可签发可信 scope——文档已如实声明，不声称 WeakSet 能防住。真正的边界依赖 Host Adapter 作为唯一主体来源。
6. **`__untrusted__` 占位主体**：不可信 scope 的拒绝审计使用它；仅诊断用途，未做特殊清洗。
7. **输入形状校验在授权之后**：`seq` / `turn` 非法抛 `DataCorruption` 且不写审计（沿用上轮行为，本轮未改）。

---

## 6. HEAD / 工作树 / Diff

- 工作树 HEAD：`98f1f1876091cb9ca16c358bdffa1cfdb6eef1fc`
- `git status --porcelain`（工作树根）：
  ```
   M next-src-6d11c44/src/application/ports/authorizer.ts
   M next-src-6d11c44/src/application/ports/memory-repository.ts
   M next-src-6d11c44/src/application/services.ts
   M next-src-6d11c44/src/application/use-cases/record-turn.ts
   M next-src-6d11c44/src/composition/container.ts
   M next-src-6d11c44/src/domain/access.ts
   M next-src-6d11c44/src/index.ts
   M next-src-6d11c44/test/ports.test.mjs
  ?? node_modules/
  ?? package.json
  ```
- 完整累计 diff（相对基线 `98f1f18`，含上轮 P0-A1 与本轮修订）：`C:\Users\shaoz\Desktop\re-loom\P0_A1_REVISION_DIFF_2026-12-15.diff`（1,147 行）。
- 旧仓库 `dsh-memory-loom` 本次未做任何写入（其当前 HEAD 非本任务改动）。

---

## 7. 结论

三项审查发现均已处理到「实现 + 测试 + 如实记录缺口」：
1. 威胁模型与 API 分层已在 3 个源码文件写明；`staticAuthorizer` 增加可信 scope 校验并明确不进入默认装配。
2. 审计失败行为已最小修正并有 4 个测试覆盖（拒绝不掩盖、成功可判已写入、重试重复、原因不泄露）。
3. 归属可变与无原子性已如实记录为**未解决**的生产接入前置条件，并有特征化测试；未声称解决。

等待独立复审。未 commit / push / 未开始 P0-A2。
