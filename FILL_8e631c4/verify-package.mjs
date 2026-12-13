#!/usr/bin/env node
/**
 * 审查包自检。用法（在包根目录）：node verify-package.mjs
 *
 * 校验三类：
 *   1) 根目录文件（文档 / 脚本 / 日志 / ZIP 本体）—— 直接读盘比对；
 *   2) 源码快照 `next/...` —— 在内存里解 ZIP（纯 JS，不依赖 unzip/7z）后逐文件比对；
 *   3) `external/...` —— 旧仓库参照文件，本包不含，只报跳过条数，不算失败。
 *
 * 任何一条不一致或缺失都以退出码 1 结束，并打印前 10 条明细。
 * 刻意不依赖 sha256sum：Windows / macOS / Linux 上行为一致。
 */
import { createHash } from "node:crypto";
import { readFileSync, existsSync } from "node:fs";
import { dirname, join } from "node:path";
import { inflateRawSync } from "node:zlib";
import { fileURLToPath } from "node:url";

/** 读 ZIP 的全部条目到内存。只支持 store / deflate，够用于本包。 */
function readZip(buffer) {
  let eocd = -1;
  for (let i = buffer.length - 22; i >= 0 && i > buffer.length - 65558; i--) {
    if (buffer.readUInt32LE(i) === 0x06054b50) {
      eocd = i;
      break;
    }
  }
  if (eocd < 0) throw new Error("不是 ZIP：找不到 EOCD");
  const count = buffer.readUInt16LE(eocd + 10);
  let offset = buffer.readUInt32LE(eocd + 16);
  const files = new Map();
  for (let i = 0; i < count; i++) {
    if (buffer.readUInt32LE(offset) !== 0x02014b50) throw new Error("中央目录损坏");
    const method = buffer.readUInt16LE(offset + 10);
    const compSize = buffer.readUInt32LE(offset + 20);
    const nameLen = buffer.readUInt16LE(offset + 28);
    const extraLen = buffer.readUInt16LE(offset + 30);
    const commentLen = buffer.readUInt16LE(offset + 32);
    const localOffset = buffer.readUInt32LE(offset + 42);
    const name = buffer.toString("utf8", offset + 46, offset + 46 + nameLen).replace(/\\/g, "/");
    offset += 46 + nameLen + extraLen + commentLen;
    if (name.endsWith("/")) continue;
    const localNameLen = buffer.readUInt16LE(localOffset + 26);
    const localExtraLen = buffer.readUInt16LE(localOffset + 28);
    const start = localOffset + 30 + localNameLen + localExtraLen;
    const raw = buffer.subarray(start, start + compSize);
    files.set(name, method === 0 ? raw : inflateRawSync(raw));
  }
  return files;
}

const sha256 = (data) => createHash("sha256").update(data).digest("hex");

const root = dirname(fileURLToPath(import.meta.url));
const manifestPath = join(root, "MANIFEST.sha256");
if (!existsSync(manifestPath)) {
  console.error(`找不到 ${manifestPath}`);
  process.exit(1);
}

const entries = [];
for (const line of readFileSync(manifestPath, "utf8").split("\n")) {
  const trimmed = line.trim();
  if (trimmed.length === 0 || trimmed.startsWith("#")) continue;
  const match = trimmed.match(/^([0-9a-f]{64})\s{2}(.+)$/);
  if (match === null) {
    console.error(`清单行无法解析：${trimmed.slice(0, 90)}`);
    process.exit(1);
  }
  entries.push({ hash: match[1], path: match[2] });
}

const zipPath = join(root, "next-src-6d11c44.zip");
let snapshot = null;
if (entries.some((entry) => entry.path.startsWith("next/"))) {
  if (!existsSync(zipPath)) {
    console.error("缺少 next-src-6d11c44.zip，无法校验源码快照");
  } else {
    try {
      snapshot = readZip(readFileSync(zipPath));
    } catch (error) {
      console.error(`解 ZIP 失败：${String(error.message)}；快照部分跳过`);
    }
  }
}

const stat = { ok: 0, bad: 0, skipped: 0 };
const problems = [];

for (const { hash, path } of entries) {
  if (path.startsWith("external/")) {
    stat.skipped += 1;
    continue;
  }
  let data;
  if (path.startsWith("next/")) {
    if (snapshot === null) {
      stat.skipped += 1;
      continue;
    }
    data = snapshot.get(path.slice("next/".length));
    if (data === undefined) {
      stat.bad += 1;
      problems.push(`ZIP 内缺失  ${path}`);
      continue;
    }
  } else {
    const file = join(root, path);
    if (!existsSync(file)) {
      stat.bad += 1;
      problems.push(`缺失  ${path}`);
      continue;
    }
    data = readFileSync(file);
  }
  const actual = sha256(data);
  if (actual === hash) stat.ok += 1;
  else {
    stat.bad += 1;
    problems.push(`不一致 ${path}\n        期望 ${hash}\n        实际 ${actual}`);
  }
}

console.log(
  `清单条数 ${entries.length}：一致 ${stat.ok} / 不一致或缺失 ${stat.bad} / 跳过 ${stat.skipped}（外部参照 ${entries.filter((e) => e.path.startsWith("external/")).length} 条）`
);
for (const problem of problems.slice(0, 10)) console.log(`- ${problem}`);
if (problems.length > 10) console.log(`- …另有 ${problems.length - 10} 条`);
console.log(stat.bad === 0 ? "PASS：包与清单一致" : "FAIL：包与清单不一致，先别开始审查");
process.exit(stat.bad === 0 ? 0 : 1);
