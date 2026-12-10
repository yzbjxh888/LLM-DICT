"""性能闸门：复制路径不重载页面、不开 QEventLoop；WebShell 贴鼠标弹出。

用 stub 钉死调用契约（快、确定），另留一条真 WebEngine 集成用例证明
同页 feed 确实抵达 DOM 且没有触发 _load。
"""
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEventLoop, QPoint, QRect, QSettings, QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication, QWidget  # noqa: E402

_APP = QApplication.instance() or QApplication([])

import clipllm02.studio.web.host as host  # noqa: E402
from clipllm02.studio.app import StudioApp  # noqa: E402
from clipllm02.studio.web.host import (PAGE_URLS, RenderContainer,  # noqa: E402
                                       WebShell)


def pump(ms=120):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


class _FakePage:
    def __init__(self):
        self.calls = []

    def runJavaScript(self, expr, *args):
        self.calls.append((expr, args))


class _FakeView:
    def __init__(self):
        self._page = _FakePage()

    def page(self):
        return self._page


class _FakeBridge:
    def __init__(self, ready=True):
        self._ready = ready
        self.resets = []
        self.feeds = []

    def is_ready(self, page):
        return self._ready

    def reset_page(self, page):
        self.resets.append(page)

    def feed(self, payload):
        self.feeds.append(payload)


def bare_shell(ready=True):
    """不走 QWebEngine 构造，只测 host.py 的方法契约。"""
    shell = WebShell.__new__(WebShell)
    shell._page_name = "detect"
    shell.bridge = _FakeBridge(ready=ready)
    shell.view = _FakeView()
    shell.on_page_change = None
    return shell


class TestSetPageIncremental(unittest.TestCase):
    def test_same_page_does_not_reload_or_reset_handshake(self):
        shell = bare_shell()
        with patch.object(host, "_load") as load, \
                patch.object(host.QEventLoop, "exec", side_effect=AssertionError):
            shell.set_page("detect")
        load.assert_not_called()
        self.assertEqual(shell.bridge.resets, [], "同页不得重置握手状态")
        self.assertEqual(shell._page_name, "detect")

    def test_page_change_reloads_and_rearms(self):
        shell = bare_shell()
        hook = MagicMock()
        shell.on_page_change = hook
        with patch.object(host, "_load_async") as load:
            shell.set_page("result")
        load.assert_called_once_with(shell.view, PAGE_URLS["result"])
        self.assertEqual(shell.bridge.resets, ["result"])
        self.assertEqual(shell._page_name, "result")
        hook.assert_called_once_with("result")

    def test_feed_clipboard_same_page_is_incremental(self):
        """chain.feed_clipboard 每次复制都 set_page('detect')：不得重载。"""
        from clipllm02 import load_defaults
        from clipllm02.studio.web.chain import WebChain

        shell = bare_shell()
        chain = WebChain(settings=load_defaults())
        chain._shell = shell
        with patch.object(host, "_load") as load, \
                patch.object(host, "QEventLoop",
                             side_effect=AssertionError("复制路径不得开 QEventLoop")):
            chain.feed_clipboard("PERF 复制原文", input_kind="text")
        load.assert_not_called()
        self.assertEqual(shell.bridge.resets, [])
        self.assertEqual(len(shell.bridge.feeds), 1)
        self.assertEqual(shell.bridge.feeds[0]["raw_text"], "PERF 复制原文")
        calls = shell.view.page().calls
        self.assertEqual(len(calls), 1, "同页 feed 只投一次 JS")
        self.assertIn("window.qtFeed(", calls[0][0])


class TestFireAndForgetJs(unittest.TestCase):
    def test_deliver_uses_bare_run_javascript_without_callback(self):
        shell = bare_shell()
        with patch.object(host, "QEventLoop",
                          side_effect=AssertionError("feed 不得新建 QEventLoop")):
            shell._deliver({"page": "detect", "raw_text": "FF"})
        calls = shell.view.page().calls
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][1], (), "fire-and-forget 不传回调")
        self.assertIn("window.qtFeed(", calls[0][0])

    def test_run_js_probe_path_is_kept(self):
        shell = bare_shell()
        with patch.object(host, "_run_js", return_value="probe") as probe:
            self.assertEqual(shell.js("1+1"), "probe")
        probe.assert_called_once_with(shell.view.page(), "1+1", 20000)

    def test_render_container_render_is_fire_and_forget(self):
        class _ContainerStub:
            def __init__(self):
                self.view = _FakeView()

            def page(self):
                return self.view.page()

        container = _ContainerStub()
        with patch.object(host, "QEventLoop",
                          side_effect=AssertionError("render 不得新建 QEventLoop")):
            RenderContainer.render(container, "<div id='x'></div>")
        calls = container.view.page().calls
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][1], ())
        self.assertIn("window.qtFeed(", calls[0][0])


class _Screen:
    def __init__(self, rect):
        self._rect = rect

    def availableGeometry(self):
        return self._rect


class TestFollowMouse(unittest.TestCase):
    def test_places_near_cursor(self):
        widget = QWidget()
        widget.resize(300, 200)
        try:
            with patch.object(host.QCursor, "pos", return_value=QPoint(100, 100)), \
                    patch.object(host.QGuiApplication, "screenAt", return_value=None), \
                    patch.object(host.QGuiApplication, "primaryScreen",
                                 return_value=_Screen(QRect(0, 0, 800, 600))):
                WebShell.follow_mouse(widget)
            self.assertEqual((widget.x(), widget.y()), (114, 114))
        finally:
            widget.deleteLater()

    def test_flips_and_clamps_inside_available_geometry(self):
        widget = QWidget()
        widget.resize(300, 200)
        try:
            with patch.object(host.QCursor, "pos", return_value=QPoint(780, 580)), \
                    patch.object(host.QGuiApplication, "screenAt", return_value=None), \
                    patch.object(host.QGuiApplication, "primaryScreen",
                                 return_value=_Screen(QRect(0, 0, 800, 600))):
                WebShell.follow_mouse(widget)
            area = QRect(0, 0, 800, 600)
            self.assertLessEqual(widget.x() + widget.width(), area.right())
            self.assertLessEqual(widget.y() + widget.height(), area.bottom())
            self.assertGreaterEqual(widget.x(), area.left())
            self.assertGreaterEqual(widget.y(), area.top())
            self.assertEqual((widget.x(), widget.y()), (466, 366))
        finally:
            widget.deleteLater()

    def test_no_screen_is_noop(self):
        widget = QWidget()
        widget.move(7, 9)
        try:
            with patch.object(host.QCursor, "pos", return_value=QPoint(10, 10)), \
                    patch.object(host.QGuiApplication, "screenAt", return_value=None), \
                    patch.object(host.QGuiApplication, "primaryScreen",
                                 return_value=None):
                WebShell.follow_mouse(widget)
            self.assertEqual((widget.x(), widget.y()), (7, 9))
        finally:
            widget.deleteLater()


class _WinIdStub:
    def winId(self):
        return 4242


class TestAttentionSuppression(unittest.TestCase):
    def test_offscreen_skips_x11(self):
        with patch.object(host.QGuiApplication, "platformName",
                          return_value="offscreen"), \
                patch.object(host.QTimer, "singleShot") as timer, \
                patch.object(host.x11_state, "clear_demands_attention") as clear:
            WebShell.suppress_demands_attention(_WinIdStub())
        clear.assert_not_called()
        timer.assert_not_called()

    def test_xcb_clears_now_and_once_more_after_map(self):
        delayed = []
        with patch.object(host.QGuiApplication, "platformName",
                          return_value="xcb"), \
                patch.object(host.QTimer, "singleShot",
                             side_effect=lambda ms, fn: delayed.append((ms, fn))), \
                patch.object(host.x11_state, "clear_demands_attention") as clear:
            WebShell.suppress_demands_attention(_WinIdStub())
            clear.assert_called_once_with(4242)
            self.assertEqual(len(delayed), 1)
            self.assertEqual(delayed[0][0], 120)
            delayed[0][1]()
            self.assertEqual(clear.call_count, 2, "WM 异步置位需补发一次")


class TestRaiseWebshell(unittest.TestCase):
    def test_single_raise_path_does_all_three(self):
        stub = MagicMock()
        StudioApp._raise_webshell(stub)
        stub.web_shell.follow_mouse.assert_called_once_with()
        stub.web_shell.show.assert_called_once_with()
        stub.web_shell.raise_.assert_called_once_with()
        stub.web_shell.suppress_demands_attention.assert_called_once_with()

    def test_no_shell_is_noop(self):
        stub = MagicMock()
        stub.web_shell = None
        StudioApp._raise_webshell(stub)


class TestNoticeToHtml(unittest.TestCase):
    @staticmethod
    def _stub(shell):
        stub = MagicMock()
        stub.web_shell = shell
        stub.settings = {"desktop_font_size": 14, "desktop_dark_theme": False}
        return stub

    def test_notice_feeds_result_page_when_shell_exists(self):
        shell = MagicMock()
        stub = self._stub(shell)
        StudioApp._notice(stub, "标题", "含 <b> 标记 & 符号")
        shell.set_page.assert_called_once_with("result")
        payload = shell.feed.call_args[0][0]
        self.assertEqual(payload["page"], "result")
        self.assertEqual(payload["fields_kind"], "notice")
        self.assertIn("标题", payload["fields_html"])
        self.assertIn("&lt;b&gt;", payload["fields_html"], "原文必须转义")
        stub.window.current_tab.assert_not_called()

    def test_notice_falls_back_to_native_tab_without_shell(self):
        stub = self._stub(None)
        StudioApp._notice(stub, "无壳提示", "正文")
        args, kwargs = stub.window.current_tab.return_value.show_result.call_args
        self.assertIn("无壳提示", args[0])
        self.assertEqual(kwargs["title"], "无壳提示")

    def test_no_tray_bubble_for_html_hints(self):
        src = Path(host.__file__).parents[1] / "app.py"
        text = src.read_text(encoding="utf-8")
        self.assertNotIn("showMessage", text,
                         "能走 HTML 的提示不再发托盘气泡")

    def test_native_settings_method_retired_html_page_is_only_contract(self):
        """S1：原生设置子进程方法删除；HTML 设置页是唯一契约。"""
        self.assertFalse(hasattr(StudioApp, "open_settings"))
        stub = MagicMock()
        stub.web_shell = None
        StudioApp.open_html_settings(stub)
        stub.window.current_tab.return_value.show_result.assert_not_called()
        live = MagicMock()
        stub.web_shell = live
        StudioApp.open_html_settings(stub)
        live.set_page.assert_called_once_with("settings")


class TestSamePageFeedIntegration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        path = os.path.join(cls.tmp.name, "host_perf.ini")
        cls.shell = WebShell(geometry_settings=QSettings(
            path, QSettings.IniFormat))
        cls.shell.show()
        pump(300)

    @classmethod
    def tearDownClass(cls):
        cls.shell.hide()
        pump()
        cls.tmp.cleanup()

    def test_repeated_feed_updates_dom_without_reload(self):
        payload = {
            "page": "detect", "raw_text": "PERF同页增量", "menu": {},
            "categories": [], "angle_cards": [], "zones": [],
        }
        with patch.object(host, "_load") as load:
            self.shell.set_page("detect")
            load.assert_not_called()
            self.shell.feed(payload)
        pump(120)
        raw = self.shell.js("document.getElementById('raw-text').textContent")
        self.assertEqual(raw, "PERF同页增量", "同页 feed 必须真的落到 DOM")
        fed = self.shell.js("document.body.dataset.fed")
        self.assertEqual(fed, "1")


if __name__ == "__main__":
    unittest.main()
