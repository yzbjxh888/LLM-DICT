"""票 44：从结果页返回初判必须重喂决策后的类别/选项/原文。

ESC 与 window_hidden 两条路径之前只做裸 set_page("detect")，加载的是静态
骨架（写死类别、空查询区、fed 未置），看起来像"回到起始页"。现在两条路径
都收敛到 chain._back_to_detect()，用 _last_detect_kwargs 重喂真实数据。
"""
from __future__ import annotations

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
from clipllm02.models import InputEnvelope, PolicyResult  # noqa: E402
from clipllm02.studio.app import StudioApp  # noqa: E402
from clipllm02.studio.web import resources_rc  # noqa: E402,F401
from clipllm02.studio.web.chain import WebChain  # noqa: E402
from clipllm02.suggest import build_menu, suggest  # noqa: E402

RAW = "功能"
SNAP = """(function(){
  var q = function(s){ return document.querySelector(s); };
  return JSON.stringify({
    fed: document.body.dataset.fed || '',
    cat: q('#category-current') ? q('#category-current').textContent.trim() : '(missing)',
    raw: q('#raw-text') ? q('#raw-text').textContent.trim() : '(missing)',
    recCount: q('#recommended') ? q('#recommended').children.length : -1
  });
})()"""


class _Gateway:
    enabled = True

    def explain(self, prompt, content, **kwargs):
        return GatewayResult(html="<p>答案</p>", ok=True,
                             raw='{"title":"功能","answer":"答案"}')


def _pump(chain, predicate, timeout=4.0) -> bool:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        _APP.processEvents()
        if predicate():
            return True
        time.sleep(0.01)
    return False


def _js(chain, expr):
    from PySide6.QtCore import QEventLoop, QTimer
    box = {}
    chain.shell.view.page().runJavaScript(expr, lambda v: box.setdefault("v", v))
    loop = QEventLoop()
    QTimer.singleShot(3000, loop.quit)
    loop.exec()
    return box.get("v")


class TestEscBackToDetect(unittest.TestCase):
    def _setup_result_page(self):
        chain = WebChain(settings=load_defaults(), gateway=_Gateway(), with_shell=True)
        sug = suggest(InputEnvelope.for_text(RAW), PolicyResult(level="ALLOW"),
                      chain.settings)
        menu = build_menu(sug, chain.settings, chain.prefs)
        chain.feed_clipboard(RAW, suggestion=sug, menu=menu)
        self.assertTrue(_pump(chain, lambda: chain.bridge.is_ready("detect")))
        chain.shell.set_page("result")
        chain.shell.feed({"page": "result", "fields_html": "<p>答案</p>",
                          "fields_kind": "text"})
        self.assertTrue(_pump(chain, lambda: chain.bridge.is_ready("result")))
        stub = SimpleNamespace(web_shell=chain.shell, web_chain=chain,
                               window=SimpleNamespace(_on_dismiss=lambda: None))
        return chain, stub

    def _assert_decision_detect(self, chain):
        self.assertTrue(_pump(chain, lambda: chain.bridge.is_ready("detect")))
        import json
        snap = json.loads(_js(chain, SNAP))
        self.assertEqual(snap["fed"], "1")
        self.assertEqual(snap["cat"], "中文词语")
        self.assertEqual(snap["raw"], RAW)
        self.assertGreater(snap["recCount"], 0)

    def test_esc_restores_decision_detect(self):
        chain, stub = self._setup_result_page()
        StudioApp._on_web_escape(stub)
        self._assert_decision_detect(chain)
        self.assertIn("back_to_detect", [e.get("type") for e in chain.events])

    def test_window_hidden_restores_decision_detect(self):
        chain, stub = self._setup_result_page()
        StudioApp._on_window_hidden(stub)
        self._assert_decision_detect(chain)
        self.assertIn("back_to_detect", [e.get("type") for e in chain.events])

    def test_button_back_restores_decision_detect(self):
        chain, _ = self._setup_result_page()
        chain._back_to_detect()
        self._assert_decision_detect(chain)


if __name__ == "__main__":
    unittest.main(verbosity=2)
