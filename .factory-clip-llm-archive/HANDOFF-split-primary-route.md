# HANDOFF — 拆开主路由与提示词模板来源（交给 superpowers）

> 本文件自包含。新会话只需读本文件 + CHANGE，不需读对话。

## 1. 任务与用户拍板
用户发现「查询方式里选主路由，连模板也同时复用了」，要求：主路由只决定「路由到哪个类别标签下」，模板独立可选。
- 先选不兼容方案，我核实出 12 个无 prompt_override 意图会失去提示词来源 → 用户改回**兼容方案**
- 最终：**新增 template_route 字段，老配置自动兜底（= primary_route），用户主动改模板下拉时才分离，零回归**

证据：`CHANGE-2026-12-03-split-primary-route.md`（含 20+ 处影响面实测）。

## 2. 实施要点
1. `models.py`：IntentOption 加 `template_route: str | None`，序列化/反序列化带上
2. `settings.py`：配置升级时为无 template_route 的意图补 `template_route = primary_route`；保存校验 template_route 必须指向存在的 route
3. `prompts.py:236-250`：`compose_prompt` 里 `primary = settings.routes.get(intent.template_route or intent.primary_route)`，query_type/fields/sections_guidance/main_prompt 全走这个值
4. `settings_dialog.py:656` 附近：把「主路由（提示词来源）」一个下拉拆成两个——「类别归属」(primary_route) + 「提示词模板」(template_route)；`_flush_intent` 写两个字段、`_load_intent` 回填两个
5. **不动**：is_vision_intent / 菜单分组(policy/suggest) / 拦截 / 缓存 / 墓碑 / includes 借用机制——它们继续用 primary_route

## 3. TDD 顺序（先兼容门再拆分门）
- 门1（兼容）：老配置无 template_route → 升级后 template_route == primary_route；compose_prompt 行为与改造前逐字一致
- 门2（拆分）：template_route ≠ primary_route 时，主路由=A 出现在 A 类别下、用 B 的 prompt/fields/query_type
- 门3：图片方式不受影响
- 反证：破坏兼容门/拆分门各产生具名失败，还原 sha 一致

## 4. 验证
- 全量 pytest 不退化（当前基线：part1 8 failed/428 passed + part2 3 failed/725 passed；失败为外部配置漂移 v22/v23 门 + 1 长期基线，与本票无关）
- 冻结哈希门同步（models/settings/prompts/settings_dialog 改动后更新 FROZEN_HASHES 期望值，断言逻辑不动）
- 备份改动前源码+配置；未 commit/push/打包（除非用户要求）

## 5. 备份
改动前先备份到 `~/.hermes/skills/.curator_backups/`。当前 HEAD f71172d（0.2.57 已发布），本地已有 0.2.59 的未提交修复（json_render/cards）——**注意别覆盖它们**，改动要叠加。

## 6. 交互约束
场景先行、选项写体验代价、没回答≠同意、看原文证据；只做这一票。
