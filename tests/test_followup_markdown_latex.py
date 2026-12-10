"""票 53（追问走 KaTeX）：追问 markdown 不再 <pre> RAW，定界符统一。

真实场景：追问模型返回 markdown，用 \\[ ... \\] / \\( ... \\) 定界符，
gateway.render_response 把整段包进 <pre>，result.html 的 renderMath 跳过 PRE
节点 → 全部不渲染，且 ###/** 字面显示，看着像 RAW 格式。

甲方案：
1. markdown_latex 把 \\[..\\]/\\(..\\) 归一化成 $$..$$/$..$（KaTeX 只认 $）。
2. chain 追问分支从 result.html（<pre>）改为 _render_response_html(result.raw)。
3. 砍掉 "raw 为空保留 gateway html" 分支——<pre> 残留进 Web 的唯一入口。

桌面 QTextBrowser 弹窗不经过本链路，保持 Unicode 近似不变。
"""
from __future__ import annotations

import html
import os
import time
import unittest
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts, True)
_APP = QApplication.instance() or QApplication([])

from clipllm02 import load_defaults  # noqa: E402
from clipllm02.desktop.gateway import GatewayResult  # noqa: E402
from clipllm02.studio.web.chain import WebChain  # noqa: E402
from clipllm02.studio.web.markdown_latex import render_markdown_preserving_latex  # noqa: E402

QUERY = "高斯积分公式"


class TestBracketDelimiters(unittest.TestCase):
    """定界符归一化：\\[..\\]/\\(..\\) → $$..$$/$..$。"""

    def test_display_bracket_normalized(self):
        md = r"详细推导：\[\int_0^1 x^2 dx=\frac13\]，完毕。"
        out = render_markdown_preserving_latex(md)
        self.assertIn("$$", out)                 # \[...\] → $$...$$
        self.assertNotIn(r"\[", out)             # 原定界符不再出现
        self.assertNotIn(r"\]", out)
        self.assertIn(r"\int", out)              # LaTeX 原文保留
        self.assertIn("详细推导", out)           # 正文保留

    def test_inline_paren_normalized(self):
        md = r"当 \(x\to0\) 时，\(\frac{\sin x}{x}\to1\) 成立。"
        out = render_markdown_preserving_latex(md)
        self.assertIn("$", out)
        self.assertNotIn(r"\(", out)
        self.assertNotIn(r"\)", out)
        self.assertIn("当", out)                 # 中文解释留在定界符外
        self.assertIn("成立", out)

    def test_no_bracket_no_change(self):
        md = r"独立公式 $$\int_0^1 x\,dx=\frac12$$ 结束"
        out = render_markdown_preserving_latex(md)
        self.assertEqual(out.count("$$"), 2, "已有 $$ 不被重复包裹")


class MarkdownFollowupGateway:
    """模拟真实网关：追问返回 markdown + \\[...\\]，html 是 <pre> 包装。"""

    def __init__(self):
        self.config = SimpleNamespace(enabled=True)
        self.n = 0

    def explain(self, prompt, content, **kwargs):
        self.n += 1
        if self.n == 1:
            raw = '{"title":"首答","answer":"A"}'
        else:
            raw = (r"**推导**：由 \[\int_0^1 x^2 dx=\frac13\] 得 "
                   r"\(x\to0\) 时成立。")
        # gateway.render_response 对 markdown 走 <pre> 包装（真实行为）
        return GatewayResult(
            html="<pre style='white-space:pre-wrap'>%s</pre>" % html.escape(raw),
            ok=True, raw=raw)


def _pump(chain, predicate, timeout=3.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        QApplication.processEvents()
        if predicate():
            return True
        time.sleep(0.01)
    return False


class TestFollowupRenderPath(unittest.TestCase):
    def setUp(self):
        self.gw = MarkdownFollowupGateway()
        self.chain = WebChain(settings=load_defaults(), gateway=self.gw)

    def _first_and_followup(self):
        self.chain.feed_clipboard(QUERY)
        self.chain.submit_intent("zh.legacy", content=QUERY)
        self.assertTrue(_pump(self.chain, lambda: any(
            e.get("type") == "result" for e in self.chain.events)))
        self.chain._on_followup("再问")
        self.assertTrue(_pump(self.chain, lambda: sum(
            e.get("type") == "result_followup"
            for e in self.chain.events) >= 1))
        return [e["payload"] for e in self.chain.events
                if e.get("type") == "result_followup"][-1]

    def test_followup_answer_not_pre_wrapped(self):
        payload = self._first_and_followup()
        answer = payload["turn"]["answer_html"]
        self.assertNotIn("<pre", answer, "追问回答不能是 <pre> RAW 块")
        self.assertNotIn("white-space:pre-wrap", answer)

    def test_followup_brackets_become_katex_delimiters(self):
        payload = self._first_and_followup()
        answer = payload["turn"]["answer_html"]
        self.assertIn("$$", answer, "\\[...\\] 应变成 $$...$$")
        self.assertIn(r"\int", answer)
        self.assertNotIn(r"\[", answer)

    def test_followup_markdown_structure_rendered(self):
        payload = self._first_and_followup()
        answer = payload["turn"]["answer_html"]
        self.assertIn("<b>", answer, "**推导** 应渲染成加粗，不是字面")

    def test_first_result_kept_on_followup(self):
        payload = self._first_and_followup()
        self.assertIn("首答", payload["fields_html"])
        self.assertFalse(payload["reset_thread"])


if __name__ == "__main__":
    unittest.main()
