<!-- 由 _pkg-build/extract-surface.mjs 自动生成，未经人工润色；脚本随包保留在同一目录 -->

# 旧版工具面（自动提取自 src/tools.ts，17 个）

## memory_search  
<sub>src/tools.ts:104（块 151 行）</sub>

参数：
- `query` : string **required**
- `identity` : string
- `limit` : integer

引擎调用：`engine.searchFor` `engine.now` `engine.timezoneOf` `engine.store` `engine.config`

权限/守卫行（原文截取）：
- `requireMaster(actor);`
- `if (!config.privacy.masterCrossIdentity) throw new Error("memory-loom: 跨用户查询已在配置中关闭");`

描述首句：在长期记忆里搜索关于当前用户的事实、共同经历与长期规矩（用户要求一直遵守的偏好）。

## memory_write  
<sub>src/tools.ts:255（块 47 行）</sub>

参数：
- `text` : string **required**
- `kind` : string
- `pinned` : boolean
- `tags` : array
- `aliases` : array

引擎调用：`engine.writeFact`

描述首句：把一件值得长期记住的事写进记忆。

## memory_forget  
<sub>src/tools.ts:302（块 65 行）</sub>

参数：
- `id` : integer
- `ref` : string
- `permanent` : boolean

引擎调用：`engine.forgetPreference` `engine.forget`

描述首句：忘记一条记忆。

## memory_settle  
<sub>src/tools.ts:367（块 34 行）</sub>

参数：
- `id` : integer **required**
- `accept` : boolean **required**

引擎调用：`engine.settle`

描述首句：落实一条「时间待确认」：记忆块里某行后面写着「时间待确认」时，先问用户，等用户明确表态后再调用。

## memory_resolve  
<sub>src/tools.ts:401（块 38 行）</sub>

参数：
- `id` : integer **required**
- `outcome` : string **required**
- `note` : string

引擎调用：`engine.resolve`

描述首句：给一条计划收尾。

## memory_profile  
<sub>src/tools.ts:439（块 21 行）</sub>

参数：
- （无参数）

引擎调用：`engine.profile` `engine.diaryMirror` `engine.timezoneOf` `engine.now`

描述首句：查看当前记忆概览：人设卡、自我叙述、对这个人的印象和各类记忆数量。

## memory_persona  
<sub>src/tools.ts:460（块 56 行）</sub>

参数：
- `action` : string **required**
- `zone` : string
- `text` : string
- `confirm` : boolean
- `overlay` : boolean

引擎调用：`engine.store` `engine.lockPersona` `engine.writePersona`

权限/守卫行（原文截取）：
- `requireMaster(actor);`
- `if (zone.length === 0) throw new Error("memory-loom: 需要指定 zone");`
- `if (text.trim().length === 0) throw new Error("memory-loom: update 需要 text");`

描述首句：查看或修改人设卡。

## memory_identity  
<sub>src/tools.ts:516（块 97 行）</sub>

参数：
- `action` : string **required**
- `name` : string
- `evidence` : string
- `claimId` : integer
- `identityId` : string
- `keepFacts` : boolean

引擎调用：`engine.timezoneOf` `engine.exportData` `engine.store` `engine.now` `engine.erase`

权限/守卫行（原文截取）：
- `if (targetId$1 !== actor.id && actor.role !== "master") throw new Error("memory-loom: 只能导出自己的记忆");`
- `* Claim sits before `requireMaster` on purpose. A claim is what the`
- `if (actor.role === "master") throw new Error("memory-loom: 主人身份不需要认领");`
- `if (name$1.length === 0) throw new Error("memory-loom: claim 需要 name");`
- `requireMaster(actor);`
- `if (!Number.isInteger(claimId)) throw new Error("memory-loom: approve/reject 需要 claimId");`

描述首句：身份管理：查看当前身份（show）、导出记忆（export）、列出所有身份、认领身份、审批或拒绝认领、按用户要求清除记忆。

## memory_expand  
<sub>src/tools.ts:613（块 33 行）</sub>

参数：
- `ref` : string **required**
- `offset` : integer

引擎调用：`engine.identityOf` `engine.store`

描述首句：。

## memory_pack  
<sub>src/tools.ts:646（块 34 行）</sub>

参数：
- `title` : string **required**
- `text` : string **required**
- `ref` : string

引擎调用：`engine.identityOf`

描述首句：把一段叙述整理后单独存下来，并挂到某个钩子上（ref 可选）。

## memory_index  
<sub>src/tools.ts:680（块 71 行）</sub>

参数：
- `action` : string **required**
- `query` : string
- `ref` : string

引擎调用：`engine.identityOf`

描述首句：查看或调整记忆索引：view 看当前驻留的钩子，search 在全部钩子里找，promote 把一条提到索引顶部，rebuild 重建，gc 清掉「钩子已被删除」的孤儿正文。

## memory_doctor  
<sub>src/tools.ts:751（块 12 行）</sub>

参数：
- （无参数）

引擎调用：（无）

描述首句：记忆自检：逐项检查库连接、库文件、WAL、journal 模式、完整性、各表数量、最近一次召回、prompt 三块的连续失败，指出记忆读不出来的具体位置。

## memory_attribution  
<sub>src/tools.ts:763（块 9 行）</sub>

参数：
- （无参数）

引擎调用：`engine.store`

描述首句：主体归属自检（只读）：统计库里每条记忆的主体是用户、助手还是未确认，按来源与类型分组给出数量与比例，并列出因主体未确认被拒绝的收尾/改期次数。

## memory_demo  
<sub>src/tools.ts:772（块 6 行）</sub>

参数：
- （无参数）

引擎调用：（无）

描述首句：三十秒演示：在一个一次性的内存库里走完「你说要做某事 → 到日子 → 它回来问 → 你答了 → 记成事实」，全程不读也不改真实记忆。

## memory_import  
<sub>src/tools.ts:778（块 133 行）</sub>

参数：
- `source` : integer
- `path` : string
- `confirm` : boolean
- `dismiss` : boolean
- `aliases` : boolean
- `limit` : integer

引擎调用：`engine.now` `engine.timezoneOf` `engine.store` `engine.rebuildAliases` `engine.dailyCalls`

权限/守卫行（原文截取）：
- `requireMaster(actor);`

描述首句：把别的记忆插件留下的记忆搬进本插件。

## memory_handoff  
<sub>src/tools.ts:911（块 9 行）</sub>

参数：
- （无参数）

引擎调用：（无）

描述首句：生成一张交接卡：我是谁、我们的关系、不能破的规矩、未完成的事，供换会话或换模型时快速接上。

## memory_episodes  
<sub>src/tools.ts:920（块 871 行）</sub>

参数：
- `query` : string
- `days` : integer
- `limit` : integer

引擎调用：`engine.now` `engine.store` `engine.timezoneOf` `engine.dailyCalls` `engine.config` `engine.diaryMirror` `engine.archiveVerify`

描述首句：列出记忆里的事件块：每块是一次相对完整的经历，带标题、摘要、时间、类型和关联事实数，按时间倒序。

