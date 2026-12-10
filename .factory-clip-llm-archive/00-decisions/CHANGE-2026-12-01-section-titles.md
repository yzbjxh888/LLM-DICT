# CHANGE：结果页标题跟随模板 sections 的【】文字

状态：已实施
日期：2026-12-01
仓库：/home/zhang/Vault/Code/clip-llm0.2-dev-workbuddy

## 一、用户原文与诉求

> 修改提示词模板后返回内容仍是通用结构，似乎修改提示词没有影响请求大模型的 json 结构。

用户贴出模板 JSON（sections 已改为「【谁说的】哪个哲学家提出的。」「【现状】当下最主流的观点是什么。」等）和模型返回。经核对，模型内容其实已按 sections 生成，但结果页标题仍是旧的固定标签。用户选择：让显示标题跟着 sections 的【】文字变。

## 二、实测证据

1. 用户配置里「哲学术语」类别和 sections 已正确保存；`compose_prompt` 中「谁说的 / 争论过程 / 争论内容 / 现状 / 争议与注意」全部为 True（上一轮 sections 进请求的修复已生效）。
2. 模型返回内容与用户 sections 逐条对应：structure→「当下主流观点认为…」、examples→「主要争论集中在…」、background→「该概念由哈贝马斯提出」、perspectives→「这一思想发展自…」。
3. 但结果页标题来自 `json_render.py:64 FIELD_LABELS` 的固定映射：`what_is_it→它是什么`、`examples→例句`、`structure→结构`、`perspectives→多视角`、`caveats→注意`、`background→背景`；渲染器不读 sections。
4. JSON 键名由 `fields` 决定，用户此次未改 fields，所以字段名不变——这是「JSON 结构没变」的真相。

## 三、修复

- RED：`tests/test_section_title_in_result.py` 先写，`ImportError`（helper 不存在）→ 再补断言，`2 failed, 1 passed`。
- GREEN：
  - `json_render.py` 新增 `section_label_map(sections)`：从「【标题】说明」提取标题；
  - `render_json_result(..., section_labels=None)` 与 `_render_data(..., section_labels=None)` 增加可选参数，标题优先用传入的标签，未传时保持出厂固定映射；
  - `app.py` 新增 `_section_labels_for_tab(tab)`：从 `tab.last_selection.intent_id` 找到当前路由，取其 sections 生成标签；两处结果渲染调用（缓存命中 / worker 完成）均传入。
- 影响分析：`render_json_result` 为 **CRITICAL**（10 个上游符号），已事前警告；新参数默认 None、不传即零行为变化。
- 全量：`9 failed, 943 passed, 177 subtests passed in 64.08s`，9 个失败与基线一致，无回归。
- 真实配置复验：标签提取为 `{background: 谁说的, caveats: 争议与注意, examples: 争论内容, perspectives: 争论过程, structure: 现状, what_is_it: 它是什么}`；渲染 HTML 中新标题全 True，旧标题「结构 / 例句 / 背景」全 False。

## 四、说明

- 这只改显示标题，不改 JSON 键名。若用户要改键名本身，需改 `fields` 并同步补 `FIELD_LABELS`，属于另一项变更。
- 追问模式和缓存命中路径都经过同一个渲染函数，都会跟随 sections。
