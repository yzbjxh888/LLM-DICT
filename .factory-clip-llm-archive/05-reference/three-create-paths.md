# 三条「新增」路径对照（决策类别 / 提示词模板 / 查询视角）

> 实测源码：`settings.py:851-925`（派生）、`settings_dialog.py:1692-1728`（_add_route）、`settings_dialog.py:953-982`（_add_intent）。
> 这是 `config-chain-relations.md` / `derived-template-five-things.md` 的第三张补充图。

## 总览：三条路各生成什么

```plantuml
@startuml
title 三条新增路径：决策类别 / 提示词模板 / 查询视角

skinparam componentStyle rectangle
skinparam componentBackgroundColor #F7F8FA

component "路径A：新增**决策模型类别**\n（自动派生，代码 sync_decision_model_templates）" as A #FFF3CD
component "A1 类别 B\nA2 route（空壳+标记）\nA3 fields+sections（通用8字段）\nA4 route_prompts（默认提示词）\nA5 查询方式（复用模板，override空）\n→ 5样齐全、三处同名" as AOUT

component "路径B：手动新增**提示词模板**\n（_add_route，UI「+新增模板」）" as B #E8F5E9
component "B1 route 空壳\n  id/label = 你输入的 my_route\n  query_type=free, kind=route\nB2 prompt = 你选的起始模板（或空）\nB3 fields = []  ← 空！\nB4 sections = [] ← 空！\nB5 不生成 route_prompts\nB6 不生成查询方式" as BOUT

component "路径C：手动新增**查询视角**\n（_add_intent，UI「+新增查询」）" as C #E3F2FD
component "C1 id = custom.N, label = 自定义查询N\nC2 primary_route = 当前选中的模板\nC3 template_route = 当前选中的模板\nC4 prompt_override =\n  「请解释这段内容，严格按 JSON 输出，\n    至少包含 title 与 answer。」\nC5 includes = []，不自动借用字段\n→ 只加一条 intent，不碰模板/类别" as COUT

A ==> AOUT
B ==> BOUT
C ==> COUT

note bottom of BOUT
  **不一致点**：B 路 fields/sections 是空的
  （没调用 _fill_generic_fields），
  而 A 路自动补通用8字段。
  这就是「新建模板 JSON 字段没了」的根源。
end note

note bottom of COUT
  C 路的 C4 是固定简短提示词，
  只要求 title+answer → 模型有时只给2字段。
  这就是「查询视角内容简短」的根源之一。
end note

@enduml
```

## 三条路径对照表

| 生成的东西 | A 新增决策类别（自动） | B 手动新增模板 | C 手动新增查询视角 |
|---|---|---|---|
| 决策模型类别 B | ✅ 你加的源头 | ❌ 不动 | ❌ 不动 |
| route（模板空壳） | ✅ 三处同名 | ✅ `my_route`，ID 只能英文 | ❌ 不动 |
| fields + sections（JSON 结构） | ✅ **通用 8 字段** | ❌ **空 `[]`** | ❌ 不动 |
| route_prompts（提示词正文） | ✅ 默认通用提示词 | ❌ 不生成（除非选了旧脚本模板，写进 route.prompt） | ❌ 不动 |
| 查询方式 intent | ✅ 自动建一条「复用模板」的 | ❌ 不生成 | ✅ 只建一条 `custom.N` |
| intent 的提示词 | 留空＝复用模板 | — | ✅ 固定简短 prompt_override |
| 命名 | 类别=模板=查询方式，**三处同名** | 模板 ID 你填；没建查询方式 | `custom.N` / 「自定义查询 N」 |

## 三条路的关键差别（你说"混乱"的根源）

1. **A 路（决策类别）是"全自动一条龙"**：加一个类别，5 样齐全、三处同名。这是设计者最想让你走的路。
2. **B 路（手动模板）只建了空壳**：fields/sections 是空的——**跟 A 路不一致**。所以手动建模板后结果页没字段卡、请求没写作要求。这是我前面说的"两条建模板路行为不一致"。
3. **C 路（手动查询视角）只加一条 intent**：它挂在"当前选中的模板"下（`primary_route`/`template_route` 都是当前模板），但自带一句**固定简短提示词**（只要求 title+answer）——所以新建的查询视角回答会偏短。
4. **三条路彼此独立**：B 建模板不会自动建查询方式；C 建查询方式不会自动建模板；只有 A 会把三者串起来。你想"新建模板→查询方式复用"，得走 B 建模板后，再用 C 或 A 的派生来建查询方式——中间那步 C 的提示词是固定的，不会自动帮你复用 B 模板的字段。

## 一处待确认的设计取舍（你之前说要想清楚）
- B 路要不要也像 A 路一样**自动补通用 8 字段**？补了 → 手动模板和派生模板行为一致；不补 → 保持"空白模板真空白"，但用户得自己一个个加字段。
- 中文 ID：B 路 `_add_route` 强制英文标识符，但现有 11 个路由里 10 个是中文——数据层支持中文，UI 校验是多余的。
