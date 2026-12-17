# P0-C 任务与资源生命周期报告（2026-12-17）

## 基线记录

- 工作树：`_pkg-build/p0a1`，仓库 `lingou-shao/my-misc-reloom`
- HEAD：`98f1f1876091cb9ca16c358bdffa1cfdb6eef1fc`
- 基线状态：沿用 P0-A1、P0-B 全部本地修改（11 个已修改文件 + 未跟踪 `test/logging.test.mjs`；`package.json` / `node_modules/` 为本地测试环境项）
- 起始完整 diff：`P0_C_BASELINE_BEFORE_2026-12-17.diff`（1,369 行，git diff 累计）
- 基线未跟踪测试快照：`P0_C_BASELINE_LOGGING_TEST_2026-12-17.mjs`
- 未 commit / push / merge

## 一、修改文件及原因

| 文件 | 修改 | 原因 |
|---|---|---|
| `src/application/ports/task-queue.ts` | 新增 `QueueCloseReport`；`close(timeoutMs?)` 改为返回报告 | 关闭时明确区分排队取消、仍在运行、已完成/失败任务；超时不是成功 |
| `src/infrastructure/queue/in-memory-queue.ts` | 重写 `close()`：幂等、仅 abort/reject 一次、等待真实退出、返回报告 | 发出 abort 不等于任务退出；`#running` 只在任务 promise 真正结算后减少；超时返回 `settled=false` |
| `src/application/runtime.ts` | `StopReport` 增加 `settled` / `runningTasks`；stop 将超时传给 `close`；未收尾时可重试确认 | 不虚报关闭成功；只有确认任务退出才允许释放资源；保留 `drained` 语义与幂等 |
| `src/composition/container.ts` | `dispose()` 仅在 `report.settled` 时关闭 SQLite 连接；未收尾不关连接并记录 `runtime.dispose.incomplete`；后续 dispose 可重试 | fail-closed：任务可能仍在使用连接时不得提前关闭资源 |
| `src/index.ts` | 导出 `QueueCloseReport` 类型 | 公开端口类型对齐 |
| `src/application/ports/logger.ts` | `SENSITIVE_LOG_KEYS` 改为模块内部非导出；`summarizeError` 的 `errorName`/`errorCode` 增加安全格式+64 字符长度约束；同规则复用于 `redactError`；异常字段 getter 抛错按缺失处理 | P0-B 两项小型加固：避免外部改写敏感键 Set、避免任意异常借 name/code 输出原始文本 |
| `test/lifecycle.test.mjs` | 新增 7 个生命周期/资源关闭测试，并补充既有 close 报告断言 | 覆盖关闭分类、忽略 abort 超时、fail-closed 保资源、关闭顺序、幂等 |
| `test/logging.test.mjs` | 移除对 `SENSITIVE_LOG_KEYS` 导出与直接 Set 的依赖；新增 2 个加固测试 | 验证敏感键规则只能经行为使用；验证 errorName/errorCode 清洗 |

未改 P0-A1 授权逻辑、SessionOwnership；未接入宿主认证/工具注册；未实现 SQLite Repository、未改 schema/迁移；未改 `tsconfig.json`、旧仓库 `dsh-memory-loom`；未新增依赖。

## 二、关闭与资源释放的新行为

1. **关闭后拒绝新任务**：`submit()` 在 `#closed` 后继续以 `Aborted` reject（不变）。
2. **关闭报告区分任务状态**：`QueueCloseReport` 包含 `settled`、`running`、`cancelledQueued`、`completed`、`failed`。关闭返回时：
   - `cancelledQueued`：仍在排队、被拒绝且从未启动的任务数；
   - `running`：仍在运行、尚未结算的任务数；
   - `completed` / `failed`：已结束任务按成功/失败区分。
3. **abort 不等于退出**：`close()` 发出 abort 只触发信号，不从 `#running` 扣减；只有任务 promise 在 `#run().finally` 真正结算后才递减并通知空闲等待者。任务响应 abort 但收尾期间，`stats().running` 仍为 1。
4. **超时不再伪报成功**：`close(timeout)` 超时后返回 `{ settled: false, running: >0, ... }`，不把运行中计为 completed/failed。默认 `close()` 超时仍为 5,000ms；运行时传入配置的 `drainTimeoutMs`，默认总等待上限仍为 drain + close 两阶段各 5s（未缩短默认等待）。
5. **资源释放 fail-closed**：`runtime.stop()` 报告 `settled=false`/`runningTasks>0` 时，容器不关闭 SQLite 连接，记录 `runtime.dispose.incomplete`；任务随后退出后，再次调用 `dispose()` 会重新确认并关闭连接。正常流程保持“先等队列任务结束，再关闭连接”。
6. **幂等与重试**：重复 `close()` 不重复 abort/reject，报告当前真实状态；已确认 `settled=true` 的 `stop()` 幂等返回同一结果；上次未收尾时再次 `stop()`/`dispose()` 会重新确认，直到任务退出。任务失败传播（原异常 reject、`onError`、failed 计数）保持不变。

## 三、关键测试结果

- 新增生命周期测试（`test/lifecycle.test.mjs`）：
  1. 正常任务执行后关闭：`settled=true`、`completed=1`，重复 `close()` 幂等，关闭后 `submit()` 被 `aborted` 拒绝。
  2. 排队任务与运行任务同时存在时关闭：运行任务收到 abort 但仍延迟退出时 `running=1`；排队任务被取消且未启动（`cancelledQueued=1`）；最终 `completed=1`。
  3. 任务响应 `AbortSignal`：既有测试补充报告 `settled=true`、`running=0`。
  4. 任务忽略 `AbortSignal` 超过关闭超时：`close(30)` 实际等待超时，返回 `{settled:false, running:1, completed:0, failed:0}`；abort 已发出但 `stats().running=1`；释放任务后重试 `close` 才 `settled=true`。
  5. 运行时 stop 遇到不响应 abort 的任务：`drained=false, settled=false, runningTasks=1`；任务退出后重试 stop 得 `settled=true, runningTasks=0`，且 `drained` 保留首次超时语义。
  6. 超时后资源不得提前关闭：使用真实 SQLite 只读临时库；`dispose()` 超时后 `db.isOpen === true`，记录 `runtime.dispose.incomplete`（`settled=false, connectionClosed=false`）；任务在资源保留期间成功读取数据库；任务退出后重试 `dispose()` 才关闭连接。
  7. 所有任务退出后按顺序关闭资源：任务在连接关闭前完成读取，`dispose()` 待任务结束后才关闭连接。
  8. 重复 `dispose()` 幂等：连续两次不报错，状态保持 `stopped`。
- 新增日志加固测试（`test/logging.test.mjs`）：
  1. `SENSITIVE_LOG_KEYS` 不再从模块导出，10 个敏感键仍全部按规则脱敏。
  2. `summarizeError`：含空格/中文/路径/超长的 `name`、`code` 被回退/省略且不泄露原文；合法 `CustomError` / `E_CODE-1` 保留；getter 抛错不扩散；`redactLogFields` 同样不泄露异常 name/code 原文。
- 变异验证：临时把 `settled` 改为恒 `true` → 3 个用例失败；临时移除容器 `report.settled` 守卫 → 1 个用例失败；还原后 73/73 通过。

## 四、P0-A1 / P0-B 回归

- **73/73 通过**（7 个测试文件）：
  - Node v22.23.4：`# tests 73 / # pass 73 / # fail 0`
  - Node v24.22.1：`ℹ tests 73 / ℹ pass 73 / ℹ fail 0`
- 原有 **64 个测试全部通过**：P0-A1 原有 56 个（含端口、授权、生命周期等）+ P0-B 原有 8 个日志脱敏测试；本轮新增 9 个（生命周期 7 + 日志加固 2）。
- `node tools/build.mjs --check`：类型检查通过。
- `node tools/architecture.mjs`：文件 32，依赖边 113，0 违规。
- `git diff --check`：通过，无空白错误。

## 五、diff 与状态

- 本批相对基线 diff：`P0_C_FINAL_DIFF_2026-12-17.diff`（772 行，8 个文件，+471/-56）。
- 回放校验：基线树 + 本批 diff = 当前工作树，`REPLAY_IDENTICAL`。
- 修改文件清单：`src/application/ports/task-queue.ts`、`src/application/ports/logger.ts`、`src/application/runtime.ts`、`src/composition/container.ts`、`src/index.ts`、`src/infrastructure/queue/in-memory-queue.ts`、`test/lifecycle.test.mjs`、`test/logging.test.mjs`（最后一项为基线已有未跟踪文件的本轮修改）。
- HEAD 仍 `98f1f1876091cb9ca16c358bdffa1cfdb6eef1fc`；未提交、未推送。
- 工作树相对 HEAD 仍为累计 15 个已修改源/测试文件 + 未跟踪 `test/logging.test.mjs` 和本地测试环境项 `package.json`、`node_modules/`。

## 六、剩余风险

1. **Promise 无法强制终止任务**：忽略 `AbortSignal` 的任务会继续运行；当前实现只保证如实报告 `settled=false` 并保留资源。`host/dsh/plugin.ts` 的 disposer 仍是 `void loom.dispose()` 单次调用，不等待、不重试；生产宿主若销毁时不重新尝试或进程不退出，未退出任务期间连接会保持打开。需要后续宿主接线批次明确重试/降级策略。
2. **关闭总等待时间**：`stop()` 先 `drain(drainTimeoutMs)`，再 `close(drainTimeoutMs)`，最坏约两倍配置时长（默认约 10s）。这是保留“先等自然完成、再 abort 收尾”两阶段语义的结果，未为测试缩短默认等待。
3. **接口契约变更**：`TaskQueue.close()` 返回值从 `Promise<void>` 变为 `Promise<QueueCloseReport>`；未来任何自定义队列实现需同步返回报告，否则运行时无法判断 `settled`。
4. **日志加固副作用**：`redactError` 也复用了安全 token 规则；自定义异常 name/code 若含空格、路径或非 ASCII 字符将从日志中省略/回退（安全侧取舍），合法代码如 `E_BOOM`、`unauthorized` 不受影响。
5. **未实现项未变**：真实 SQLite Repository、真实宿主认证、SessionOwnership 数据源、工具注册均未在本批实现；`LoomNext.dispose()` 仍返回 `Promise<void>`，不完整关闭仅通过日志与保留的连接状态体现。
