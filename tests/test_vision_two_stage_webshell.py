"""WebShell 图片链路两步组装（方案二）：识别 → 按 followup 模板组装。

背景：WebShell 的 submit_intent 对图片 intent 只做一次带图请求，从不读
followup_route；用户在"识别后"下拉选的具体模板 / auto 全被忽略，截图
公式只返回识别结果、直接呈现。原生 app.py 的 _on_vision_done 有这两步，
WebShell 缺。

方案二：第一步识别也复用主模型多模态（gw.explain 带 image），不引入
独立的 recognize()/视觉模型；第二步把识别文字按 followup 目标模板组装。

RED first：当前代码一次请求、不读 followup_route，下面断言会失败。
全程假网关、0 网络、0 真图片内容。
"""
import os
import threading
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

# 第一步视觉识别返回的 LaTeX 文字
RECOGNIZED = r"$$\int_{-\infty}^{\infty} e^{-x^2}\,dx = \sqrt{\pi}$$"
# 第二步按模板返回的 JSON
FINAL_JSON = '{"title":"高斯积分","read_aloud":"根号派"}'


class RecordingGateway:
    """记录每次 explain 的 (prompt, content, kwargs)，按顺序返回预设结果。"""

    def __init__(self, replies):
        self.config = SimpleNamespace(enabled=True)
        self.replies = list(replies)
        self.calls = []

    def explain(self, prompt, content, **kwargs):
        self.calls.append({"prompt": prompt, "content": content, **kwargs})
        idx = min(len(self.calls) - 1, len(self.replies) - 1)
        reply = self.replies[idx]
        if isinstance(reply, Exception):
            raise reply
        return reply


def make_chain(replies, *, followup="LaTeX 公式"):
    settings = load_defaults()
    for item in settings.data.get("intents", []):
        if isinstance(item, dict) and item.get("id") == "image.ocr":
            item["followup_route"] = followup
    gw = RecordingGateway(replies)
    chain = WebChain(settings=settings, gateway=gw)
    chain.set_chart_image((b"fake-png-bytes", "image/png"))
    chain.feed_clipboard("[图片]", input_kind="image_screenshot")
    return chain, gw


def pump(chain, timeout=3.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        QApplication.processEvents()
        if any(e.get("type") == "result" for e in chain.events):
            return True
        time.sleep(0.01)
    return False


class TestVisionTwoStageWebShell(unittest.TestCase):
    def test_specific_template_runs_two_calls(self):
        """image.ocr 钉到 LaTeX 公式模板 → 识别一次 + 组装一次。"""
        chain, gw = make_chain([
            GatewayResult(html="", ok=True, raw=RECOGNIZED),
            GatewayResult(html="", ok=True, raw=FINAL_JSON),
        ])
        chain.submit_intent("image.ocr", content="提取图片中的公式")
        self.assertTrue(pump(chain), chain.events)
        self.assertEqual(len(gw.calls), 2, gw.calls)
        # 第一步：带图识别
        self.assertIsNotNone(gw.calls[0].get("image"), gw.calls[0])
        # 第二步：不带图，content 是识别出的 LaTeX 文字
        self.assertIsNone(gw.calls[1].get("image"), gw.calls[1])
        self.assertIn(RECOGNIZED, gw.calls[1]["content"], gw.calls[1])

    def test_first_stage_uses_vision_prompt(self):
        chain, gw = make_chain([
            GatewayResult(html="", ok=True, raw=RECOGNIZED),
            GatewayResult(html="", ok=True, raw=FINAL_JSON),
        ])
        chain.submit_intent("image.ocr", content="x")
        pump(chain)
        first_prompt = gw.calls[0]["prompt"]
        # 图片方式的 prompt_override 讲"识别图片中的文字和数学公式"
        self.assertIn("识别", first_prompt, first_prompt)

    def test_second_stage_pins_to_template_route(self):
        """第二步按 followup 目标模板（LaTeX 公式）组装，而非图片模板。"""
        chain, gw = make_chain([
            GatewayResult(html="", ok=True, raw=RECOGNIZED),
            GatewayResult(html="", ok=True, raw=FINAL_JSON),
        ])
        chain.submit_intent("image.ocr", content="x")
        pump(chain)
        # 第二步 system 应含目标模板的输出契约（公式字段），不再只是识别提示词
        second_prompt = gw.calls[1]["prompt"]
        self.assertNotIn("只返回识别结果", second_prompt, second_prompt)

    def test_empty_followup_stays_single_call(self):
        """followup 为空的方式（直接呈现）仍只发一次请求，不倒退成两步。"""
        chain, gw = make_chain([
            GatewayResult(html="", ok=True, raw=RECOGNIZED),
        ], followup="")
        chain.submit_intent("image.explain", content="理解这张图")
        pump(chain)
        self.assertEqual(len(gw.calls), 1, gw.calls)

    def test_auto_followup_runs_two_calls(self):
        """followup=auto 也走两步（第一步识别固定，第二步自动判类组装）。"""
        chain, gw = make_chain([
            GatewayResult(html="", ok=True, raw=RECOGNIZED),
            GatewayResult(html="", ok=True, raw=FINAL_JSON),
        ], followup="auto")
        chain.submit_intent("image.ocr", content="x")
        pump(chain)
        self.assertEqual(len(gw.calls), 2, gw.calls)


if __name__ == "__main__":
    unittest.main()
