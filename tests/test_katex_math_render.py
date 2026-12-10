"""Web 结果页 KaTeX 真排版回归（甲方案 2026-12-09）。

Web 结果页用项目自带 KaTeX 0.17.0 把字段值里的 $...$ / $$...$$ 渲染成真数学
排版；桌面 QTextBrowser 保持 unicode 近似不变。

公式模板返回 dict，Web 主路径走 field_presenter.render_fields——它用
html.escape 原样保留 $...$ 定界符，result.html 的 renderMath 据此渲染。
本文件锁定渲染能成立的两个前提：
1. KaTeX CSS 注入 qrc:/pages/result.html 时，相对字体路径必须改写成绝对
   qrc 路径，否则字体加载失败、公式显示成空白/方块（看着像"没渲染"）。
2. qrc 资源（JS/CSS/20 字体）齐全，版本一致。
"""
from __future__ import annotations

import re
import unittest
from pathlib import Path

from clipllm02.studio.web.host import rewrite_katex_font_urls

WEB_DIR = Path(__file__).resolve().parents[1] / "src/clipllm02/studio/web"
VENDOR = WEB_DIR / "vendor"


class TestKatexFontUrls(unittest.TestCase):
    def test_relative_font_paths_rewritten(self):
        css = '@font-face{src:url(fonts/KaTeX_Main-Regular.woff2)}url(fonts/KaTeX_AMS.woff2)'
        out = rewrite_katex_font_urls(css)
        self.assertIn("url(qrc:/vendor/fonts/KaTeX_Main-Regular.woff2)", out)
        self.assertIn("url(qrc:/vendor/fonts/KaTeX_AMS.woff2)", out)
        self.assertNotIn("url(fonts/", out, "不能留下相对路径，否则字体加载失败")

    def test_real_css_all_fonts_rewritten(self):
        css = (VENDOR / "katex.min.css").read_text(encoding="utf-8")
        out = rewrite_katex_font_urls(css)
        self.assertNotIn("url(fonts/", out, "真实 CSS 里所有相对字体路径都要改写")
        self.assertIn("url(qrc:/vendor/fonts/", out)

    def test_every_css_font_exists_in_vendor(self):
        css = (VENDOR / "katex.min.css").read_text(encoding="utf-8")
        names = set(re.findall(r"url\(fonts/([^)]+)\)", css))
        self.assertTrue(names, "CSS 应引用字体")
        missing = [n for n in names if not (VENDOR / "fonts" / n).exists()]
        self.assertEqual(missing, [], f"CSS 引用但 vendor 缺失的字体: {missing}")


class TestKatexResources(unittest.TestCase):
    def test_js_and_css_version_consistent(self):
        """JS 必须能渲染标准公式（版本与 CSS/字体匹配的实证）。"""
        import subprocess
        import shutil
        node = shutil.which("node")
        if not node:
            self.skipTest("node 不可用，跳过 KaTeX 渲染实证")
        tex = r"\int_{-\infty}^{\infty} e^{-x^2}dx=\sqrt{\pi}"
        script = (
            'const k=require(%r);'
            'const o=k.renderToString(%r,{displayMode:true,throwOnError:false});'
            'process.stdout.write(/class="katex"/.test(o)?"OK":"FAIL");'
        ) % (str(VENDOR / "katex.min.js"), tex)
        r = subprocess.run([node, "-e", script], capture_output=True, text=True)
        self.assertEqual(r.stdout.strip(), "OK", f"KaTeX 渲染公式失败: {r.stderr[:200]}")


if __name__ == "__main__":
    unittest.main()
