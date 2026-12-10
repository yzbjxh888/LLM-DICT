"""图片请求必须把真实图片字节带进请求体，不能只发字面量「[图片]」。

回归：用户在图片初判页用自定义输入（general.freeform）或点图片意图时，
旧代码 chain._request 走 gw.explain(prompt, content) 没传 image，模型只收到
占位符，回答「未实际上传图片」。本文件锁住 image 确实随请求发出，且文本
事件会清掉残留图片，避免普通文本查询误带上一次截图。
"""
from __future__ import annotations

import json
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

_APP = QApplication.instance() or QApplication([])

from clipllm02.desktop.gateway import GatewayConfig, GatewayResult  # noqa: E402
from clipllm02.studio.web.chain import WebChain  # noqa: E402

PNG = (b"\x89PNG\r\n\x1a\n fake bytes", "image/png")
RAW = json.dumps({"title": "识别结果", "answer": "图中是一段文字",
                  "sections": []}, ensure_ascii=False)


def pump(ms=120):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


class FakeGateway:
    def __init__(self):
        self.config = GatewayConfig(api_url="http://fake", api_key="k", model="m")
        self.calls = []

    def explain(self, prompt, content, **kwargs):
        self.calls.append({"prompt": prompt, "content": content, "kwargs": kwargs})
        return GatewayResult(html="", ok=True, raw=RAW)


def _image_chain():
    chain = WebChain(gateway=FakeGateway())
    chain.set_chart_image(PNG)
    chain.feed_clipboard("[图片]", input_kind="image_screenshot")
    return chain


class TestImageReachesRequest(unittest.TestCase):
    def test_custom_input_sends_image(self):
        """图片页自定义输入：请求必须带图，不能只发 [图片] 占位符。"""
        chain = _image_chain()
        chain._on_custom("识别图中的文字")
        pump()
        self.assertEqual(len(chain.gateway.calls), 1)
        self.assertEqual(chain.gateway.calls[0]["kwargs"].get("image"), PNG)
        self.assertEqual(chain.gateway.calls[0]["content"], "[图片]")
        self.assertIn("识别图中的文字", chain.gateway.calls[0]["prompt"])

    def test_image_intent_sends_image(self):
        """图片意图（如 image.explain）同样要把图带进请求。"""
        chain = _image_chain()
        chain.submit_intent("image.explain", content="[图片]")
        pump()
        self.assertEqual(len(chain.gateway.calls), 1)
        self.assertEqual(chain.gateway.calls[0]["kwargs"].get("image"), PNG)

    def test_text_event_clears_stale_image(self):
        """随后复制文本 → 普通查询不得再带上一次截图。"""
        chain = _image_chain()
        chain.feed_clipboard("量子退相干", input_kind="text")
        self.assertIsNone(chain._chart_image)
        chain.submit_intent("zh.legacy", content="量子退相干")
        pump()
        self.assertEqual(len(chain.gateway.calls), 1)
        self.assertIsNone(chain.gateway.calls[0]["kwargs"].get("image"))

    def test_image_without_bytes_sends_no_image(self):
        """set_chart_image 收到空数据时回落为不带图，不抛异常。"""
        chain = WebChain(gateway=FakeGateway())
        chain.set_chart_image(None)
        chain.feed_clipboard("[图片]", input_kind="image_screenshot")
        chain._on_custom("识别图中文字")
        pump()
        self.assertEqual(len(chain.gateway.calls), 1)
        self.assertIsNone(chain.gateway.calls[0]["kwargs"].get("image"))


if __name__ == "__main__":
    unittest.main()
