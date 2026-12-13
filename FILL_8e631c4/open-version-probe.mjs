import { DatabaseSync } from "node:sqlite";
import { mkdtempSync, rmSync, copyFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { openExistingDatabase } from "file:///C:/Users/shaoz/Documents/GitHub/dsh-memory-loom/next/dist/infrastructure/sqlite/connection.js";

const dir = mkdtempSync(join(tmpdir(), "loom-open-"));
const mk = (version, name) => {
  const p = join(dir, name);
  const db = new DatabaseSync(p);
  db.exec(`PRAGMA user_version = ${version}`);
  db.exec("CREATE TABLE IF NOT EXISTS l0 (id INTEGER PRIMARY KEY, text TEXT)");
  db.close();
  return p;
};

for (const v of [11, 12, 13]) {
  const p = mk(v, `v${v}.db`);
  try {
    const c = openExistingDatabase({ path: p, readOnly: true, knownSchemaVersions: [12] });
    console.log(`user_version=${v} -> OPEN OK (schemaVersion=${c.schemaVersion})`);
    c.close();
  } catch (error) {
    console.log(`user_version=${v} -> REFUSED: ${error.constructor.name}: ${String(error.message).slice(0, 110)}`);
  }
}

// 不给 knownSchemaVersions
const p = join(dir, "v11b.db");
copyFileSync(join(dir, "v11.db"), p);
try {
  const c = openExistingDatabase({ path: p, readOnly: true });
  console.log(`user_version=11, no allowlist -> OPEN OK (schemaVersion=${c.schemaVersion})`);
  c.close();
} catch (error) {
  console.log(`user_version=11, no allowlist -> REFUSED: ${error.constructor.name}: ${String(error.message).slice(0, 110)}`);
}

rmSync(dir, { recursive: true, force: true });
