# 可行性评估：模型返回图片 URL，结果页显示图片

日期：2026-12-02
用户诉求（原文）：「向大模型请求时可以要求图片内容，大模型返回的内容可以显示出图片」
clarify 确认：**模型在回答里返回图片链接（如 https://... 的图），结果页能显示出这张图**（B1，非 AI 生图、非多模态输入分析）。

## 一、现状证据（file + line）

### 已实现的部分（不用做）
- `gateway.py:202-211`：追问带原图时，图片 base64 塞进 `image_url` 发给模型（多模态输入已支持）。**但这跟本需求无关**——本需求是模型"返回"图片。

### 缺口 1：返回体丢弃图片
- `gateway.py:231-244`：只取 `message.content` 里的 text；`if isinstance(text, list): text = "".join(part.get("text", ...) ...)`——**图片 part 被静默丢弃**，只剩文字。

### 缺口 2：渲染器把图片语法转义成文字
- `json_render.py:402+ _render_markdown`：轻量 Markdown → Qt Rich Text；没有 `![](url)` / `<img>` 处理。
- `json_render.py:50/59/391` 等：`html.escape()` 全程转义——模型返回 `![](https://...)` 会变成字面文字。
- `query_tab.py:765`：`self.view.setHtml("".join(parts))`——用 QTextBrowser.setHtml 渲染。Qt Rich Text 支持 `<img src="url">`，但网络图片需要 Qt 能加载（QTextBrowser 默认不自动加载远程图片，或需要 image cache 配置）。

### 关键约束：模型是否真返回图片 URL？
- 当前真实配置主接口 `generativelanguage.googleapis.com`（Google Gemini OpenAI 兼容端点），主模型名配置里是 None（可能走环境变量/其它键）。
- **第一道门**：必须先确认这个模型在回答里会不会返回图片 URL。如果模型本身只输出文字，这个功能做了也没东西显示。Gemini 的文本模型通常不主动返回图片链接，除非提示词明确要求且模型支持（如某些搜索增强模型返回 `![](url)`）。

## 二、难度分解

| 步骤 | 难度 | 说明 |
|---|---|---|
| ① 确认模型会返回图片 URL | 前提 | 不知道就别做；需实测：用现有接口发一条"给我一张 X 的图片链接"的提示看返回 |
| ② gateway 解析：从返回体提取图片 URL 并保留 | 低-中 | 改 `gateway.py:231-244`，把非 text 的 part（image_url）单独收集，随 GatewayResult 传下去；要保住"返回空内容"的兜底逻辑 |
| ③ 渲染器支持 `![](url)` → QTextBrowser 图片 | 中 | 在 `_inline`/`_render_markdown` 加严格白名单解析：只认 http(s) 和 data:image；生成 `<img src="..." style="max-width:...">`；其余保持转义。**必须防 XSS/路径注入**（模型返回的内容不可信） |
| ④ QTextBrowser 实际加载远程图片 | 中-高 | Qt Rich Text 对远程 `<img>` 支持不稳——QTextBrowser 默认不发网络请求加载图片。可能需要：下载图片到本地缓存 → 转 data:image → 塞进 HTML；或用 QTextDocument 的 image collection。这是最容易踩坑的一环 |
| ⑤ 测试 + 保护现有渲染 | 中 | 结果页渲染器极脆弱（票 10–23 多次踩坑：顺序/标题/代码块/高亮）。加新逻辑必须：新测试先 RED 后 GREEN、冻结哈希门更新、全量不退化 |

**总体：中等偏上**。②容易；③可控；**④是真正难点**——Qt 的富文本远程图片加载在 PySide6 里不是开箱即用的，很可能要写"下载→缓存→内嵌"的管线。

## 三、必须先做的实测（决定做不做）

用当前配置发一条真实请求，提示词要求模型返回图片 Markdown，看它到底返回什么：
- 如果返回 `![](https://...)` → 可行，走②;
- 如果返回纯文字描述/拒绝 → **模型不支持或没被提示对**，需要换模型或换思路（如用图片搜索 API），那就不只是"加个显示功能"了。

## 四、结论（待实测后定）

- 技术上可行，但"难度"取决于模型是否配合 + Qt 远程图片加载这两个未知数。
- 建议：先做 §三 的实测（不动代码，一条请求），拿到真实返回再决定要不要立票。
- 若立票，按你流程：场景访谈已做 → 出 ADR-ready → 拆票 → superpowers TDD。
- 风险提示：这是结果页渲染器的结构改动，票 10–23 在这里踩过多次坑，必须严格 TDD + 全量守护。
