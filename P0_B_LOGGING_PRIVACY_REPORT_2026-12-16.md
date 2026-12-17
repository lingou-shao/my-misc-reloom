# P0-B 日志隐私保护报告（2026-12-16）

范围：仅 E-03（宿主 logger 绕过脱敏）与 E-04（队列失败回调直写原始异常）。
基线：`my-misc-reloom` @ `98f1f1876091cb9ca16c358bdffa1cfdb6eef1fc`，沿用 `_pkg-build/p0a1` 工作树及 P0-A1 本地修改；基线快照 `P0_B_BASELINE_BEFORE_2026-12-16.diff`（1,147 行）。未 commit / push / merge。

## 一、修改文件及目的

| 文件 | 修改 | 目的 |
|---|---|---|
| `src/application/ports/logger.ts` | 补入共享脱敏规则：`SENSITIVE_LOG_KEYS`、`redactLogFields`、`summarizeError` | 复用既有 `[redacted:length]` 规则并升级为统一实现（顶层/嵌套/数组/Error/循环引用）。放在 logger 契约旁，满足「host 只经由 composition / 不直接引 infrastructure」的架构检查 |
| `src/infrastructure/logging/console-logger.ts` | 删除本地 `scrub` / 常量，改用 `redactLogFields` | 消除并行规则；ConsoleLogger 行为一致且获得嵌套与异常对象保护 |
| `src/host/dsh/logger-adapter.ts` | 写入宿主前先 `redactLogFields(fields)` 再 `%o` | E-03：宿主 logger 的所有级别 fields 都经过统一脱敏；仍保留 `try/catch` 日志失败不影响业务 |
| `src/composition/container.ts` | 队列 `onError` 改为 `{ task: task.name, ...summarizeError(error) }` | E-04：不再输出 `error.message` / `String(error)` / 异常对象；保留 error 级别、任务名、`errorName`/`errorCode` 与 submit 原异常 reject 语义 |
| `test/logging.test.mjs`（新增） | 7 个针对性用例 | 覆盖敏感字段、嵌套字段、异常消息、异常对象、循环引用、hostLogger 四级脱敏、ConsoleLogger 一致性、队列失败（Error 与非 Error） |

未改 SQLite / schema / 迁移、授权与 SessionOwnership、工具注册、宿主认证；未新增依赖。

## 二、新增测试覆盖

1. 顶层与嵌套敏感字段替换为 `[redacted:length]`，数组/深层递归，原对象不被修改。
2. `message` 字段与 `Error` 对象不泄露原文/堆栈，`Error` 保留 `name`/`code`；`summarizeError` 对 Error/非 Error 只输出安全分类。
3. 循环引用返回 `[circular]`，非字符串敏感值替换为 `[redacted]`。
4. E-03：hostLogger 四个级别全部脱敏（嵌套字段 + Error 对象），级别与事件名不变；无 fields 调用形式不变。
5. E-03：宿主 logger 抛错仍不影响业务（原有错误处理语义）。
6. ConsoleLogger 复用同一脱敏规则（捕获 stderr JSON 断言）。
7. E-04：队列失败日志不含原始异常消息/异常对象，保留 `task`、`errorName`、`errorCode`、error 级别与原异常 reject；非 Error 抛出不泄露原始值。

## 三、完整测试结果

- `node tools/test.mjs`（Node v22.23.4）：`# tests 64 / # pass 64 / # fail 0`（7 个测试文件）
- `node tools/test.mjs`（Node v24.22.1）：`ℹ tests 64 / ℹ pass 64 / ℹ fail 0`
- `node tools/build.mjs --check`：类型检查通过
- `node tools/architecture.mjs`：32 文件 / 112 依赖边 / 0 违规
- 原 P0-A1 的 56 个用例（含 `ports.test.mjs`）全部仍在 64 中通过

## 四、diff 检查结果

- `git diff --check`：无空白错误。
- 修改/新增文件共 5 个（4 改 + 1 新增测试）；无 `any`/类型断言/suppress 新增（`logger-adapter.ts` 注释中原有 `any` 字样未动）。
- 未触碰 P0-A1 基线的其他文件。

## 五、P0-A1 原有修改

保持不变。上轮 8 个修改文件中的 7 个本轮零改动；`container.ts` 仅在队列 `onError` 处叠加 E-04 修改，P0-A1 的 `sessionOwnership` 注入与默认拒绝装配原样保留。P0-A1 的全部 56 个测试继续通过。

## 六、尚存风险

1. 脱敏依赖字段名命中 `SENSITIVE_LOG_KEYS`（新增 `message`/`stack`）；未命中键名的自由文本仍可能泄露，仍需调用方约定不把原文放进诊断字段。
2. `message` 键统一脱敏后，既有 `plugin.start.failed` / `storage.close.failed` 日志原文也变为 `[redacted:length]`（隐私优先；异常仍 rethrow；若需保留分类可后续统一改用 `summarizeError`，本批未改其他模块）。
3. 队列失败排障不再有异常原文，只能依赖 `errorName`/`errorCode` 与 `submit()` reject 的原异常对象。
4. `%o` 最终输出格式仍由宿主 logger 决定；已保证传入对象已脱敏，但宿主侧若再拼接其他上下文不在本批范围。
