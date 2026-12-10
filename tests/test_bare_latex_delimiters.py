"""票 49：Web 结果页裸 LaTeX 自动补定界符（A+C 综合）。

模型返回裸 LaTeX（无 $ 定界符）时，field_presenter 路径 A 原样 html.escape，
result.html 的 renderMath 只认 $...$，导致公式不渲染。本模块在文本值渲染出口
把含反斜杠命令的裸公式片段补上 $...$ / $$...$$，交给现成 KaTeX 渲染。

约束（与用户 2026-12-09 决策一致）：
- 反斜杠命令是公式判据；纯中文、价格 $5、纯数字都不动。
- code/html 字段、已有定界符不重复包。
- 桌面弹窗（冻结 json_render）不经过本模块，Unicode 近似保持原样。
"""
from __future__ import annotations

import unittest

from clipllm02.studio import bare_latex


class TestBareLatexDelimiters(unittest.TestCase):
    def test_inline_formula_in_chinese_sentence(self):
        text = "高斯积分公式是形如 \\int_a^b f(x) dx \\approx \\sum_{i=1}^n A_i f(x_i) 的方法"
        out = bare_latex.wrap_bare_latex(text)
        self.assertIn("$", out)
        # 公式片段被包进 $，中文留在定界符外
        self.assertIn("$", out)
        self.assertTrue(out.startswith("高斯积分公式是形如 $"))
        self.assertTrue(out.endswith("的方法"))

    def test_whole_segment_formula_becomes_display(self):
        text = "\\int_{-\\infty}^{\\infty}e^{-x^2}dx=\\sqrt{\\pi}"
        out = bare_latex.wrap_bare_latex(text)
        self.assertTrue(out.startswith("$$") and out.endswith("$$"), out)

    def test_already_delimited_untouched(self):
        text = "积分 $$\\int_0^1 x^2 dx$$ 等于 $1/3$"
        self.assertEqual(bare_latex.wrap_bare_latex(text), text)

    def test_price_not_touched(self):
        text = "价格 $5 与 $10 都已确认"
        self.assertEqual(bare_latex.wrap_bare_latex(text), text)

    def test_pure_chinese_not_touched(self):
        text = "这是一段没有任何公式的普通中文说明文字"
        self.assertEqual(bare_latex.wrap_bare_latex(text), text)

    def test_plain_english_not_touched(self):
        text = "Gaussian quadrature formula"
        self.assertEqual(bare_latex.wrap_bare_latex(text), text)

    def test_numeric_only_not_touched(self):
        text = "结果约为 3.14159"
        self.assertEqual(bare_latex.wrap_bare_latex(text), text)

    def test_multiple_formulas_in_one_sentence(self):
        text = "由 \\sqrt{\\pi} 可得 I=\\frac{1}{2}，再用 \\sum_{i=1}^n A_i 求权重"
        out = bare_latex.wrap_bare_latex(text)
        # 每段公式各自成对
        self.assertEqual(out.count("$"), 6, out)

    def test_field_presenter_text_value_wrapped(self):
        from clipllm02.studio.field_presenter import render_fields
        val = "定义为 \\int_a^b f(x) dx \\approx \\sum A_i"
        frag = render_fields({"definition": val},
                             [{"name": "definition", "type": "text"}], labels={})
        self.assertIn("$", frag)
        self.assertIn("\\int_a^b", frag)

    def test_code_field_not_wrapped(self):
        from clipllm02.studio.field_presenter import render_fields
        val = "\\int_0^1 x^2 dx"
        frag = render_fields({"statement": val},
                             [{"name": "statement", "type": "code"}], labels={})
        self.assertNotIn("$", frag)


    def test_exponent_formula_without_backslash(self):
        text = r"e^{-x^2}"
        out = bare_latex.wrap_bare_latex(text)
        self.assertEqual(out, "$$e^{-x^2}$$", out)

    def test_spacing_command_formula(self):
        text = r"\,dx"
        out = bare_latex.wrap_bare_latex(text)
        self.assertIn("$", out)
        self.assertIn("dx", out)

    def test_exponent_inline_in_chinese(self):
        text = "钟形曲线 e^{-x^2} 在无穷远处趋近于零"
        out = bare_latex.wrap_bare_latex(text)
        self.assertTrue(out.startswith("钟形曲线 $e^{-x^2}$"), out)

    def test_underscore_identifier_not_wrapped(self):
        text = "变量名 my_var 与文件名 data_set 都不渲染"
        self.assertEqual(bare_latex.wrap_bare_latex(text), text)

    def test_single_digit_exponent_wrapped(self):
        text = "方差记作 x^2 与 x_1"
        out = bare_latex.wrap_bare_latex(text)
        self.assertIn("$x^2$", out)
        self.assertIn("$x_1$", out)


    def test_existing_delim_does_not_block_later_bare_formula(self):
        # 一段里已有定界符公式 + 后面裸公式：后面的裸公式也必须补上
        text = r"$x \to 0$ 时，\frac{\sin x}{x} \to 1"
        out = bare_latex.wrap_bare_latex(text)
        self.assertIn(r"$\frac{\sin x}{x} \to 1$", out)
        self.assertTrue(out.startswith(r"$x \to 0$"), out)

    def test_price_does_not_block_later_bare_formula(self):
        text = r"价格 $5 与 \sqrt{\pi} 的计算"
        out = bare_latex.wrap_bare_latex(text)
        self.assertIn(r"$\sqrt{\pi}$", out)
        self.assertIn("$5", out)

    def test_display_delim_then_bare(self):
        text = r"$$\int_0^1 x^2 dx$$等于\frac{1}{3}"
        out = bare_latex.wrap_bare_latex(text)
        self.assertIn(r"$\frac{1}{3}$", out)

    # 票 54：图像识别结果的字段路径里，模型用 \(..\)/\[..\] TeX 定界符。
    # wrap_bare_latex 若不做归一化，裸命令扫描会把结尾 \) 吃进公式段，
    # 产生 $\rho...\right)$ 这种括号错配 → KaTeX 报错 → 红色源码。
    def test_paren_tex_delim_normalized_inline(self):
        text = r"方程左侧 \(\rho\left(\frac{\partial u}{\partial t}\right)\) 代表惯性项"
        out = bare_latex.wrap_bare_latex(text)
        self.assertNotIn(r"\(", out)
        self.assertNotIn(r"\)", out)
        self.assertIn(r"$\rho\left(\frac{\partial u}{\partial t}\right)$", out)
        self.assertTrue(out.startswith("方程左侧 $"), out)
        self.assertTrue(out.endswith("代表惯性项"), out)

    def test_paren_tex_delim_short_inline(self):
        text = r"密度\(\rho\)为常数"
        out = bare_latex.wrap_bare_latex(text)
        self.assertEqual(out, r"密度$\rho$为常数", out)

    def test_bracket_tex_delim_normalized_display(self):
        text = r"由 \[\int_0^1 x^2 dx=\frac13\] 得"
        out = bare_latex.wrap_bare_latex(text)
        self.assertNotIn(r"\[", out)
        self.assertNotIn(r"\]", out)
        self.assertTrue(out.startswith(r"由 $$"), out)
        self.assertIn(r"\int_0^1 x^2 dx=\frac13", out)

    def test_paren_tex_delim_already_has_dollar_untouched(self):
        text = r"积分 $\int_0^1 x^2 dx$ 等于 $1/3$"
        self.assertEqual(bare_latex.wrap_bare_latex(text), text)


class TestMarkdownLatexFallback(unittest.TestCase):
    """票 52：markdown 回退路径遇含 [...] 的正文不能崩、公式不能丢。"""

    def test_bracket_json_tail_does_not_crash(self):
        from clipllm02.studio.web.markdown_latex import render_markdown_preserving_latex
        html = render_markdown_preserving_latex(
            r"见 [0, 1] 区间，公式\int_0^1 x dx的值")
        self.assertIsInstance(html, str)
        self.assertIn("区间", html)

    def test_delim_and_bare_formula_coexist(self):
        from clipllm02.studio.web.markdown_latex import render_markdown_preserving_latex
        html = render_markdown_preserving_latex(
            r"$x\to0$时，\frac{\sin x}{x}\to1")
        self.assertIn("$", html)
        self.assertNotIn("AttributeError", html)


if __name__ == "__main__":
    unittest.main()
