# P0-A1 可信授权与会话写入边界加固 · 实施报告（2026-12-15）

> 仓库：`lingou-shao/my-misc-reloom`　基线 commit：`98f1f1876091cb9ca16c358bdffa1cfdb6eef1fc`
> 工作树：`C:/Users/shaoz/Desktop/re-loom/_pkg-build/p0a1`（`git worktree add --detach 98f1f18`）
> 状态：**仅本地修改与验证，未 commit、未 push、未 merge、未 tag**

## 0. 先声明两个未具备的前置条件（生产集成未完成）

| 前置条件 | 现状 | 本批做了什么 |
| --- | --- | --- |
| 宿主真实认证来源 | **未确认、未接通** | 只提供 `contextAuthorizer`（从 `HostAuthContext` 签发）与 `refusingAuthorizer`（默认拒绝）；`createLoomNext` 默认仍是 `refusingAuthorizer`；`host/dsh/plugin.ts` 未改，也没有把任何真实 subject 填进 `HostAuthContext` |
| 真实 `SessionOwnership` 数据源 | **未实现** | 只定义端口 `SessionOwnership.ownerOf` 与默认 `refusingSessionOwnership`（每次抛 `Unauthorized`）；`createLoomNext` 默认装配它；没有任何 SQLite / 会话表实现 |

**因此：本批是"契约 + 校验 + 测试"的收紧，不是生产可用。** 目前若有人装配 `recordTurn`，除非同时注入真实 `ownership` 与可信 `scope`，否则一律 fail closed。 `src/` 内**没有任何生产代码调用 `recordTurn`**（工具未注册、宿主事件未订阅），§9 列了接线缺口。

## 1. 基线与工作树

| 项 | 值 |
| --- | --- |
| 工作树 HEAD | `98f1f1876091cb9ca16c358bdffa1cfdb6eef1fc`（detached，等于 `origin/main`） |
| 修改前基线 | `git diff HEAD` 为空（除未跟踪测试环境文件，见 §8） |
| 修改后 `git status` | 8 个 `M`（全部在允许清单内）+ 2 个未跟踪本地测试环境项 |
| 旧仓库 `dsh-memory-loom` | 未触碰（`git status` 干净） |
| `tsconfig.json` | 未修改 |

修改前基线复跑：`build --check` 通过、`build` 64 文件、`architecture` 32 文件 / 107 边 / 0 违规、`test` 37/37。

## 2. 实际修改文件清单（8 个，与允许清单逐一对应）

| 文件（相对工作树根） | 改动量 | 内容 |
| --- | --- | --- |
| `next-src-6d11c44/src/domain/access.ts` | +75 | 可信 scope 签发登记（WeakSet + 私有符号位 + freeze）、`isTrustedScope`、`mayRead/mayWrite/assert*` 先查可信性 |
| `next-src-6d11c44/src/application/ports/authorizer.ts` | +77/-13 | 新 `contextAuthorizer`（空主体拒绝），`staticAuthorizer` 改为重新签发，`canRead` 改走 `mayRead` |
| `next-src-6d11c44/src/application/ports/memory-repository.ts` | +24/-2 | `SessionOwnership` 契约补注释 + `refusingSessionOwnership` 默认拒绝实现 |
| `next-src-6d11c44/src/application/services.ts` | +4/-1 | `LoomServices.sessionOwnership` |
| `next-src-6d11c44/src/application/use-cases/record-turn.ts` | +84/-7 | 写入边界 5 道检查、owner 查询 fail-closed、拒绝审计、统一不泄露错误 |
| `next-src-6d11c44/src/composition/container.ts` | +5 | `AdapterOverrides.sessionOwnership`，默认 `refusingSessionOwnership` |
| `next-src-6d11c44/src/index.ts` | +18/-4 | 公开面：加 `isTrustedScope` / `SessionOwnership` 类型 / `refusingSessionOwnership`；**移除 `staticAuthorizer` 公开导出**（理由见 §3） |
| `next-src-6d11c44/test/ports.test.mjs` | +323/-8 | 既有 11 个用例适配可信 scope + 14 个 P0-A1 用例 |

`git diff --name-only` 恰为以上 8 个；无范围外文件。

## 3. 拟采用（并已实现）的可信授权机制与接口变化

### 3.1 AccessScope 的可信性（运行期 + 编译期 + 导出面）

1. `domain/access.ts` 模块私有 `const issued = new WeakSet<object>()`；只有 `issueAccessScope()` 能 `add`。签发时 `Object.freeze`。
2. `isTrustedScope(value: unknown)` 检查对象身份而非外形：普通字面量、`{ ...scope }` 展开副本都不在 `issued` 里 → `false`。
3. `mayRead / mayWrite` 对不可信 scope 返回 `false`；`assertMayRead / assertMayWrite` 抛 `Unauthorized`。
4. `AccessScope` 接口增加**未导出的** `unique symbol` 位 `[scopeBrand]: true`，TypeScript 侧也无法用字面量拼出 `AccessScope`。
5. **`issueAccessScope` 不从 `src/index.ts` 导出**；`contextAuthorizer` / `staticAuthorizer` 也**不再从 `src/index.ts` 导出**（只保留模块路径导入给 Host Adapter 接入与测试）——公开导出等于给所有调用方发一枚伪造入口。`index.ts` 顶部有注释说明。
6. 边界（已写入注释，不夸大）：同进程 JS 无密码学隔离，能深层 import `dist/domain/access.js` 的代码仍可调 `issueAccessScope`。真正的信任边界是 Host Adapter 持有的 `Authorizer`；本批**未接入**。

### 3.2 Authorizer 接口变化

- 接口签名不变：`resolve(context: HostAuthContext): AccessScope`、`canRead(scope, owner): boolean`。
- 新增 `contextAuthorizer()`：`subject` 为空/空白 → `Unauthorized`；`sessionId` 只接受 `null` 或非空字符串；`isMaster` 只认 `HostAuthContext.isMaster === true`；只读这四个字段（工具参数里的同名字段不在入参类型里，也不会被读取）。
- `staticAuthorizer(scope)` 改为用入参字段**重新签发**（不原样返回），`canRead` 改调 `mayRead`（不再自己写 `current.isMaster || identityId===owner`）。
- `refusingAuthorizer` 语义不变。

### 3.3 SessionOwnership 与依赖面

- `SessionOwnership` 从"只在文件尾定义"变成被服务面与写入链路消费：`LoomServices.sessionOwnership`、`AdapterOverrides.sessionOwnership`、`RecordTurnDeps.ownership`（**必填**，编译期保证不会漏）。
- 默认 `refusingSessionOwnership(reason)`：`ownerOf` 每次抛 `Unauthorized`（fail closed），不是返回 null 的"空实现"。

### 3.4 `recordTurn` 的写入边界（顺序即防线）

`recordTurn(deps, turn)` 在任何 `repository.appendTurn` 之前依次执行：

| 步骤 | 检查 | 失败处理 |
| --- | --- | --- |
| 1 | `isTrustedScope(scope)` | denied(`untrusted-scope`, actor=`__untrusted__`) |
| 2 | `scope.sessionId !== null` | denied(`missing-session`) |
| 3 | `sameSession(scope.sessionId, turn.sessionId)` | denied(`session-mismatch`) |
| 4 | `sameIdentity(scope.identityId, turn.identityId)` | denied(`identity-mismatch`)（master 同样不行） |
| 5 | 形状：`seq` / `turn` 非负整数 | `DataCorruption`（不是安全拒绝，但也早于仓储） |
| 6 | `await deps.ownership.ownerOf(turn.sessionId)` | 抛错 → denied(`ownership-query-failed:<code>`)；`null` → denied(`session-not-found`)；非本人 → denied(`session-owner-mismatch`) |
| 7 | `repository.appendTurn(turn)` | — |
| 8 | 成功审计 `outcome: "ok"` | — |

- **拒绝审计**：`denied()` 先 `audit.record({ action: "turn.record", outcome: "denied", actor, at: clock.now(), target, detail: { reason } })` 再抛错；actor 用可信 scope 的 `identityId`，不可信 scope 用 `toIdentityId("__untrusted__")` 占位，绝不采用不可信 scope 里的字段。
- **不泄露**：对外统一抛 `Unauthorized("没有写入该会话的权限", { sessionId })`——"会话不存在"与"属于他人"文案/details 完全相同，owner 身份不进入错误也不进入审计 detail。

## 4. 每项安全约束 → 实现位置

| 安全约束 | 实现位置 |
| --- | --- |
| AccessScope 必须由可信流程产生、不可伪造 | `domain/access.ts:32-35`（符号位+WeakSet）、`:64-90`（`issueAccessScope` 冻结+登记）、`:93-95`（`isTrustedScope`）；`authorizer.ts:68-97`（`contextAuthorizer`）、`:106-117`（`staticAuthorizer` 重新签发）；`index.ts:50-63`（注释 + 导出面，不公开导出签发能力） |
| 写入身份必须与授权主体一致 | `record-turn.ts:90-92`（`identity-mismatch`）＋ `access.ts:121-136`（`mayWrite/assertMayWrite` 不再信任不可信 scope） |
| 当前授权 session 必须与目标 session 一致 | `record-turn.ts:84-89`（缺 session / 不一致） |
| 通过 SessionOwnership 确认目标 session 真实 owner | `record-turn.ts:102-112`；`memory-repository.ts:44-69`（契约+默认拒绝实现）；`services.ts:27-28`；`container.ts:37, 86-87`；`record-turn.ts:34-42`（必填依赖） |
| 任意安全校验失败，仓储调用次数 0 | `record-turn.ts:79-112` 全部位于 `:114` `appendTurn` 之前；测试 `P0-A1：任意安全校验失败…` 8 场景断言 `appended.length === 0` |
| Master 不得越权写他人 | `record-turn.ts:91`（`master-other-identity` 用例）；`access.ts:121-125`（写判定不看 `isMaster`） |
| 工具参数自称 Master 无效 | `authorizer.ts:58-66, 70-97`（只读 `HostAuthContext` 四字段，`isMaster === true`）；测试断言 `args.isMaster` 被忽略、真 master scope 仍写不了 Bob |
| 宿主没有提供可信主体时拒绝 | `authorizer.ts:71-76`（`subject` 空白 → `Unauthorized`）；`:47-52`（默认拒绝 authorizer）；`container.ts:84` |
| scope 缺少 session 时拒绝写入 | `record-turn.ts:84-86` |
| 授权拒绝审计 | `record-turn.ts:56-77`（`auditDenied` / `denied`） |
| owner 查询异常 fail-closed | `record-turn.ts:102-106`；`memory-repository.ts:63-69` |
| 错误不泄露其他身份是否存在 | `record-turn.ts:71-76`（同一文案/details，details 仅 `{ sessionId }`）；测试 `…不泄露他人身份是否存在` |
| 不可信 scope 不触发下游查询 | `record-turn.ts:79-82` 在最前；测试断言 `ownership.calls.length === 0` |

## 5. 新增测试与逐项结果

文件：`next-src-6d11c44/test/ports.test.mjs`（既有 11 个用例全部保留并适配；新增 14 个）。

| # | 用例 | 结果 | 覆盖 |
| --- | --- | --- | --- |
| 1 | P0-A1：Alice 写自己的 session 允许（scope / turn / session / owner 全部一致） | PASS | 正向路径 + 必须查一次 owner |
| 2 | P0-A1：Alice 写 Bob 的 session 被拒绝（owner 查询结果为 Bob） | PASS | 目标 session 属于他人 |
| 3 | P0-A1：scope session 与目标 session 不一致被拒绝（且不触发 owner 查询） | PASS | session 绑定 |
| 4 | P0-A1：session 不存在被拒绝（ownerOf 返回 null） | PASS | null → 拒绝 |
| 5 | P0-A1：owner 查询抛错时 fail-closed 拒绝写入 | PASS | 异常 → 拒绝 + 审计 reason |
| 6 | P0-A1：普通调用方伪造 AccessScope 被拒绝（字面量与展开副本都不被信任） | PASS | WeakSet 身份校验 + 0 次仓储 + 0 次 owner 查询 |
| 7 | P0-A1：工具参数自称 Master 不能获得额外权限 | PASS | 额外字段忽略 + 冻结 + master 仍写不了 Bob |
| 8 | P0-A1：宿主没有提供可信主体时拒绝签发 scope | PASS | `subject` 空/空白 → Unauthorized；默认 authorizer 拒绝 |
| 9 | P0-A1：scope 缺少 session 时拒绝写入 | PASS | `sessionId: null` |
| 10 | P0-A1：授权主体与 RawTurn.identityId 不一致时拒绝并审计 | PASS | 身份不一致 + denied 审计 |
| 11 | P0-A1：任意安全校验失败，仓储 appendTurn 调用次数必须为 0 | PASS | 8 个失败场景逐条断言仓储 0 次 |
| 12 | P0-A1：授权拒绝写入审计（含主体/时间/原因），且审计细节不含 owner 身份 | PASS | denied 审计内容 + 不含 "bob" |
| 13 | P0-A1：会话不存在与归属不符返回相同错误，不泄露他人身份是否存在 | PASS | code/message/details 全等 |
| 14 | P0-A1：默认装配的 sessionOwnership 与 authorizer 都是拒绝实现（fail closed） | PASS | container 默认接线仍 fail closed |

既有 11 个用例（recordTurn 正常写入/跨身份/master/形状、身份策略、空身份工厂、未实现仓储、Ranker、Embedding/LLM、recall TODO、staticAuthorizer）**全部 PASS**。

**敏感性验证（变异测试）**：临时把 `record-turn.ts:110` 的 `if (!sameIdentity(owner, actor))` 改为 `if (false)` → `# tests 51 / # pass 47 / # fail 4`（用例 2、11、12、13 变红）；还原后 51/51 全绿，且 `git diff` 与导出的 diff 文件逐字节一致（`IDENTICAL`），无残留变异（`grep -c "if (false)"` = 0）。

## 6. 测试命令与真实输出摘要

在工作树 `C:/Users/shaoz/Desktop/re-loom/_pkg-build/p0a1` 下：

```bash
cd next-src-6d11c44
node tools/build.mjs --check     # ✓ 类型检查通过（未写产物）
node tools/build.mjs             # ✓ 构建完成：64 个文件
node tools/architecture.mjs      # 文件 32，依赖边 110；✓ 依赖方向、分层与无环检查通过
node tools/test.mjs              # Node v22.23.4：tests 51 / pass 51 / fail 0（6 个文件）
"C:/Program Files/nodejs/node.exe" tools/test.mjs   # Node v24.22.1：tests 51 / pass 51 / fail 0
git diff --check                 # 无输出（whitespace OK）
```

真实输出片段（Node 22，测试结束时）：

```
# tests 51
# suites 0
# pass 51
# fail 0
# cancelled 0
# skipped 0
# todo 0
✓ 全部测试通过（6 个文件，588ms）
```

（架构边数 107 → 110，来自三处新 import：authorizer→domain/ids、authorizer→domain/access（值）、memory-repository→domain/errors、record-turn→domain/errors+ids，合并计 3 条净增边；0 违规。）

## 7. 完整 diff

`C:/Users/shaoz/Desktop/re-loom/P0_A1_SECURITY_DIFF_2026-12-15.diff`（871 行，8 文件，+584/−25）。与 `git diff` 输出逐字节相同。

## 8. HEAD、工作树状态与本地测试环境说明（不进入 diff）

```
HEAD = 98f1f1876091cb9ca16c358bdffa1cfdb6eef1fc（detached worktree）
 M next-src-6d11c44/src/application/ports/authorizer.ts
 M next-src-6d11c44/src/application/ports/memory-repository.ts
 M next-src-6d11c44/src/application/services.ts
 M next-src-6d11c44/src/application/use-cases/record-turn.ts
 M next-src-6d11c44/src/composition/container.ts
 M next-src-6d11c44/src/domain/access.ts
 M next-src-6d11c44/src/index.ts
 M next-src-6d11c44/test/ports.test.mjs
?? node_modules/   （junction → dsh-memory-loom/node_modules，只用于跑测试）
?? package.json    （{ "type": "module" }，见下）
```

**为什么有 `package.json`**：该仓库快照没有根 `package.json`，而 `tsconfig.json` 用 `"module": "NodeNext"`；没有 `"type":"module"` 时 `tsc` 把 `.ts` 当 CommonJS，直接报 `TS1287`（顶层 `export` 在 CJS + `verbatimModuleSyntax` 下非法），基线根本编译不过。任务禁止改 `tsconfig.json`、也不允许改范围外文件，所以只在工作树根放了**未跟踪**的 `package.json`（3 行，仅 `{"type":"module"}`）并用 junction 挂上 `node_modules` 作为本地测试环境；**两者都不在任何 commit 的 diff 里，也不属于交付补丁**。若换到原 `dsh-memory-loom/next/` 布局（其根 `package.json` 自带 `"type":"module"`），不需要这个文件。若你认为这也算越界，我可以移除并改用外部临时脚本跑同样的 tsc 命令。
（`next-src-6d11c44/.gitignore` 已忽略 `dist/`，故 `dist` 不出现在 status 中。）

**未做**：未 commit、未 push、未 merge、未 tag；未修改旧仓库；未修改 `tsconfig.json`；未修改 `next-src-6d11c44` 之外任何源码；未实现 SQLite 仓储 / schema / 迁移；未注册工具、未接 systemPrompt；未改 `sqlite-readonly` 的只读保护。`git worktree add` 只在本机 `my-misc-reloom/.git/worktrees/` 写了 worktree 元数据（不计入提交）。

## 9. 未完成事项与生产接线缺口（明确标记：生产集成未完成）

| 缺口 | 说明 | 归属 |
| --- | --- | --- |
| 宿主真实认证来源未确认、未接通 | `createLoomNext` 默认 `authorizer = refusingAuthorizer("本批未接入宿主认证，默认拒绝")`；`host/dsh/plugin.ts` 仍是 `apply` 仅建运行时 + `ctx.effect`，没有读宿主 `agent`/session 认证信息、没有构造 `HostAuthContext`、没有调用 `authorizer.resolve(...)` | 未接线 |
| `SessionOwnership` 真实数据源未实现 | 默认 `refusingSessionOwnership("本批未接入会话归属数据源，默认拒绝")`；没有任何 `sessions` 表读取实现（本批不允许写 SQLite 仓储） | 未实现 |
| `recordTurn` 没有生产调用方 | `src/` 内除定义外 0 处调用（测试除外）；工具未注册、`session/event` 未订阅 | 未接线 |
| 工具层未接 | 没有 `memory_*` 工具注册；因此"工具参数自称 master"只在 `HostAuthContext`/`recordTurn` 边界上做了防御与测试，工具参数解析路径不存在 | 未接线 |
| 消费 `scope` 的读路径未验证到实现 | `KeywordIndex` / `VectorIndex` / `MemoryRepository` 仍是 `NotImplementedYet`；`mayRead` 的可信性检查已生效，但没有真实 SQL 层可测 | 契约阶段 |
| 审计落表未实现 | `InMemoryAudit`（进程内环，容量 256）是默认；拒绝审计已写入，但未落 `audit` 表 | 下一批 |
| `__untrusted__` 占位主体 | 不可信 scope 的拒绝审计 actor 用 `toIdentityId("__untrusted__")`（避免信任伪造 scope 的 `identityId`）。若真实身份命名空间可能撞名，需要宿主侧保留字约束 | 设计选择，需知会 |
| 同进程深层 import | `issueAccessScope` 在 `dist/domain/access.js` 仍可被深层 import 调用；`isTrustedScope` 只防"字面量/展开副本"，不是进程内密码学隔离。生产需靠 Host Adapter 只暴露受控入口 | 已知边界 |

**一句话**：本批把"scope 可被伪造、写入不校验 session/owner、拒绝不留痕、错误可探测"四类缺口按契约和测试收紧了；但两个真实来源（宿主认证、会话归属）都还没接，**不能当成生产集成完成**。
