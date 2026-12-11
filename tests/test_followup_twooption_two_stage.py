"""「识别后/查询后」下拉收敛为两项（直接呈现 / 指定模板）后的行为守卫。

规格（用户 2026-12-11 钉死）：
- 下拉只有两项：直接呈现（followup_route=""）、指定模板（具体模板 id）；
  "auto 自动判类" 已删除。
- 直接呈现：单次查询，直接返回结果，不组装。
- 指定模板：跳过第一段结果，把它当文本喂给目标模板做二次查询，页面显示
  第二次结果。此机制图片与文本查询方式都生效。
- image.ocr 出厂默认指定 LaTeX 公式模板，截图公式不再自动判类串项。
"""
import json
import os
import time
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts, True)
_APP = QApplication.instance() or QApplication([])

from clipllm02 import load_defaults  # noqa: E402
from clipllm02.desktop.gateway import GatewayResult  # noqa: E402
from clipllm02.studio.web.chain import WebChain  # noqa: E402
from clipllm02.studio.web.settings_controls import COMBO_OPTIONS  # noqa: E402

SECOND_JSON = json.dumps({"query_type": "latex", "title": "高斯积分",
                          "content": r"$\int e^{-x^2}dx=\sqrt{\pi}$"},
                         ensure_ascii=False)


class RecordingGateway:
    def __init__(self, replies):
        self.config = type("C", (), {"enabled": True})()
        self.replies = list(replies)
        self.calls = []

    def explain(self, prompt, content, **kwargs):
        self.calls.append({"prompt": prompt, "content": content, **kwargs})
        idx = min(len(self.calls) - 1, len(self.replies) - 1)
        return self.replies[idx]


def _pump(chain, timeout=3.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        QApplication.processEvents()
        if any(e.get("type") == "result" for e in chain.events):
            return True
        time.sleep(0.01)
    return False


def _with_followup(intent_id, followup):
    settings = load_defaults()
    for item in settings.data.get("intents", []):
        if isinstance(item, dict) and item.get("id") == intent_id:
            item["followup_route"] = followup
    return settings


class TestFollowupTwoOption(unittest.TestCase):
    def test_auto_removed_from_dropdown_and_factory(self):
        opts = COMBO_OPTIONS["intent_followup_combo"]
        data_values = [o.get("value") for o in opts if isinstance(o, dict)]
        self.assertNotIn("auto", data_values, opts)
        defaults = load_defaults().data
        ocr = next(i for i in defaults["intents"]
                   if isinstance(i, dict) and i.get("id") == "image.ocr")
        self.assertEqual(ocr["followup_route"], "LaTeX 公式")
        self.assertNotEqual(ocr["followup_route"], "auto")

    def test_text_followup_runs_two_calls_and_shows_second(self):
        """文本方式指定模板：第一段结果作文本二次查询，页面显示第二次结果。"""
        settings = _with_followup("zh.legacy", "LaTeX 公式")
        gw = RecordingGateway([
            GatewayResult(html="", ok=True, raw="高斯积分相关正文"),
            GatewayResult(html="", ok=True, raw=SECOND_JSON),
        ])
        chain = WebChain(settings=settings, gateway=gw)
        chain.feed_clipboard("高斯积分")
        chain.submit_intent("zh.legacy", content="高斯积分")
        self.assertTrue(_pump(chain), chain.events)
        self.assertEqual(len(gw.calls), 2, gw.calls)
        # 第一段是本方式查询；第二段 content 是第一段结果，且不带图。
        self.assertIn("高斯积分相关正文", gw.calls[1]["content"], gw.calls[1])
        self.assertIsNone(gw.calls[1].get("image"), gw.calls[1])
        # 页面铺的是第二次结果（按目标模板字段渲染）。
        results = [e for e in chain.events if e.get("type") == "result"]
        self.assertTrue(results)
        self.assertIn("高斯积分", json.dumps(results[-1], ensure_ascii=False))

    def test_text_direct_show_stays_single_call(self):
        """直接呈现（followup 空）：单次查询，不组装。"""
        settings = _with_followup("zh.legacy", "")
        gw = RecordingGateway([GatewayResult(html="", ok=True, raw="单段结果")])
        chain = WebChain(settings=settings, gateway=gw)
        chain.feed_clipboard("高斯积分")
        chain.submit_intent("zh.legacy", content="高斯积分")
        self.assertTrue(_pump(chain), chain.events)
        self.assertEqual(len(gw.calls), 1, gw.calls)

    def test_followup_event_marks_text_mode(self):
        settings = _with_followup("zh.legacy", "LaTeX 公式")
        gw = RecordingGateway([
            GatewayResult(html="", ok=True, raw="第一段"),
            GatewayResult(html="", ok=True, raw=SECOND_JSON),
        ])
        chain = WebChain(settings=settings, gateway=gw)
        chain.feed_clipboard("x")
        chain.submit_intent("zh.legacy", content="x")
        _pump(chain)
        stages = [e for e in chain.events if e.get("type") == "vision_two_stage"]
        self.assertTrue(stages)
        self.assertFalse(stages[-1].get("image_mode"), stages[-1])


if __name__ == "__main__":
    unittest.main()
