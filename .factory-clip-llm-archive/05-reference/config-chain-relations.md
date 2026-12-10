# clip-llm02 配置链路关系图（2026-12-03 实测）

本文用 PlantUML 组件图描述真实数据关系。所有节点/箭头均已对照源码核实（文件:行号见文末）。
渲染方式：支持 PlantUML 的 Markdown Viewer / 在线 plantuml.com。

```plantuml
@startuml
title clip-llm02 配置链路：决策模型 → 模板 → 查询视角 → 通用 JSON 请求

skinparam componentStyle rectangle
skinparam ArrowColor #444444
skinparam componentBackgroundColor #F7F8FA
skinparam packageBackgroundColor #EEF2F7

package "① 决策模型（源头 B）" {
  component "decision_model_categories\n决策模型类别 + 判别描述\n（10 类，全中文 ID）" as CAT
  note right of CAT
    设置页「决策模型配置」里就地编辑
    cards.py: edit_category / add_category / delete_category
  end note
}

package "② 模板层（派生 A）" {
  component "routes\n提示词模板\n（12 个：10 类别派生 + 图片 + 自建）" as ROUTE
  component "route_prompts\n用户编辑的模板文案" as RP
  component "fields / sections\n字段清单 + 读者问文案\n（【标题】读者问：…）" as FIELDS
}

package "③ 查询视角（菜单项）" {
  component "intents\n42 个查询方式\nprimary_route = 类别归属\ntemplate_route = 模板来源（票24）\nprompt_override = 专属提示词\nincludes = 借用片段" as INTENT
  note right of INTENT
    设置页「查询方式」：
    类别归属下拉 → primary_route
    提示词模板下拉 → template_route
    借用其他路由片段 → includes
    提示词 → prompt_override
  end note
}

package "④ 请求组装" {
  component "compose_prompt()\nprompts.py:236-317" as COMPOSE
  component "main_prompt\n优先级：prompt_override\n> route_prompts > routes.prompt" as MAIN
  component "sections_guidance\n按 fields 顺序取 sections" as GUIDE
  component "CONTRACT_TEMPLATE\n严格 JSON + fields 清单" as CONTRACT
  component "最终 system prompt" as SYS
}

component "大模型接口" as LLM
component "结果页渲染\njson_render.py" as RENDER

' 主链
CAT ==>|"sync_decision_model_templates\nB→A 单向派生：增类别→建模板+查询方式\n删类别→只删派生项"| ROUTE
ROUTE --> RP : 用户编辑写入（不回写类别）
ROUTE --> FIELDS : fields / sections
INTENT -->|"primary_route：类别归属\n（菜单分组 / 拦截 / 缓存 / 图片判定）"| CAT
INTENT -->|"template_route：模板来源\n（老配置自动=primary_route）"| ROUTE
INTENT -->|"includes：借用别的模板字段"| FIELDS
INTENT --> MAIN
ROUTE --> MAIN
RP --> MAIN
FIELDS --> GUIDE
MAIN --> COMPOSE
GUIDE --> COMPOSE
CONTRACT --> COMPOSE
COMPOSE --> SYS
SYS --> LLM
LLM --> RENDER

@enduml
```

## 一句话读懂

**决策模型类别（B）是源头**：加一个类别 → 自动派生一个同名模板（routes）+ 一条同名查询方式；删类别 → 只删它派生的那两项。**B 永不被反向改写**。

**模板（A）是内容**：每个模板有 fields（字段清单）+ sections（每个字段的"读者问"文案）+ prompt（系统提示词）。用户编辑写进 `route_prompts`，不回写 routes。

**查询视角（意图）是"菜单项"**：它有两个指针（票 24 拆开后）——
- `primary_route`：**归到哪个类别标签下**（只管分组、拦截、缓存、图片判定）
- `template_route`：**用哪套模板**（管 prompt / fields / sections / query_type）
- 老配置没有 `template_route` 时自动 = `primary_route`，所以行为不变

**通用 JSON 请求**是组装结果，四段拼接：
1. `main_prompt`：prompt_override（专属）> route_prompts（用户编辑）> routes.prompt（出厂）
2. `sections_guidance`：按 fields 顺序，把 sections 的"读者问"文案写进请求
3. `includes` 借来的别的模板字段片段（超 token 预算会被丢）
4. `CONTRACT_TEMPLATE`：严格 JSON + 明确字段清单

## 设置页接口 ↔ 字段对照

| 设置页位置 | 改的字段 | 作用 |
|---|---|---|
| 决策模型配置（类别卡） | `decision_model_categories` | 源头：增删类别会派生模板+查询方式 |
| 提示词模板 → 新增模板 | `routes`（+ `route_prompts`） | 建模板；当前**没自动带通用 8 字段**（待修） |
| 提示词模板 → 字段名/显示标题/读者问 | `routes[].fields` / `sections` | 决定结果页有哪些卡片、每张卡问什么 |
| 查询方式 → 类别归属 | `intents[].primary_route` | 菜单分组 |
| 查询方式 → 提示词模板 | `intents[].template_route` | 用哪套模板（票 24 新拆） |
| 查询方式 → 借用其他路由片段 | `intents[].includes` | 从别的模板借字段片段（当前是手敲文本，待改下拉） |
| 查询方式 → 提示词 | `intents[].prompt_override` | 专属提示词，优先级最高 |

## 源码证据（file:line）
- `settings.py:851` `sync_decision_model_templates`：B→A 单向派生
- `settings.py:406` `migrate_template_routes`：老配置补 template_route
- `prompts.py:236-317` `compose_prompt`：模板来源 + 四段组装
- `prompts.py:18-28` `CONTRACT_TEMPLATE`：严格 JSON 契约
- `prompts.py:42-64` `GENERIC_TEMPLATE`：通用 8 字段 + 读者问文案
- `settings_dialog.py:656/660/669/678`：查询方式四个接口
- `policy.py:49` / `suggest.py`：primary_route 管菜单分组
