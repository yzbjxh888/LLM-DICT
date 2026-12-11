"""三页常驻互不干扰：切到设置页再切回，结果页 DOM/滚动原样保留、不重载。

真 WebEngine（offscreen）。关键不变量：
- 每会话为 detect/result/settings 各留一个独立 view（首次切到时懒加载）。
- 三页共用一个 bridge；回切已加载页只切堆叠，不调 _load_async、不重置握手。
- 结果页追问/滚动状态回切后仍在（DOM 未被 reload 冲掉）。
"""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import json
import unittest
from unittest.mock import patch

from PySide6.QtCore import QEventLoop, QTimer
from PySide6.QtWidgets import QApplication

import clipllm02.studio.web.host as host
from clipllm02.studio.web.host import WebShell

_APP = QApplication.instance() or QApplication([])


def pump(ms=150):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


class TestThreePersistentViews(unittest.TestCase):
    def setUp(self):
        self.shell = WebShell()
        self.shell.resize(900, 700)
        self.shell.show()
        pump(250)

    def tearDown(self):
        self.shell.hide()
        pump()

    def test_each_page_gets_own_view(self):
        sess = self.shell.current_session
        # 初始只有 detect view
        self.assertIn("detect", sess.views)
        self.assertNotIn("result", sess.views)
        # 首次切到 result 才建 view
        self.shell.set_page("result")
        pump(200)
        self.assertIn("result", sess.views)
        rv = sess.views["result"]
        dv = sess.views["detect"]
        self.assertIsNot(rv, dv, "结果页必须独立 view，不与初判页共用")

    def test_shared_bridge_across_pages(self):
        self.shell.set_page("result")
        pump(120)
        self.shell.set_page("settings")
        pump(120)
        sess = self.shell.current_session
        # 三页注册同一 bridge：切来切去 bridge 身份不变
        self.assertIs(self.shell.bridge, sess.bridge)

    def test_switch_back_preserves_result_dom_no_reload(self):
        self.shell.set_page("result")
        pump(200)
        # 往结果页 DOM 写一个探针标记（模拟追问追加 / 用户滚动状态）
        self.shell.js("window.__probe='KEEPME';"
                      "document.body.dataset.probe='KEEPME';"
                      "window.scrollTo(0,137);")
        pump(80)
        before = self.shell.js("JSON.stringify({p:document.body.dataset.probe,"
                               "y:Math.round(window.scrollY)})")
        before = json.loads(before)
        self.assertEqual(before["p"], "KEEPME")
        # 切到设置页
        self.shell.set_page("settings")
        pump(200)
        self.assertEqual(self.shell.current_page, "settings")
        # 切回结果页：回切已加载页，不得重载
        with patch.object(host, "_load_async") as load:
            self.shell.set_page("result")
        self.assertEqual(load.call_count, 0, "回切已加载页不应重新加载")
        pump(120)
        after = self.shell.js("JSON.stringify({p:document.body.dataset.probe,"
                              "y:Math.round(window.scrollY)})")
        after = json.loads(after)
        self.assertEqual(after["p"], "KEEPME", "结果页 DOM 必须原样保留")
        self.assertEqual(after["y"], before["y"], "结果页滚动位置必须保留")

    def test_returning_does_not_rearm_handshake(self):
        self.shell.set_page("result")
        pump(200)
        self.assertTrue(self.shell.bridge.is_ready("result"))
        self.shell.set_page("settings")
        pump(150)
        self.shell.set_page("result")
        pump(80)
        self.assertTrue(self.shell.bridge.is_ready("result"),
                        "回切已加载页不得重置握手")

    def test_two_sessions_independent_pages(self):
        self.shell.set_page("result")
        pump(150)
        self.shell.js("document.body.dataset.owner='A';")
        sid_b = self.shell.new_session()
        pump(150)
        # 会话 B 从未加载 result
        self.assertNotIn("result", self.shell._sessions[sid_b].views)
        self.shell.switch_session(0)
        pump(80)
        self.assertEqual(self.shell.js("document.body.dataset.owner||''"), "A",
                         "切回旧会话，其结果页 DOM 保留")


if __name__ == "__main__":
    unittest.main()
