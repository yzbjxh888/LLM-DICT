# 变更：其他视角按自己的提示词走 + 0.2.60 打包（2026-12-03）

## 用户要求
1. 改之前先做源码备份 + 打包（已完成）
2. 「其他视角」的独立模板没生效、包含了 JSON 请求——截图"历史背景与起源"，提示词写"严格按 JSON 输出，至少包含 title 与 answer"，但模型实际按通用解析 7 字段输出

## 诊断（实测证据）
- 截图条目是 `other_views.items[origin]`，`from_other_view()` 转成 intent 时：
  - `primary_route = 通用解析`（默认）
  - `prompt_override = view.prompt`
- X 修复（有 override 也发字段要求）导致：这个 intent 被强制附加通用解析的 7 字段写作要求 + `query_type=general` 输出契约
- 实际发给模型的 prompt = 视角提示词 + 7 字段 + 契约 → 模型按 7 字段输出（①回答②它是什么③简要解释④多视角⑤要点⑥例句⑦注意），视角提示词被淹没

## 用户拍板
其他视角用自带的 title+answer 结构：不给它附加通用解析的字段要求和契约，让它按自己的提示词走。

## 改动
`src/clipllm02/prompts.py::compose_prompt`：开头识别 `view.` 前缀 intent → 直接返回
- `prompt` = 视角自己的 prompt_override
- `query_type="view"`, `fields=("title","answer")`
- 不附加 sections_guidance / CONTRACT_TEMPLATE / escape_rules

## TDD
新增 `tests/test_other_view_own_prompt.py`（2 门）：
- 请求不含通用 7 字段/契约、保留视角提示词；结果页能渲染 title/answer
- RED 1 failed（含【字段写作要求】）→ GREEN 2 passed → 反证（禁用 view 分支）RED → 还原 GREEN

## 冻结哈希同步（3 处）
- prompts.py: 62a02067… → f1acfa75…
- pyproject.toml: 1652b47b… → bd7f55d3…（bump 0.2.60）
- __init__.py: ec428d50… → 5d34bdd9…（bump 0.2.60）

## 验证
- 冻结门 13 passed；相关套件 27 passed
- 全量两段：part1 8 failed/401 passed + part2 8 failed/777 passed；0 新增失败（老基线 + v22/v23 配置漂移）
- 修复后实际请求：prompt 只剩视角提示词一句，query_type=view，fields=title/answer

## 备份与打包
- 源码备份：`~/.hermes/skills/.curator_backups/clip-before-other-view-20261203-183458/source-before-other-view.tar.gz`（252 项）
- 配置备份：同目录 user-config.tar.gz（配置 sha 377f5b30…）
- 0.2.60 deb：`dist/clipllm02_0.2.60_amd64.deb`
  - 第一次打包（bump 后、改 prompts 前）sha `1c783f67…`
  - **最终重打包（含其他视角修复）sha `210410a2c89d86929063daf5fc155367ef6947686738dbe8cb1c46601e7c5d87`**
  - 包内确认 view 分支 YES、import ok 0.2.60
- README badge / pyproject / __init__ 均 0.2.60

## 边界/风险（如实告知）
- 其他视角现在**不附加 JSON 转义铁律**——完全按用户"不给契约"的选择。若模型返回非法 JSON（反斜杠问题），可能解析失败显示原文。用户要求如此，未擅自保留精简契约。
- 未 commit/push；未改真实配置（除备份只读）；凭据未触碰

## 待办
- 用户需重装 0.2.60 deb 后重启软件才能看到效果（运行进程仍是旧代码）
