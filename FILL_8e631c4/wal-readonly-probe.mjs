import { DatabaseSync } from "node:sqlite";
import { mkdtempSync, rmSync, existsSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const dir = mkdtempSync(join(tmpdir(), "loom-wal-"));
const path = join(dir, "loom.db");

// 1) 建库，切 WAL，写数据，不 checkpoint，模拟"上一个进程刚退出、-wal 还有内容"
{
  const db = new DatabaseSync(path);
  db.exec("PRAGMA journal_mode = WAL");
  db.exec("CREATE TABLE t (id INTEGER PRIMARY KEY, v TEXT)");
  db.exec("INSERT INTO t (v) VALUES ('pending-in-wal')");
  db.close();
}
console.log("wal exists:", existsSync(`${path}-wal`), "shm exists:", existsSync(`${path}-shm`));

// 2) 只读打开，看能否读到未 checkpoint 的行
try {
  const ro = new DatabaseSync(path, { readOnly: true });
  const row = ro.prepare("SELECT count(*) AS n FROM t").get();
  console.log("readOnly open OK, rows =", row.n);
  ro.close();
} catch (error) {
  console.log("readOnly open FAILED:", error.code ?? "", error.message);
}

// 3) 把 -shm 删掉再试（模拟只读介质 / 备份拷贝只带了 .db 和 .db-wal）
{
  const db = new DatabaseSync(path);
  db.exec("PRAGMA wal_checkpoint(TRUNCATE)");
  db.exec("INSERT INTO t (v) VALUES ('second-pending')");
  db.close();
}
try { rmSync(`${path}-shm`, { force: true }); } catch {}
try {
  const ro = new DatabaseSync(path, { readOnly: true });
  const row = ro.prepare("SELECT count(*) AS n FROM t").get();
  console.log("shm removed -> readOnly open OK, rows =", row.n);
  ro.close();
} catch (error) {
  console.log("shm removed -> readOnly open FAILED:", error.code ?? "", error.message);
}

rmSync(dir, { recursive: true, force: true });
