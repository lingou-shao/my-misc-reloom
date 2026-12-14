# next-src-extracted/ · 文件清单

> 由 `extract-next-src.mjs` 从 `next-src-6d11c44.zip` 字节级还原，**未修改任何源码**。
> 原始 ZIP 保留在原位，未覆盖、未删除：`next-src-6d11c44.zip`（`e4f66bdfc809db10967051910ec90678e8552d92fcbde22529f7d63603adc35b`）。
> 解压路径分隔符已从 ZIP 内的 `\` 规范为 `/`，文件内容与 ZIP 内字节完全一致（逐文件回算 + 落盘后复读双重校验）。

## 总量

| 指标 | 值 |
| --- | --- |
| 文件数 | 44 |
| 目录数 | 17 |
| 字节数 | 109,322 |
| 文本行数合计 | 2,706 |
| 压缩率 | 45.7%（ZIP 59,409 字节） |

## 按目录分组

### `(根)` — 3 文件 / 166 行 / 9,062 B

| 文件 | 行 | 字节 | SHA-256（前 16） |
| --- | ---: | ---: | --- |
| `.gitignore` | 1 | 6 | `ed19d3c9c8a5e34d` |
| `README.md` | 139 | 8427 | `511eb98e3c89d4e1` |
| `tsconfig.json` | 26 | 629 | `69247c28238c9ab0` |

### `src` — 1 文件 / 57 行 / 2,966 B

| 文件 | 行 | 字节 | SHA-256（前 16） |
| --- | ---: | ---: | --- |
| `index.ts` | 57 | 2966 | `15109fc4cecc5d62` |

### `src/application` — 2 文件 / 131 行 / 4,604 B

| 文件 | 行 | 字节 | SHA-256（前 16） |
| --- | ---: | ---: | --- |
| `runtime.ts` | 92 | 3008 | `56d13637ebb830c0` |
| `services.ts` | 39 | 1596 | `1d4613145f9b9d52` |

### `src/application/ports` — 11 文件 / 389 行 / 16,503 B

| 文件 | 行 | 字节 | SHA-256（前 16） |
| --- | ---: | ---: | --- |
| `audit.ts` | 38 | 1346 | `743126ac3501de80` |
| `authorizer.ts` | 54 | 2559 | `6c4386850318b94a` |
| `clock.ts` | 23 | 843 | `fe67a992ed76559f` |
| `embedding-provider.ts` | 31 | 1479 | `c9f5a4f784ea753a` |
| `keyword-index.ts` | 34 | 1571 | `da7beb7764cc6c86` |
| `language-model.ts` | 28 | 1080 | `0afd9562ed985798` |
| `logger.ts` | 25 | 820 | `01d299adaa3961fa` |
| `memory-repository.ts` | 47 | 2114 | `036dd3953370b292` |
| `ranker.ts` | 35 | 1687 | `89e7300fb9870bcf` |
| `task-queue.ts` | 34 | 1314 | `d2db4cbca9413d45` |
| `vector-index.ts` | 40 | 1690 | `023b6db6d5ab8724` |

### `src/application/use-cases` — 2 文件 / 122 行 / 5,327 B

| 文件 | 行 | 字节 | SHA-256（前 16） |
| --- | ---: | ---: | --- |
| `recall.ts` | 70 | 3110 | `e7ee1b0799173f0d` |
| `record-turn.ts` | 52 | 2217 | `cece4f01f3333fb7` |

### `src/composition` — 2 文件 / 152 行 / 6,660 B

| 文件 | 行 | 字节 | SHA-256（前 16） |
| --- | ---: | ---: | --- |
| `config.ts` | 39 | 1701 | `efcb5fc1190c425d` |
| `container.ts` | 113 | 4959 | `9f903f2129690235` |

### `src/domain` — 4 文件 / 274 行 / 10,288 B

| 文件 | 行 | 字节 | SHA-256（前 16） |
| --- | ---: | ---: | --- |
| `access.ts` | 61 | 2491 | `cd89a57983dfca0f` |
| `errors.ts` | 104 | 3654 | `2c55144105890613` |
| `ids.ts` | 52 | 1974 | `986411a7a9d45ca2` |
| `memory.ts` | 57 | 2169 | `546071f1acff864b` |

### `src/host/dsh` — 2 文件 / 77 行 / 3,099 B

| 文件 | 行 | 字节 | SHA-256（前 16） |
| --- | ---: | ---: | --- |
| `logger-adapter.ts` | 27 | 1115 | `7572bbf118b0c27f` |
| `plugin.ts` | 50 | 1984 | `1c94e5d1f981eaea` |

### `src/infrastructure/embedding` — 1 文件 / 27 行 / 1,033 B

| 文件 | 行 | 字节 | SHA-256（前 16） |
| --- | ---: | ---: | --- |
| `unconfigured.ts` | 27 | 1033 | `0915ad82f5c63d2c` |

### `src/infrastructure/llm` — 1 文件 / 25 行 / 934 B

| 文件 | 行 | 字节 | SHA-256（前 16） |
| --- | ---: | ---: | --- |
| `unconfigured.ts` | 25 | 934 | `4093df8cdb21bbc8` |

### `src/infrastructure/logging` — 2 文件 / 88 行 / 3,246 B

| 文件 | 行 | 字节 | SHA-256（前 16） |
| --- | ---: | ---: | --- |
| `console-logger.ts` | 51 | 2118 | `fbbc55a7191d6b71` |
| `in-memory-audit.ts` | 37 | 1128 | `049c4d99dc45b8f4` |

### `src/infrastructure/placeholder` — 1 文件 / 109 行 / 5,268 B

| 文件 | 行 | 字节 | SHA-256（前 16） |
| --- | ---: | ---: | --- |
| `unimplemented.ts` | 109 | 5268 | `286fa9a7d6d67b8b` |

### `src/infrastructure/queue` — 1 文件 / 149 行 / 5,098 B

| 文件 | 行 | 字节 | SHA-256（前 16） |
| --- | ---: | ---: | --- |
| `in-memory-queue.ts` | 149 | 5098 | `ae196f629bd7f637` |

### `src/infrastructure/sqlite` — 1 文件 / 80 行 / 3,091 B

| 文件 | 行 | 字节 | SHA-256（前 16） |
| --- | ---: | ---: | --- |
| `connection.ts` | 80 | 3091 | `3cd0fd4a41a02fa4` |

### `src/infrastructure/time` — 1 文件 / 22 行 / 677 B

| 文件 | 行 | 字节 | SHA-256（前 16） |
| --- | ---: | ---: | --- |
| `system-clock.ts` | 22 | 677 | `980a80e60c330922` |

### `test` — 6 文件 / 601 行 / 22,750 B

| 文件 | 行 | 字节 | SHA-256（前 16） |
| --- | ---: | ---: | --- |
| `architecture.test.mjs` | 63 | 2735 | `915e57657dcfcd12` |
| `host-cordis.test.mjs` | 37 | 1678 | `2432c391395650a5` |
| `lifecycle.test.mjs` | 160 | 5478 | `113dd7afb5d6b8f4` |
| `plugin.test.mjs` | 84 | 3000 | `dfdfca0afb6a1309` |
| `ports.test.mjs` | 182 | 6854 | `d07bf9cf841a95e1` |
| `sqlite.test.mjs` | 75 | 3005 | `1c0655f4067f09cb` |

### `tools` — 3 文件 / 237 行 / 8,716 B

| 文件 | 行 | 字节 | SHA-256（前 16） |
| --- | ---: | ---: | --- |
| `architecture.mjs` | 139 | 5364 | `8a476a9079d037ac` |
| `build.mjs` | 61 | 2095 | `c1acfa7417530bcb` |
| `test.mjs` | 37 | 1257 | `36953c2666b231c5` |

## 完整哈希

见同目录 `MANIFEST_NEXT_SRC.sha256`（44 条，无跳过项）。
