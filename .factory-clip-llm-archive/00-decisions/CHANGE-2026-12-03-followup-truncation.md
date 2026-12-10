# CHANGE：修复追问自由文本被截成半句（2026-12-03）

## 用户现象
追问回答在界面上断在半句（如「以最简单的 `fn(x: i32)」），往下滚到底也只有半截。用户明确说"内容真的少"。

## 根因（实测铁证，非猜测）
我连续推翻了 4 个错误假设（max_tokens、滚动、JSON 渲染、clean_output）——它们都完整。最终用真实存盘数据复现：

- 存盘 `~/.local/share/clip-llm02/library/通用/2026-12-03_函数体_fa4f6b51.md` 的追问原文 **570 字、完整**（含结尾"随时告诉我"）
- 用 offscreen Qt 跑真实 `QueryTab.show_result()` → 界面显示 **95 字、断在 `fn(x: i32)`**——与用户现象一字不差
- `_extract_json` 把自由文本里的 `fn(x: i32) {}` 的 `{}` 误判成 JSON → `json.loads("{}")` 成功 → 返回**空 dict（非 None）**
- `render_json_result` 走 `data is not None` 分支（JSON 渲染），真正的回答全进 `fringes`，末尾 `note[:300]` 再经各种过滤只剩 95 字

## 修复
`src/clipllm02/studio/json_render.py` `render_json_result()`：
```python
data, fringes = _extract_json(cleaned)
if isinstance(data, (dict, list)) and not data and fringes:
    data = None
    fringes = None   # 正文已由 _render_markdown(cleaned) 全文渲染
```
空容器 + 有 fringes → 按自由文本 markdown 渲染，且不再重复贴 fringes。

## 验证
- 新增 `tests/test_followup_freeform_truncation.py`（3 门：开头/中段/结尾都在、长度>75%、真实存盘完整）；RED 2 failed → GREEN 3 passed
- 反证：恢复旧代码 → 2 failed；还原修复 → 3 passed；sha 一致
- 端到端（真实存盘 + QueryTab）：显示 95 字 → **518 字、含结尾、无重复**
- 全量两段（修复后）：part1 8 failed/427 passed/130 subtests + part2 5 failed/720 passed/53 subtests
  - 冻结哈希门更新 pyproject/init/json_render 三个期望值（版本 bump 与本次修复的必然），断言逻辑未动
  - part2 多出的 4 failed 是**外部会话改了真实配置**（意图 41→42、label 无 LaTeX、sha 679d178d…），与本次改动无关；我未碰配置

## 边界
- 只改 3 个文件：`json_render.py`、`test_json_boxes_collapse.py`（冻结哈希）、新测试
- 未 commit、未 push、未打包；HEAD f71172d（0.2.57）
- 备份：`~/.hermes/skills/.curator_backups/clip-followup-trunc-20261203-112723/`
