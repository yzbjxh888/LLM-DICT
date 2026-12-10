"""正文里夹的 markdown 围栏应在 clean_output 阶段剥掉，避免结果页显示成 RAW。

用户 2026-12-09 实测：追问回答先在正文写一句"不太理解。"，再把后续内容
包进 ```markdown ...```。clean_output 原来的围栏正则只认"整段从 ``` 开头"，
这类"正文+围栏"漏网；结果页 _render_markdown 遇到围栏走 <pre>，`**`、`
*` 全部字面显示，看着像"没渲染的 RAW"。

在源头 clean_output 剥掉 markdown/无标注围栏标记（保留内容、按正文渲染），
真正代码围栏（python/def/import…）保留。Pure, no Qt / network.
"""
import unittest

from clipllm02.desktop.gateway import clean_output
from clipllm02.studio.json_render import render_json_result


class TestFollowupFenceClean(unittest.TestCase):
    def test_inline_markdown_fence_stripped_to_body(self):
        """正文后跟 markdown 围栏：围栏标记剥掉，内容按正文渲染。"""
        raw = (
            "不太理解。\n\n"
            "```markdown\n"
            "没问题的，用生活化的方式理解工具。\n\n"
            "你可以把它想成**外挂**或**替身**。\n\n"
            "*   用撬棍举石头\n"
            "*   用手机记号码\n"
            "```"
        )
        cleaned = clean_output(raw)
        self.assertNotIn("```", cleaned, "markdown 围栏标记应被剥掉")
        self.assertIn("**外挂**", cleaned, "围栏内的正文内容应保留")
        html = render_json_result(cleaned)
        self.assertIn("<b>", html, "**加粗** 应渲染成 <b>")
        self.assertIn("<li>", html, "* 列表应渲染成 <li>")
        self.assertNotIn("<pre>", html, "不该变成 RAW 代码块")
        self.assertNotIn("**", html, "字面 ** 不该残留")

    def test_real_code_fence_kept(self):
        """真正的代码围栏不能被剥，仍要走 <pre>。"""
        raw = "看代码。\n\n```python\ndef quick_sort(nums):\n    return sorted(nums)\n```"
        cleaned = clean_output(raw)
        self.assertIn("```python", cleaned, "真代码围栏必须保留")
        html = render_json_result(cleaned)
        self.assertIn("<pre>", html, "真代码必须渲染成 <pre>")

    def test_whole_string_markdown_fence_still_stripped(self):
        """整段从围栏开头（原有行为）不能被回归破坏。"""
        raw = "```markdown\n**加粗** 和列表\n*   一条\n```"
        cleaned = clean_output(raw)
        self.assertNotIn("```", cleaned)
        self.assertIn("**加粗**", cleaned)

    def test_json_fence_untouched(self):
        """JSON 围栏的剥离行为（原有）不能被破坏。"""
        raw = '```json\n{"title":"测试","answer":"ok"}\n```'
        cleaned = clean_output(raw)
        parsed = __import__("json").loads(cleaned)
        self.assertEqual(parsed["title"], "测试")


if __name__ == "__main__":
    unittest.main()
