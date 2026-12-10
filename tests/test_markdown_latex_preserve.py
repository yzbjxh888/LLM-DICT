"""票 51（甲方案）：markdown 回退路径保留公式定界符，交给 KaTeX 真排版。

真实场景：文本查询高斯积分，模型返回 markdown（含 # 标题、**读法**、markdown
表格、裸 LaTeX \\int/\\sqrt 与 Unicode 混用）。chain 的回退分支此前直接调冻结
render_json_result，把公式转成 Unicode 近似、定界符消失，KaTeX 无从渲染。

修复：渲染前用占位符保护公式片段 → 冻结渲染器只做 markdown 结构渲染 → 渲染后
还原成 $...$/$$...$$。桌面弹窗仍走冻结主干原样，不受影响。
"""
from __future__ import annotations

import unittest

from clipllm02.studio.web.markdown_latex import render_markdown_preserving_latex


class TestMarkdownLatexPreserve(unittest.TestCase):
    def test_bare_latex_in_heading_kept_as_delimiters(self):
        md = r"# \int_0^1 x^2 dx = \frac{1}{3}"
        out = render_markdown_preserving_latex(md)
        self.assertIn("<h", out)                 # markdown 标题结构保留
        self.assertIn("$$", out)                  # 整段公式 → display 定界符
        self.assertIn(r"\int", out)               # 原始 LaTeX 保留
        self.assertNotIn("\u222b", out)           # 不能变成 Unicode ∫

    def test_reading_paragraph_bare_latex_inline(self):
        md = r"**读法**：这是著名的高斯积分 \sqrt{\pi}，断言等于根号π。"
        out = render_markdown_preserving_latex(md)
        self.assertIn("<b>", out)                 # **读法** 加粗保留
        self.assertIn("$", out)                   # 行内公式补了定界符
        self.assertIn(r"\sqrt", out)
        self.assertNotIn("\u221a", out)           # 不能变成 Unicode √ (U+221A)

    def test_markdown_table_structure_preserved(self):
        md = ("| 部分 | 说明 |\n|---|---|\n"
              r"| \int_{-\infty}^{\infty} | 积分限 |")
        out = render_markdown_preserving_latex(md)
        self.assertIn("<table", out)
        self.assertIn("<td ", out)                # td 带 style 属性
        self.assertIn("$", out)                   # 单元格里的公式也保留定界符
        self.assertNotIn("| $积分限", out, "公式不能吃掉表格分隔符")
        self.assertNotIn("\u222b", out)

    def test_existing_delimiters_not_double_wrapped(self):
        md = r"独立公式 $$\int_0^1 x\,dx=\frac12$$ 结束"
        out = render_markdown_preserving_latex(md)
        self.assertEqual(out.count("$$"), 2, "已有 $$ 不能被重复包裹")

    def test_plain_text_no_formula_unchanged(self):
        out = render_markdown_preserving_latex("只是一段普通中文，没有公式。")
        self.assertIn("普通中文", out)
        self.assertNotIn("$", out)


if __name__ == "__main__":
    unittest.main()
