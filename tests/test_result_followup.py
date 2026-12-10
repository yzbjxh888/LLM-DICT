"""结果页常驻输入框 + 连续追问的回归门。

第一次请求沿用 JSON 字段输出契约；追问沿用原生 app.on_followup 的语义：
system 去掉输出契约换成自由作答规则，历史通过 gateway.history 传递，
结果页只追加轮次、不清掉第一次结果，输入框始终可见。
"""
from __future__ import annotations

import html
import json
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
from clipllm02.studio.web import resources_rc  # noqa: F401,E402
from clipllm02.studio.web.chain import WebChain  # noqa: E402
from clipllm02.studio.web.host import PAGE_URLS  # noqa: E402

RAW = "氯化钠为什么能融雪"


class RecordingGateway:
    def __init__(self):
        self.config = SimpleNamespace(enabled=True)
        self.calls: list[dict] = []

    def explain(self, prompt, content, **kwargs):
        self.calls.append({
            "prompt": prompt,
            "content": content,
            "history": [dict(h) for h in (kwargs.get("history") or ())],
            "image": kwargs.get("image"),
            "thread": threading.get_ident(),
        })
        n = len(self.calls)
        raw = ('{"title":"首答","answer":"A"}' if n == 1
               else "自由作答 %d" % n)
        return GatewayResult(html="<p>%s</p>" % html.escape(raw),
                             ok=True, raw=raw)


def _pump(chain, predicate, timeout=3.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        QApplication.processEvents()
        if predicate():
            return True
        time.sleep(0.01)
    return False


class TestResultFollowup(unittest.TestCase):
    def setUp(self):
        self.gw = RecordingGateway()
        self.chain = WebChain(settings=load_defaults(), gateway=self.gw)

    def _first(self):
        self.chain.feed_clipboard(RAW)
        self.chain.submit_intent("zh.legacy", content=RAW)
        self.assertTrue(_pump(self.chain, lambda: any(
            e.get("type") == "result" for e in self.chain.events)))
        return self.chain.events[-1]["payload"]

    def _followup(self, question, expected_turns=1):
        self.chain._on_followup(question)
        self.assertTrue(_pump(self.chain, lambda: sum(
            e.get("type") == "result_followup"
            for e in self.chain.events) >= expected_turns))
        return [e["payload"] for e in self.chain.events
                if e.get("type") == "result_followup"][-1]

    def test_first_request_uses_json_contract_and_starts_history(self):
        payload = self._first()
        self.assertIn("【输出契约", self.gw.calls[0]["prompt"])
        self.assertEqual(payload["result_kind"], "first")
        self.assertTrue(payload["reset_thread"])
        self.assertEqual(self.chain._chat_history[0]["role"], "user")
        self.assertEqual(self.chain._chat_history[0]["content"], RAW)
        self.assertIn("首答", self.chain._chat_history[1]["content"])

    def test_followup_is_freeform_with_history_and_keeps_first_result(self):
        self._first()
        first_html = [e["payload"]["fields_html"] for e in self.chain.events
                      if e.get("type") == "result"][-1]
        payload = self._followup("再问一句")
        call = self.gw.calls[1]
        self.assertNotIn("【输出契约", call["prompt"])
        self.assertIn("不要输出 JSON", call["prompt"])
        self.assertEqual(call["content"], "再问一句")
        self.assertEqual([h["content"] for h in call["history"]],
                         [RAW, '{"title":"首答","answer":"A"}'])
        self.assertEqual(payload["append_turn"], True)
        self.assertEqual(payload["turn"]["question"], "再问一句")
        self.assertIn("自由作答 2", payload["turn"]["answer_html"])
        self.assertEqual(payload["fields_html"], first_html)
        self.assertEqual(payload["reset_thread"], False)

    def test_consecutive_followups_grow_history_and_turns(self):
        self._first()
        self._followup("第一问")
        self._followup("第二问", expected_turns=2)
        self.assertEqual(len(self.gw.calls), 3)
        self.assertEqual([h["content"] for h in self.gw.calls[2]["history"]],
                         [RAW, '{"title":"首答","answer":"A"}',
                          "第一问", "自由作答 2"])
        self.assertEqual(len([e for e in self.chain.events
                              if e.get("type") == "result_followup"]), 2)

    def test_detect_custom_first_request_uses_json_contract(self):
        self.chain.feed_clipboard(RAW)
        self.chain._on_custom("用比喻解释")
        self.assertIn("【输出契约", self.gw.calls[0]["prompt"])
        self.assertTrue(_pump(self.chain, lambda: any(
            e.get("type") == "result" for e in self.chain.events)))
        self.assertIn("用户要求：用比喻解释",
                      self.chain._chat_history[0]["content"])

    def test_result_page_send_button_reaches_chain(self):
        chain = WebChain(settings=load_defaults(), gateway=self.gw,
                         with_shell=True)
        try:
            chain.feed_clipboard(RAW)
            chain.submit_intent("zh.legacy", content=RAW)
            self.assertTrue(_pump(chain, lambda: chain.bridge.is_ready("result")))
            chain.shell.js(
                "var i=document.getElementById('followup-input');"
                "i.value='从页面追问';"
                "document.getElementById('followup-send').click()")
            self.assertTrue(_pump(chain, lambda: any(
                e.get("type") == "followup" for e in chain.events)))
            self.assertEqual([e for e in chain.events
                              if e.get("type") == "followup"][-1]["question"],
                             "从页面追问")
            self.assertIsNotNone(chain.shell.js(
                "document.getElementById('followup-input')"))
        finally:
            if chain.shell is not None:
                chain.shell.close()

    def test_bridge_followup_signal_is_wired(self):
        chain = WebChain(settings=load_defaults(), gateway=self.gw,
                         with_shell=True)
        try:
            chain.bridge.submitFollowup("桥接追问")
            self.assertEqual(chain.events[-1]["type"], "followup")
            self.assertEqual(chain.events[-1]["question"], "桥接追问")
        finally:
            if chain.shell is not None:
                chain.shell.close()

    def test_new_clip_resets_followup_session(self):
        self._first()
        self._followup("旧会话追问")
        self.chain.feed_clipboard("新复制的内容")
        self.assertEqual(self.chain._chat_history, [])
        self.assertEqual(self.chain._last_fields_html, "")

    def test_followup_attaches_image_when_enabled(self):
        self.chain.feed_clipboard("[图片]", input_kind="image_screenshot")
        self.chain.set_chart_image((b"fake-png", "image/png"))
        self.chain.submit_intent("image.explain", content="[图片]")
        self.assertTrue(_pump(self.chain, lambda: any(
            e.get("type") == "result" for e in self.chain.events)))
        self._followup("图里还有什么")
        self.assertIsNotNone(self.gw.calls[1]["image"])


class TestResultPageDom(unittest.TestCase):
    def _js(self, view, expr):
        from PySide6.QtCore import QEventLoop, QTimer
        box: dict = {}
        loop = QEventLoop()

        def done(value):
            box["value"] = value
            loop.quit()

        view.page().runJavaScript(expr, done)
        QTimer.singleShot(10000, loop.quit)
        loop.exec()
        return box.get("value")

    def test_qrc_result_page_composer_persists_and_appends_turns(self):
        from PySide6.QtCore import QEventLoop, QTimer, QUrl
        from PySide6.QtWebEngineWidgets import QWebEngineView

        view = QWebEngineView()
        loop = QEventLoop()
        view.loadFinished.connect(lambda _ok: loop.quit())
        view.load(QUrl(PAGE_URLS["result"]))
        QTimer.singleShot(20000, loop.quit)
        loop.exec()

        self.assertIsNotNone(self._js(view,
            "document.getElementById('followup-input')"))
        self.assertIsNotNone(self._js(view,
            "document.getElementById('followup-send')"))
        first = {"reset_thread": True,
                 "fields_html": "<p id='first-answer'>首答</p>",
                 "fields_kind": "structured"}
        self._js(view, "window.qtFeed(%s)" % json.dumps(
            first, ensure_ascii=False))
        self._js(view, "document.getElementById('followup-input').value='第二问';"
                       "window.sendFollowup()")
        self.assertEqual(self._js(view,
            "document.getElementById('followup-input').value"), "")

        turn = {"append_turn": True, "reset_thread": False,
                "fields_html": first["fields_html"],
                "fields_kind": "structured",
                "turn": {"question": "第二问",
                         "answer_html": "<p>自由作答</p>",
                         "error": False}}
        self._js(view, "window.qtFeed(%s)" % json.dumps(
            turn, ensure_ascii=False))
        self.assertEqual(self._js(view,
            "document.getElementById('followup-thread').dataset.turns"), "1")
        self.assertIn("首答", self._js(view,
            "document.getElementById('result-fields').innerHTML"))
        self.assertIn("第二问", self._js(view,
            "document.getElementById('followup-thread').textContent"))
        self.assertIsNotNone(self._js(view,
            "document.getElementById('followup-input')"))
        view.close()


if __name__ == "__main__":
    unittest.main()
