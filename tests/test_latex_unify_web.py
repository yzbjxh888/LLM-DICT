"""票 50：Web 结果页公式渲染统一（甲方案）。

两张真实截图暴露两条未接上的路径：
1. 文本查询「高斯积分公式」：标题字段被 KaTeX 渲染，但表格单元格里的裸 LaTeX
   （\\int、\\sqrt）不渲染——field_presenter._table 只 html.escape，漏了 wrap。
2. 图片识别「直接展示」：模型返回带 $$ 的 Latex Equation，但 route 是空壳
   （fields 空），render_fields 守卫直接 return ""，chain 回退冻结 json_render
   → LaTeX 被转 Unicode 近似（∫_(-∞)^(∞)）。

修复后：Web 结果页所有 JSON 都走 field_presenter；合法 dict 即使无描述符也
按值形状推断渲染（不回退冻结主干）；表格单元格也补定界符。桌面弹窗仍走
冻结 json_render，Unicode 近似保持原样（甲方案）。
"""
from __future__ import annotations

import json
import unittest

from clipllm02.studio.field_presenter import render_fields


class TestWebLatexUnify(unittest.TestCase):
    def test_table_cell_bare_latex_wrapped(self):
        """表格单元格里的裸公式必须补定界符，否则只有标题被渲染。"""
        data = {
            "table": [
                {"item": r"\int_{-\infty}^{\infty} e^{-x^2}\,dx", "value": r"\sqrt{\pi}"},
            ],
        }
        desc = [{"name": "table", "type": "list", "children": [
            {"name": "item", "type": "text"},
            {"name": "value", "type": "text"},
        ]}]
        frag = render_fields(data, desc, labels={})
        self.assertIn("<table", frag)
        # 单元格里出现 $ 定界符（KaTeX 才会渲染），不再裸奔
        self.assertIn("$", frag.split("<tbody>")[-1])

    def test_empty_descriptors_still_renders_dict(self):
        """合法 dict + 空描述符（图片识别空壳 route）不得回退 Unicode。"""
        raw = json.dumps({"Image Description": {
            "类型": "object",
            "Latex Equation": r"$$\int_{-\infty}^{\infty} e^{-x^2} \, dx = \sqrt{\pi}$$",
        }})
        frag = render_fields(json.loads(raw), [], labels={})
        self.assertTrue(frag, "空描述符的合法 dict 也应渲染，不返回空")
        self.assertIn("$$", frag)
        self.assertIn(r"\int", frag)

    def test_empty_descriptors_code_field_not_wrapped(self):
        """无描述符推断时，code 键名仍不补定界符。"""
        frag = render_fields({"code": r"\int_0^1 x^2 dx"}, [], labels={})
        self.assertNotIn("$", frag)
        self.assertIn(r"\int", frag)

    def test_empty_descriptors_plain_dict_no_regression(self):
        """无描述符的普通 dict 正常渲染为标题+层级，不落 Python 字面量。"""
        frag = render_fields({"Title": "你好", "Items": ["甲", "乙"]}, [], labels={})
        self.assertIn("你好", frag)
        self.assertIn("<ul>", frag)
        self.assertNotIn("{", frag)

    def test_non_dict_still_returns_empty(self):
        """非 dict 仍返回空，让调用方回退冻结主干（签名语义不变）。"""
        self.assertEqual(render_fields("只是一段文本", [{"name": "x"}], labels={}), "")
        self.assertEqual(render_fields(None, [{"name": "x"}], labels={}), "")


if __name__ == "__main__":
    unittest.main()
