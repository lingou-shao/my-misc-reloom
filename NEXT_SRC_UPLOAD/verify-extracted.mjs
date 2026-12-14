#!/usr/bin/env node
/**
 * 校验仓库里的 next-src-extracted/ 是否与 MANIFEST_NEXT_SRC.sha256 一致。
 *
 * 用法（在仓库根目录）：node verify-extracted.mjs
 *
 * 为什么不用 sha256sum -c：清单里有注释分区，且路径是仓库相对路径，
 * sha256sum 在 Windows / macOS 上的分隔符处理不一致。这里纯 JS，三平台同行为。
 *
 * 双向检查：清单里的文件必须存在且哈希相等；目录里也不能有清单之外的文件。
 * 任何一条不符都以退出码 1 结束。
 */
import { createHash } from "node:crypto";
import { readFileSync, existsSync, readdirSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const root = dirname(fileURLToPath(import.meta.url));
const manifestPath = join(root, "MANIFEST_NEXT_SRC.sha256");
const srcDir = join(root, "next-src-extracted");

if (!existsSync(manifestPath)) {
  console.error(`找不到 ${manifestPath}；请在仓库根目录运行`);
  process.exit(1);
}
if (!existsSync(srcDir)) {
  console.error(`找不到目录 ${srcDir}；解压目录没有一起上传？`);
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

const problems = [];
let ok = 0;
for (const { hash, path } of entries) {
  if (!path.startsWith("next-src-extracted/")) {
    problems.push(`路径不在 next-src-extracted/ 下，清单可能被改过：${path}`);
    continue;
  }
  const file = join(root, ...path.split("/"));
  if (!existsSync(file)) {
    problems.push(`缺失   ${path}`);
    continue;
  }
  const actual = createHash("sha256").update(readFileSync(file)).digest("hex");
  if (actual === hash) ok += 1;
  else problems.push(`不一致 ${path}\n        期望 ${hash}\n        实际 ${actual}`);
}

// 反向：目录里多出来的文件，说明漏登记或被夹带
const listed = new Set(entries.map((entry) => entry.path));
const extra = [];
const stack = [[srcDir, "next-src-extracted"]];
while (stack.length > 0) {
  const [abs, rel] = stack.pop();
  for (const entry of readdirSync(abs, { withFileTypes: true })) {
    const childRel = `${rel}/${entry.name}`;
    if (entry.isDirectory()) stack.push([join(abs, entry.name), childRel]);
    else if (!listed.has(childRel)) extra.push(childRel);
  }
}

console.log(
  `清单条数 ${entries.length}：一致 ${ok} / 问题 ${problems.length} / 清单外文件 ${extra.length}`
);
for (const problem of problems.slice(0, 10)) console.log(`- ${problem}`);
if (problems.length > 10) console.log(`- …另有 ${problems.length - 10} 条`);
for (const path of extra.slice(0, 10)) console.log(`- 清单外 ${path}`);
if (extra.length > 10) console.log(`- …另有 ${extra.length - 10} 个清单外文件`);

const pass = problems.length === 0 && extra.length === 0 && ok === entries.length;
console.log(pass ? "PASS：解压目录与清单一致" : "FAIL：解压目录与清单不一致");
process.exit(pass ? 0 : 1);
