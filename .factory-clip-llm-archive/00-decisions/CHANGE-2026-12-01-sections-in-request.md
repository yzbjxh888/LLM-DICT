# CHANGE：模板 sections 引导语没有进入实际请求

状态：已实施
日期：2026-12-01
仓库：/home/zhang/Vault/Code/clip-llm0.2-dev-workbuddy

## 一、用户原文

> 配置模型后成功了，但是我修改提示词模板后，软件似乎没有遵循我的修改对大模型进行请求。

用户贴出模板 JSON（「哲学用语」，sections 中已改为「【作者是谁】给出哲学家名称。」「【争论过程】怎么进行交互的。」等）以及模型返回——返回的仍是通用的「它是什么 / 核心意思 / 结构 / 例句 / 背景 / 多视角 / 注意」结构。

## 二、实测证据

1. 当前配置 `~/.config/clip-llm02/settings.json` 中 `routes["哲学用语"]["sections"]` 确实保存了用户改的四句文案；`route_prompts["哲学用语"]` 是 137 字通用模板。
2. 实测 `compose_prompt(Settings(d).intent("哲学用语"), Settings(d))`：`作者是谁 / 争论过程 / 争议内容 / 争议与注意` 在 `composed.prompt` 中**全部为 False**。
3. `prompts.py:201-280 compose_prompt()` 的正文来源只有三处：`intent.prompt_override` → `route_prompts[rid]`（模板 JSON 的 prompt 字段）→ `routes[rid].prompt`；`sections` 只在 `intent.includes[].sections` 显式引用时才通过 `extract_section()` 加入 fragments。该查询方式的 `includes` 为空。
4. 因此模型只收到通用提示词 + 8 个字段名，按通用结构作答——与用户观察完全一致。

## 三、根因

模板页的 `sections`（每个字段「写什么」的引导语）是配置里的事实源，但请求组装链路从未读取它；用户改了设置却不会发给模型。不是用户操作错误，是请求组装缺陷。

## 四、修复（用户选择：把 sections 附进请求正文）

- RED：`tests/test_section_guidance_in_prompt.py`，`2 failed, 1 passed`——改过的 sections 文案不进请求。
- GREEN：`compose_prompt()` 在 `intent.prompt_override` 为空时，按 `fields` 顺序把 `primary["sections"]` 的文案组成「【字段写作要求（按此顺序）】」附加到正文；已在主提示词里出现过的原文不重复附加；token 预算计算包含这段新增文本。
- `impact(compose_prompt)` 为 **CRITICAL**（12 个上游符号、9 条执行流），已事前警告；用「不重复附加」+ 红绿测试 + 全量套件兜底。
- 全量：`9 failed, 940 passed, 177 subtests passed in 66.09s`，9 项失败与基线一致，无回归。
- 用户真实配置复验：「哲学用语」的四句文案现在全部出现在 `composed.prompt` 中（True）。
