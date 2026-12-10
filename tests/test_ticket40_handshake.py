"""票 40 闸门 A：桥接握手（RustGIS 中文规则）——页面报到前不喂、报到后一次性 flush。

证据路径：PageBridge.pageReady / hostReady，WebShell._waiting 队列，四页 DOM
data-handshake='host-ready' 与 data-fed 的时序，以及 window.callHost 门面。
"""
import json
import os
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

_APP = QApplication.instance() or QApplication([])

from clipllm02.studio.web.bridge import PageBridge  # noqa: E402
from clipllm02.studio.web.host import CONTAINER_URL, WebShell, _load  # noqa: E402


def pump(ms=120):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def dom(shell, expr):
    raw = shell.js("JSON.stringify((function(){%s})())" % expr)
    return json.loads(raw)


class TestPageBridgeHandshake(unittest.TestCase):
    def test_host_ready_emits_page_ready(self):
        bridge = PageBridge()
        seen = []
        bridge.pageReady.connect(seen.append)
        bridge.hostReady("detect")
        self.assertEqual(seen, ["detect"], "hostReady 必须发 pageReady(page)")
        self.assertTrue(bridge.is_ready("detect"))

    def test_reload_requires_new_handshake(self):
        bridge = PageBridge()
        bridge.hostReady("detect")
        bridge.reset_page("detect")
        self.assertFalse(bridge.is_ready("detect"), "重载后必须重新握手")


class TestHostFeedWaitsForHandshake(unittest.TestCase):
    def setUp(self):
        self.shell = WebShell()
        self.shell.resize(900, 700)
        self.shell.show()
        pump()

    def tearDown(self):
        self.shell.hide()
        pump()

    def test_same_page_set_page_keeps_handshake(self):
        """同页 set_page 是增量喂数据的入口：不重载、不重置握手。"""
        self.shell.bridge.hostReady("detect")
        self.assertTrue(self.shell.bridge.is_ready("detect"))
        self.shell.set_page("detect")
        self.assertTrue(self.shell.bridge.is_ready("detect"),
                        "同页复制只增量喂数据，不能重置握手")

    def test_page_change_rearms_handshake(self):
        bridge = PageBridge()
        bridge.hostReady("detect")
        bridge.reset_page("result")
        self.assertFalse(bridge.is_ready("result"), "换页后必须重新报到")

    def test_fed_is_zero_before_host_ready(self):
        self.shell.set_page("detect")
        state = dom(self.shell, "return {fed:document.body.dataset.fed||'0',"
                                "hs:document.body.dataset.handshake||''};")
        self.assertEqual(state["fed"], "0", "握手前 data-fed 必须为 0")
        self.assertEqual(state["hs"], "host-ready")

    def test_feed_queues_until_page_reports_ready(self):
        self.shell.set_page("detect")
        pump(200)  # 先让页面自己报到完，再手动模拟"重载后尚未报到"
        self.shell.bridge.reset_page("detect")
        self.shell.feed({"page": "detect", "raw_text": "T40待喂原文",
                         "menu": {"recommended": [], "others": []},
                         "categories": [], "angle_cards": [], "zones": []})
        pump()
        state = dom(self.shell, "return {fed:document.body.dataset.fed||'0',"
                                "raw:document.getElementById('raw-text').textContent};")
        self.assertEqual(state["fed"], "0", "页面没报到时数据不能落地")
        self.assertEqual(state["raw"], "", "吞数据前的原文必须为空")
        self.assertGreater(len(self.shell._waiting.get("detect") or []), 0,
                           "未报到时 payload 必须进 _waiting 队列")

    def test_flush_after_host_ready_feeds_payload(self):
        self.shell.set_page("detect")
        pump(200)  # 页面已报到；重置以模拟重载后尚未报到的窗口
        self.shell.bridge.reset_page("detect")
        self.shell.feed({"page": "detect", "raw_text": "T40握手后原文",
                         "menu": {"recommended": [], "others": []},
                         "categories": [], "angle_cards": [], "zones": []})
        self.shell.bridge.hostReady("detect")
        pump()
        state = dom(self.shell, "return {fed:document.body.dataset.fed||'0',"
                                "raw:document.getElementById('raw-text').textContent};")
        self.assertEqual(state["fed"], "1", "flush 后 data-fed 必须为 1")
        self.assertEqual(state["raw"], "T40握手后原文")
        self.assertEqual(len(self.shell._waiting.get("detect") or []), 0,
                         "flush 后队列必须清空")


class TestFourPagesReportHandshake(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.shell = WebShell()
        cls.shell.show()
        pump()

    @classmethod
    def tearDownClass(cls):
        cls.shell.hide()
        pump()

    def test_each_page_reports_host_ready_and_starts_unfed(self):
        for name in ("detect", "result", "settings", "container"):
            with self.subTest(page=name):
                if name == "container":
                    _load(self.shell.view, CONTAINER_URL)
                else:
                    self.shell.set_page(name)
                pump(200)
                state = dom(self.shell, "return {hs:document.body.dataset.handshake||'',"
                                        "fed:document.body.dataset.fed||'0',"
                                        "marker:!!document.querySelector('[data-marker]')};")
                self.assertEqual(state["hs"], "host-ready",
                                 f"{name} 页必须在 QWebChannel 回调后主动报到")
                self.assertEqual(state["fed"], "0",
                                 f"{name} 页未喂数据前 data-fed 必须为 0")
                self.assertTrue(state["marker"])


class TestHostSourceHasNoSwallow(unittest.TestCase):
    def test_direct_js_call_does_not_use_and_and_swallow(self):
        import clipllm02.studio.web.host as hostmod
        src = Path(hostmod.__file__).read_text(encoding="utf-8")
        self.assertNotIn("window.qtFeed && window.qtFeed", src)


class TestStartupFeedsDetectWithoutManualInput(unittest.TestCase):
    def test_startup_shows_both_zones_with_no_clipboard_event(self):
        from clipllm02 import load_defaults
        from clipllm02.studio.app import StudioApp
        app = StudioApp(load_defaults())
        try:
            app.start()
            pump(300)
            state = dom(app.web_shell, """
              return {fed:document.body.dataset.fed||'0',
                      hs:document.body.dataset.handshake||'',
                      recommended:document.querySelectorAll('#recommended .tile').length,
                      others:document.querySelectorAll('#others .tile').length};
            """)
            print("T40_STARTUP_DOM=", json.dumps(state, ensure_ascii=False))
            self.assertEqual(state["hs"], "host-ready")
            self.assertEqual(state["fed"], "1", "启动后页面应自动收到一次数据")
            self.assertGreater(state["recommended"], 0, "查询方式区必须有选项节点")
            self.assertGreater(state["others"], 0, "其他角度区必须有选项节点")
        finally:
            app.shutdown()


class TestCorruptGeometryFallsBack(unittest.TestCase):
    def test_tiny_saved_geometry_is_replaced_by_usable_default(self):
        import tempfile
        from PySide6.QtCore import QByteArray, QSettings
        from clipllm02.studio.web.host import WebShell
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "geometry.ini")
            tiny = WebShell(geometry_settings=QSettings(path, QSettings.IniFormat))
            tiny.resize(8, 8)
            tiny.show()
            _APP.processEvents()
            tiny.close()
            _APP.processEvents()
            reopened = WebShell(geometry_settings=QSettings(
                path, QSettings.IniFormat))
            try:
                self.assertGreaterEqual(reopened.width(), 320,
                                        "损坏几何不得让真入口变成 8x8 空窗")
                self.assertGreaterEqual(reopened.height(), 240)
            finally:
                reopened.hide()
                tiny.hide()


if __name__ == "__main__":
    unittest.main()
