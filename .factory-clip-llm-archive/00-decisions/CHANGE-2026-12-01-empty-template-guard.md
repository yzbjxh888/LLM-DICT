# CHANGE：模板正文被清空后请求只剩系统契约（空模板守卫）

状态：已实施
日期：2026-12-01
仓库：/home/zhang/Vault/Code/clip-llm0.2-dev-workbuddy

## 一、用户原文与症状

> 调整决策模型 JSON 字段后会生成一个通用提示词模板，修改那个通用提示词模板后请求大模型返回了错误的内容。

用户进一步确认：新增「哲学术语」类别 → 派生出通用模板 → 改模板字段 → 预览里的提示词只剩【输出契约】和【JSON 转义铁律】，没有模板正文，输出字段仍是原来的 8 个。

## 二、实测证据

1. 配置 `~/.config/clip-llm02/settings.json`：`decision_model_categories["哲学术语"]` 存在，`routes["哲学术语"]` 存在，但 `route_prompts["哲学术语"] == ""`、`routes["哲学术语"]["prompt"] == ""`，对应查询方式的 `prompt_override` 也是空；`fields` 仍是出厂 8 个。
2. `prompts.py:201-280 compose_prompt()`：`main_prompt = intent.prompt_override or edited_prompt(route_prompts) or routes[rid]["prompt"]`，三者全空 → `parts = [contract, escape_rules]`，请求没有任务描述。
3. `json_render.py:935-953 render_local_preview()` 显示 `composed.prompt[:1400]`，所以预览里看不到正文。
4. `settings.py:1201-1208 _validate_templates()` 原先只检查 `route_prompts` 的孤儿键；实测 `validate(Settings(当前配置))` 返回 **0 错误**，空组合能正常保存。
5. 正常路径复现通过：加类别 → 改模板 JSON 的 `fields`/`prompt` → `apply_route_template_json` 正确写入，`compose_prompt` 输出新字段、新正文和契约。所以缺陷不在正常编辑路径，而在**空值没有校验**。

## 三、根因

三类提示词来源（查询方式专属 → 用户模板 → 路由出厂）可以同时为空而通过保存校验；运行时 `compose_prompt` 没有兜底，于是发给模型的只有系统输出契约与 JSON 转义规则，没有「要解释什么、按什么角度」的任务描述，模型返回无意义内容。

## 四、修复（用户选择：保存时拦下并提示）

- RED：`tests/test_empty_template_guard.py` 先写，`1 failed, 3 passed`——空组合未被拦下。
- GREEN：`_validate_templates()` 增加规则——对每个有 `primary_route` 且路由存在的查询方式，若 `prompt_override`、`route_prompts[rid]`、`routes[rid]["prompt"]` 三者全为空，报 `ValidationError(tab="prompts", message="模板正文和查询方式提示词不能同时为空：<rid>")`。
- 兜底行为保持不变（用户未选择运行时兜底），空配置会在设置页显示 ⚠ 并拒绝写盘。
- 影响分析：`impact(_validate_templates)` 为 LOW/exact。
- 全量：`9 failed, 937 passed, 177 subtests passed in 64.40s`，9 个失败与基线一致，无回归。

## 五、用户操作提示

当前磁盘配置里的「哲学术语」已经是空模板状态。装上含本修复的版本后，打开设置会看到 ⚠「模板正文和查询方式提示词不能同时为空：哲学术语」，需要在提示词模板页把该模板的正文写回去（或给这条查询方式写专属提示词）才能保存。
