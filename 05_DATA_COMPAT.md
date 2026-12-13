# 05 数据兼容性（只读核对 + 实测）

## 1. 旧库的形状

| 项 | 值 | 证据 |
|---|---|---|
| `SCHEMA_VERSION` | **12** | `engine/db.ts:2` |
| 实表 | **28** 张 | `src/` 全域 `CREATE TABLE` 去重 |
| 虚拟表 | **5** 张（`facts_fts` `events_fts` `l0_fts` `preferences_fts` `l0_vocab`） | 同上 |
| 增量列迁移 | 11 次 `ensureColumn`（`facts.*` 9 个 / `events.*` 2 个） | `engine/db.ts` |
| 顺序迁移分支 | 显式 `if (current < 6 / 7 / 10)`：v6 `l0_fts rebuild`、v7 别名拆列重算、v10 见该段 | `db.ts:673/692/719` |
| PRAGMA | WAL / synchronous=NORMAL / foreign_keys=ON / busy_timeout=5000 | `db.ts:573-581` |
| 打开顺序硬约束 | **先读 `user_version`，再设 `journal_mode`**（否则改库头） | `db.ts:544-567` |

> ⚠️ 三张 `loom_*`（`loom_docs` `loom_hooks` `loom_links`）**不在** `engine/db.ts` 里建，
> 而在 `src/index-layer.ts`。按文件找表会漏，这是迁移清单最容易出错的地方。

## 2. 五条"格式即契约"（新版必须逐条承接，否则数据静默失配）

### 2.1 `l0.role` 只允许两个值，新版 domain 有三个

```sql
role TEXT NOT NULL CHECK (role IN ('user','assistant'))   -- engine/db.ts:91
```
新版 `TurnRole = "user" | "assistant" | "tool"`（`domain/memory.ts:14`）。
**写入 `role="tool"` 会直接撞 CHECK 约束**。要么 v13 放宽约束（改表 = 重建，SQLite 只能 copy-table），
要么新 domain 收回 `"tool"`。这条不定，`recordTurn` 一旦接上真实库就会失败。

### 2.2 `l0.tokens` / `facts.tokens` 是 `NOT NULL`

`l0.tokens TEXT NOT NULL`（`db.ts:93`）、`facts.tokens TEXT NOT NULL`（`db.ts:208`）。
新版 `AppendResult` 只有 `storedAt`，`appendTurn` 的契约里**没有 token**。
实现层必须自己调分词器才能满足约束——也就是说"写 L0"与"分词器版本"在**写入路径上**就耦合了，
不是只在检索时耦合。`KeywordIndex.indexTurn` 是另一个方法，两者顺序与事务边界没有契约。

### 2.3 FTS 是 external-content + 触发器，绕过它写库会让索引静默失效

```sql
CREATE VIRTUAL TABLE facts_fts USING fts5(
  tokens, text, tags, alias_tokens, content='facts', content_rowid='id',
  tokenize='unicode61 remove_diacritics 2');   -- db.ts:36-40
CREATE TRIGGER facts_ai AFTER INSERT ON facts …  -- db.ts:41-43
```
`content='facts'` 意味着 FTS 的**内容表**是 `facts`。任何 `INSERT OR REPLACE`、批量导入、
直接改 `facts` 的路径都必须同步 `facts_fts`，否则 `rebuild` 之外的写入会漏索引。
新版 `KeywordIndex.indexTurn` 抽象掉了这件事，契约里没有"必须由触发器维护"的约束。

### 2.4 别名是单独一列，权重在 SQL 里写死

v7 迁移把 `alias_tokens` 从 `tokens` 拆出来（`db.ts` v7 段，注释解释了 bm25 5.0 权重的坑）。
查询侧的权重写在 retrieval SQL 里，不在配置里。新版 `KeywordIndex.search` 只返回
`{ref, score}`，**权重归谁管没有契约**——若实现者把权重做成可配，旧库的排序分布会变。

### 2.5 D3 的主体归属是一个 JSON 字段，不是列

```sql
-- facts.evidence（JSON）：promisor / promisorBasis / promisorRows
```
`store.attributionReport` 直接对 `json_extract(evidence,'$.promisor')` 分组
（`store.ts:1071-1089`）统计 user / assistant / missing / unparsed；`consolidate.ts:1753-1775`
在 `promisor !== "user"` 时走另一条落库路径（不进口常驻区）。
**结论：D3 的语义在旧库里是"格式"**——`promisor` + `promisorBasis` + `promisorRows` 三个键。
新版 `RawTurn` 没有 role 之外的归属概念，`Fact` 类型根本不存在（见 `04` P1-1）。
任何"先把数据搬过去、语义以后再定"的做法都会把这个 JSON 拍平成文本，事后无法重建。

## 3. 新版侧现状（只读）

- `openExistingDatabase({readOnly:true, knownSchemaVersions:[12]})`（`container.ts:66`）。
- 不建库、不迁移、不写；版本不符直接 `DataCorruption`。
- 存储模式只有 `none` / `sqlite-readonly`（`composition/config.ts:19-24`）。

## 4. 实测（本次，脚本随包：`open-version-probe.mjs`、`wal-readonly-probe.mjs`）

### 4.1 版本闸的行为

```
user_version=11 -> REFUSED: DataCorruption: 库版本不在已知集合内，拒绝打开（不做自动迁移）
user_version=12 -> OPEN OK (schemaVersion=12)
user_version=13 -> REFUSED: DataCorruption: 库版本不在已知集合内，拒绝打开（不做自动迁移）
user_version=11, no allowlist -> OPEN OK (schemaVersion=11)
```

**行为差异（这条会在替换当天第一次出现）**：
同一个 v11 库，旧版 `openDatabase` 会自动迁到 12（`db.ts:582`），新版容器**拒绝打开**。
→ 替换顺序必须是"**旧版先把库升到 12 并正常退出**，再切新版"，否则用户看到的是"记忆全没了"。

### 4.2 WAL 只读打开

```
wal exists: false shm exists: false
readOnly open OK, rows = 1
shm removed -> readOnly open OK, rows = 2
```

连接正常关闭时 SQLite 会 checkpoint 并删 `-wal`，只读打开无障碍。
**崩溃残留 `-wal` + 缺失 `-shm` + 只读介质**的组合我没构造出来，**不下结论**（见 `04` P2-4）。

## 5. 风险排序（供你裁定）

| 级别 | 风险 | 触发条件 | 后果 |
|---|---|---|---|
| **P0** | v11 库被拒 | 用户从更早版本升级 | 替换即"记忆消失" |
| **P0** | `role="tool"` 撞 CHECK | 接上 `recordTurn` 真实写入 | 写入失败或被迫 v13 |
| **P1** | `evidence.promisor` 无承接 | 做 fact 层时 | D3 语义不可逆丢失 |
| **P1** | FTS external-content 同步 | 任何批量导入/修补 | 搜不到，且不报错 |
| **P1** | 别名列权重迁移 | 关键词实现 | 排序分布漂移（对比基线才能发现） |
| **P2** | WAL 残留只读 | 崩溃后 / 只读盘 | 未验证 |

## 6. 我建议的 v13 最小集（只列，不实施）

1. `l0.role` 放宽到含 `tool`（或新表 `l0_next` 双写，旧版继续读旧表）。
2. `facts.evidence` 的 `promisor*` 三键升为**列**（`promisor TEXT` / `basis TEXT` / `evidence_rows TEXT`），
   让 D3 在 SQL 层可见，而不是 JSON 里的隐式约定。
3. `jobs` 的 dup 语义（`dedupe_key`）保留，否则队列一改成内存态，重启会重复触发整合。
4. 保留 `usage_daily`（成本护栏），哪怕新版的 LLM 用量统计口径不同。

> 这四条都是"新增能力"而不是"改旧逻辑"，可以在不碰旧 `src/` 的前提下由 v13 迁移完成——
> 但**必须先定 D3**，否则第 2 条会白做。
