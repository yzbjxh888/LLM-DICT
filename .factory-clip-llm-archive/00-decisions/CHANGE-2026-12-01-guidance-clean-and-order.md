# CHANGE：剥离发给模型的展示包装 + sections 按字段顺序显示

状态：已实施
日期：2026-12-01
仓库：/home/zhang/Vault/Code/clip-llm0.2-dev-workbuddy

## 一、用户原文

> 注释似乎也进入了模型请求中。
> 还有一个问题，提示词模板的顺序与大模型返回的顺序不一致。

## 二、实测证据

1. 用户真实配置下 `compose_prompt` 正文原样包含 `background：【谁提出的】（注释：必要的历史、起源或发展脉络；无可靠来源要写明）`——模型把整个「【标题】（注释：…）」当输出格式照抄，结果页出现 `④ 谁提出的` + 一整段被复制的包装文字。
2. 配置里 `sections` 键是字母序（background/caveats/core_meaning…），`fields` 才是结构顺序（what_is_it/core_meaning/structure…）。`compose_prompt` 按 `fields` 取 sections，模型返回其实按 fields 走；「顺序不一致」是编辑框 JSON 的字母序造成的视觉错觉。
3. 影响分析：`route_template_json` 为 HIGH（10 个上游符号），已事前警告。

## 三、修复

- RED：`tests/test_guidance_clean_and_order.py` 先写，`3 failed, 1 passed`。
- GREEN：
  - `prompts.py` 新增 `_writing_requirement()`：从「【标题】（注释：要求）」提取纯要求；有（注释：…）取其内容，否则去掉【】前缀；只去首尾分号，保留句号。
  - `compose_prompt()` 的字段写作要求改为用 `_writing_requirement()` 生成，【】标题与（注释：）包装不再发给模型；标题只用于结果页显示（0.2.51 的 section_label_map）。
  - `settings.py:route_template_json()` 序列化时按 `fields` 顺序排 sections（先 fields 内有值的键，再其它键），仅影响编辑区展示与用户保存的顺序，不改变数据结构语义。
- 测试同步：上一轮 `test_section_guidance_in_prompt.py` 的两条断言从「整段原文进请求」更新为「纯要求进请求、包装不进」，断言结构保留。
- 全量：`9 failed, 951 passed, 177 subtests passed in 78.00s`，9 项失败与基线一致，无回归。

## 四、真实配置复验

- 发给模型的字段要求：`what_is_it：一句话说清这是什么…` 等 7 条纯文案；`注释：` / `【谁提出的】` / `填写显示标题` 全部不在正文中。
- 编辑框 sections 顺序与 fields 顺序完全一致（what_is_it → core_meaning → structure → examples → background → perspectives → caveats）。
