# 「加一个决策类别」时究竟生成了什么（逐项细拆）

> 实测源码：`settings.py:851-925` `sync_decision_model_templates` + `settings.py:829-848` `_derived_query_method` + `settings.py:801-806` `_fill_generic_fields`。
> 这是 `config-chain-relations.md` 的细拆补充，不改原文档。

## 触发点
决策模型配置页（`decision_model_categories`）新增一个类别，比如 **「量子纠缠」**。
`sync_decision_model_templates()` 一次性派生出 **5 样东西**，且三处**同名**（都叫"量子纠缠"）：

```plantuml
@startuml
title 加一个决策类别「量子纠缠」→ 自动派生的 5 样东西

skinparam componentStyle rectangle
skinparam componentBackgroundColor #F7F8FA

component "你在决策模型配置里加的类别\n① decision_model_categories\n  \"量子纠缠\": \"判别描述…\"" as CAT #FFF3CD

component "② 提示词模板的**名称**\nroutes[\"量子纠缠\"].label = \"量子纠缠\"\n+ id / enabled / query_type / kind\n（routes 里的一个空壳条目）" as LABEL

component "③ 提示词模板的 JSON（字段结构）\nroutes[\"量子纠缠\"].fields =\n  [title, what_is_it, core_meaning,\n   structure, examples, background,\n   perspectives, caveats]\nroutes[\"量子纠缠\"].sections =\n  每字段「【标题】读者问：…」\n（_fill_generic_fields 补通用8字段）" as JSON

component "④ 提示词模板的**正文**\nroute_prompts[\"量子纠缠\"] =\n  new_template_prompt()\n（通用完整提示词，不是空）" as PROMPT

component "⑤ 一条查询方式（类别标签下）\nintents.append({id/label:\"量子纠缠\",\n  hint:\"复用「量子纠缠」模板\",\n  primary_route:\"量子纠缠\",\n  template_route:\"量子纠缠\",\n  prompt_override:\"\", includes:[]})" as INTENT

CAT ==> LABEL : 自动建 route 空壳
CAT ==> JSON : fields/sections 补通用8字段
CAT ==> PROMPT : route_prompts 写默认提示词
CAT ==> INTENT : 自动建「复用主路由模板」查询方式

note bottom of INTENT
  三处中文同名 = 判别类别 = 模板名 = 查询方式名
  prompt_override 留空 = 表示"复用主路由模板"
  custom + derived_template_source 标记 =
  删类别时只连带删这一条，不碰你手改的其它查询方式
end note

@enduml
```

## 逐项对照表

| #   | 生成的东西              | 存在哪里                                                  | 由哪段代码                                     | 删除类别时                                |
| --- | ------------------ | ----------------------------------------------------- | ----------------------------------------- | ------------------------------------ |
| ①   | 类别 + 判别描述          | `decision_model_categories["量子纠缠"]`                   | 你手动编辑                                     | 源头被删                                 |
| ②   | 模板**名称**（空壳 route） | `routes["量子纠缠"]`，`label/id = 量子纠缠`                    | `settings.py:874-882`                     | `routes.pop`                         |
| ③   | 模板**JSON 字段结构**    | `routes["量子纠缠"].fields` + `.sections`（通用 8 字段）        | `_fill_generic_fields` `settings.py:801`  | 随 route 一起删                          |
| ④   | 模板**提示词正文**        | `route_prompts["量子纠缠"] = new_template_prompt()`       | `settings.py:890-892`                     | `prompts.pop`                        |
| ⑤   | 一条**查询方式**         | `intents` 数组加一项，`primary_route`/`template_route` 都指向它 | `_derived_query_method` `settings.py:829` | 按 `primary_route==rid` 或 `id==rid` 删 |

## 三个关键细节

1. **③ 和 ④ 是两回事**：③ 是"结果页有哪些字段卡、每张卡问什么"（`fields` + `sections`）；④ 是"发给模型的系统提示词正文"（`route_prompts`）。两者都在派生时自动生成。

2. **⑤ 刻意留空 `prompt_override`**：意思是"这个查询方式复用主路由模板"，不写自己的提示词。所以你在查询方式页看到它的"提示词"框是空的——这是设计，不是漏了。

3. **不是所有类别都走这套**：出厂自带的 10 个类别，它们的 route 带 `source_from_decision_model`、**不带** `derived_template_source`——④ 不会给出厂路由注入通用模板（留空回退到出厂详细 prompt）。只有**你新加的类别**才享受完整的 5 样派生。

## 反向：删除类别时
`old_ids - new_ids`（`settings.py:904-925`）按同样标记把 ②③④⑤ 连带删除，并清掉其它查询方式里指向它的 `includes` / `followup_route` 悬空引用——**但你在查询方式页手工新增/修改的其它条目不受影响**。

## 和你前面困惑的关联
你之前新建的 `my_route` 空白模板**没有 JSON 字段**——因为手动「+新增模板」走的是 `_add_route`（`settings_dialog.py:1680`），它**没调用** `_fill_generic_fields`，所以 fields/sections 是空的；而**通过决策类别自动派生**的模板（上面③）反而有完整 8 字段。两条建模板的路，行为不一致——这就是你那个"新建模板 JSON 字段没了"的根源。
