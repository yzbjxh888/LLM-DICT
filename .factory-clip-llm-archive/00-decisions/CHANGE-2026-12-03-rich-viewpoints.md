# CHANGE：全局修复「查询视角切换后内容时多时少」（2026-12-03）

## 用户诉求（原文）
> 我要的是每次进行查询视角的调整时内容都是丰富的，而不是只改这一个提示词。

即：全局机制，让所有查询视角稳定输出丰富内容，不逐个改提示词。

## 根因（实测铁证，我推翻了自己 4 个错误假设）

用户对同一段 `fn main(){}` 选「命令行解释」视角，有时长（逐符号全字段）、有时短（只有 title + answer）。

实测：
- 存盘 `2026-12-03_fn main() {_d31ea2a9.md` 正文 802 字符、`cat main.rs` 那次 632 字符——同一意图、不同长度
- 直接组装两次的 `build_request_prompt`：**prompt 完全一样（730 字）**，都含"逐符号解释命令行"、都不含 8 字段清单
- 所以不是输入不同、不是提示词对象错、不是截断——**是模型对同一 prompt 的输出随机性**：prompt 只要求"至少 title 与 answer"，模型有时给最少、有时多给

## 机制根因
`prompts.py:285`：
```python
if intent.prompt_override.strip():
    fields_text = "以上方列出的字段清单为准"   # ← 上方只有简短 override
else:
    fields_text = "、".join((primary.get("fields") or []) + extra_fields)
```
- 42 个意图中 **31 个带 prompt_override**，全部走"以上方列出的字段清单为准"
- 而"上方"只有那条简短 override（如"至少 title 与 answer"），没有完整字段清单
- 对比：不带 override 的意图 prompt 3018–4687 字、字段范围明确列 7–10 个字段 → 稳定丰富

## 全局修法（不碰任何具体提示词文案）
在 `compose_prompt()` 构造 `fields_text` 时，**带 override 的意图也用其所属路由的 `fields` 生成明确清单**：
```python
if intent.prompt_override.strip():
    route_fields = (primary.get("fields") or [])
    fields_text = "、".join(route_fields) if route_fields else "以上方列出的字段清单为准"
```
- 31 个带 override 意图：27 个能拿到路由 fields（7–10 个字段）→ 契约明确列字段 → 模型稳定丰富
- 4 个图片意图（image.ocr/table/explain/annotate）路由无 fields → 保持原行为（它们的 override 本身就完整）
- **不改**任何 prompt_override 文案、不改路由配置、不改用户数据
- 效果：所有文本类查询视角稳定输出丰富内容；图片类不变

## 验证标准
1. 31 个带 override 意图中 27 个的 prompt 字段范围行包含路由完整 fields
2. 4 个图片意图行为不变（无字段清单）
3. 同一 prompt 多次调用的丰富度波动减小（Mock 测试断言契约含字段清单）
4. 全量 pytest 不退化（基线 9 failed；注意外部配置漂移导致的 4 个 v22/v23 失败与本改动无关）
5. 冻结哈希门同步（prompts.py 改动后更新 FROZEN_HASHES 期望）
6. 未 commit/push/打包（除非用户另行要求）

## 边界
- 这是提示词**组装逻辑**改动，不动任何提示词文案、不动真实配置
- 不改追问（followup 是自由作答，本就丰富）
- 备份：改动前先备份 prompts.py + 测试
