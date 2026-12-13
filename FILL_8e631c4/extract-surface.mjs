import { readFileSync } from "node:fs";

const root = "C:/Users/shaoz/Documents/GitHub/dsh-memory-loom";
const src = readFileSync(`${root}/src/tools.ts`, "utf8");
const lines = src.split("\n");

const starts = [];
for (let i = 0; i < lines.length; i++) {
  if (/^\t\ttool\(\{\s*$/.test(lines[i])) starts.push(i);
}

const tools = [];
for (let k = 0; k < starts.length; k++) {
  const from = starts[k];
  const to = k + 1 < starts.length ? starts[k + 1] : lines.length;
  const body = lines.slice(from, to);
  const nameLine = body.findIndex((l) => /^\t\t\tname: "/.test(l));
  const name = nameLine >= 0 ? body[nameLine].match(/name: "([^"]+)"/)[1] : "?";
  const pStart = body.findIndex((l) => /^\t\t\tparameters: \{\s*$/.test(l));
  const params = [];
  if (pStart >= 0) {
    for (let j = pStart + 1; j < body.length; j++) {
      const m = body[j].match(/^\t\t\t\t(\w+): \{\s*$/);
      if (m) {
        const key = m[1];
        let type = "";
        let required = false;
        for (let q = j + 1; q < body.length && !/^\t\t\t\t\},\s*$/.test(body[q]); q++) {
          const t = body[q].match(/^\t\t\t\t\ttype: "([^"]+)"/);
          if (t) type = t[1];
          if (/^\t\t\t\t\trequired: true/.test(body[q])) required = true;
        }
        params.push({ key, type, required });
        continue;
      }
      if (/^\t\t\t\},\s*$/.test(body[j])) break;
    }
  }
  const dLine = body.findIndex((l) => /^\t\t\tdescription: "/.test(l));
  const desc = dLine >= 0 ? body[dLine].match(/description: "([^"]*)"/)[1] : "";
  const engineCalls = [...new Set((body.join("\n").match(/engine\.[a-zA-Z_]+/g) || []))];
  const guards = body
    .filter((l) => /requireMaster|throw new Error|privacy\./.test(l))
    .map((l) => l.trim())
    .slice(0, 6);
  tools.push({ name, line: from + 1, params, desc, engineCalls, guards, len: body.length });
}

const out = [];
out.push(`# 旧版工具面（自动提取自 src/tools.ts，${tools.length} 个）\n`);
for (const t of tools) {
  out.push(`## ${t.name}  \n<sub>src/tools.ts:${t.line}（块 ${t.len} 行）</sub>\n`);
  out.push(`参数：`);
  if (t.params.length === 0) out.push(`- （无参数）`);
  for (const p of t.params) out.push(`- \`${p.key}\` : ${p.type}${p.required ? " **required**" : ""}`);
  out.push(`\n引擎调用：${t.engineCalls.length ? t.engineCalls.map((c) => `\`${c}\``).join(" ") : "（无）"}`);
  if (t.guards.length) out.push(`\n权限/守卫行（原文截取）：`);
  for (const g of t.guards) out.push(`- \`${g}\``);
  out.push(`\n描述首句：${t.desc.split("。")[0].slice(0, 90)}。\n`);
}
console.log(out.join("\n"));
