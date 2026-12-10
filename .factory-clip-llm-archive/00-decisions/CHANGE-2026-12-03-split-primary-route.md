# CHANGE：拆开「主路由」与「提示词模板来源」（设计阶段，2026-12-03）

## 用户诉求
> 在查询方式中选取主路由似乎连模板也同时复用了，这里应该只提供路由到哪一个类别的标签下。

即：主路由（primary_route）只决定「这个查询方式出现在哪个类别标签下」；用哪套提示词模板应该独立可选。

## 现状（实测证据）
`primary_route` 一个字段身兼两职：

| 作用 | 代码位置 |
|---|---|
| ① 类别归属（菜单分组） | `policy.py:49`（`i.primary_route == route_id`）、`suggest.py` 的 `category_pick` |
| ② 提示词来源 | `prompts.py:236-250`：`primary = settings.routes.get(intent.primary_route)` 取 prompt/fields/sections/query_type |

UI 标签原文「主路由（提示词来源）」（`settings_dialog.py:656`）——把两者绑死在一个下拉。
后果：想让一个查询方式出现在 A 类别下、但用 B 模板，做不到；改主路由会连带换模板。

## 决策过程（2026-12-03）
- 用户先选「不兼容直接改语义」，但我核实出 12 个无 prompt_override 的意图会失去提示词来源（code.legacy/zh.legacy/chem.legacy/math.legacy/general.explain 等全靠 primary_route 提供 2000-4000 字模板）→ 如实告知风险
- **用户改回兼容方案**：新字段 template_route，老意图自动兜底，主动改模板下拉即可分离

## 设计（向后兼容，不破坏现有 42 个意图）
给 intent 新增 **`template_route`** 字段：

1. **primary_route** = 类别归属（只管菜单分组，语义收窄）
2. **template_route** = 模板来源（新字段，管 prompt/fields/sections/query_type）
3. **兼容**：老配置没有 `template_route` → 升级时设为 `primary_route` 的值（行为与现在完全一致，零回归）
4. **UI**：查询方式编辑面板里，「主路由（提示词来源）」拆成两个下拉：
   - 「类别归属」→ primary_route
   - 「提示词模板」→ template_route（选项同现有模板下拉）
5. **prompts.py**：`compose_prompt` 里 `primary = settings.routes.get(intent.template_route or intent.primary_route)`
   - `query_type`、`fields`、`sections_guidance`、`main_prompt` 全改用 template_route
6. **不动**：`is_vision_intent`、菜单分组、拦截、缓存键、墓碑逻辑——它们继续用 primary_route

## 影响面（20+ 处，逐类处理）
- `models.py`：IntentOption 加 `template_route` 字段 + 序列化/反序列化
- `settings.py`：升级补字段、保存校验（template_route 必须指向存在的 route）
- `prompts.py`：compose_prompt 用 template_route
- `settings_dialog.py`：拆两个下拉、_flush_intent 写两个字段、_load_intent 回填
- 其它引用 primary_route 的地方**保持不动**（它们要的就是类别归属）

## 验证标准
1. 老配置（无 template_route）升级后 template_route == primary_route，行为不变
2. 新配置：主路由=A、模板来源=B → 查询方式出现在 A 类别下、用 B 的 prompt/fields
3. 图片方式不受影响
4. 全量 pytest 不退化（基线 9 failed；外部配置漂移的 v22/v23 失败单列）
5. 冻结哈希门同步（models/settings/prompts/settings_dialog 改动后更新期望）
6. 未 commit/push/打包（除非用户要求）

## 边界
- 这是数据模型改动，需 TDD：先写兼容门（老配置零回归）再写拆分门
- 备份改动前源码 + 配置
- 票据单独出，一次只做这一件事
