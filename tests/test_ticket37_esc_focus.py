"""票 37 闸门 B：Esc 必须能穿过 QWebEngineView 焦点，且只走一次四层状态机。

票 36 只把 keyPressEvent 写在 WebShell(QWidget) 上；焦点进 QWebEngineView
后 Esc 到不了外层。本闸门钉死 ApplicationShortcut + WebView 转发双保险，
并要求一次物理按键只触发一次 dismiss（不能连降两层）。
"""
import os
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, Qt  # noqa: E402
from PySide6.QtGui import QKeyEvent, QKeySequence, QShortcut  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts, True)
_APP = QApplication.instance() or QApplication([])

from clipllm02 import load_defaults  # noqa: E402
from clipllm02.studio.app import StudioApp  # noqa: E402
from clipllm02.studio.config import DEFAULT_HOTKEYS  # noqa: E402


def make_app():
    for widget in QApplication.topLevelWidgets():
        if widget.isVisible():
            widget.hide()
    settings = load_defaults()
    for key in ("desktop_api_url", "desktop_api_key", "desktop_model",
                "desktop_vision_api_url", "desktop_vision_api_key",
                "desktop_vision_model"):
        settings.data[key] = ""
    return StudioApp(settings, poll_interval=5.0)


class TestEscFocus(unittest.TestCase):
    def setUp(self):
        self.studio = make_app()
        self.studio.start()
        self.shell = self.studio.web_shell
        self.window = self.studio.window
        self.window._input_active = lambda: False
        self.window._ime_last = 0
        self.shell.set_page("detect")
        self.studio._raise_webshell()
        QApplication.processEvents()

    def tearDown(self):
        self.studio.shutdown()

    def test_dismiss_shortcut_is_application_global(self):
        expected = QKeySequence(DEFAULT_HOTKEYS["dismiss"]).toString()
        shorts = self.shell.findChildren(QShortcut)
        matching = [s for s in shorts if s.key().toString() == expected]
        self.assertTrue(matching, "WebShell 必须注册可配置的 dismiss 快捷键")
        self.assertEqual(matching[0].context(), Qt.ApplicationShortcut,
                         "dismiss 必须是 ApplicationShortcut，不然网页抢焦点就收不到")

    def test_webview_overrides_key_press_event(self):
        from PySide6.QtWebEngineWidgets import QWebEngineView
        self.assertIsNot(type(self.shell.view).keyPressEvent,
                         QWebEngineView.keyPressEvent,
                         "QWebEngineView 子类必须 override keyPressEvent 才能转发 Esc")

    def test_key_click_on_focused_webview_hits_state_machine_once(self):
        self.shell.set_page("result")
        calls = []
        original = self.shell.on_escape

        def record():
            calls.append("esc")
            return original()

        self.shell.on_escape = record
        try:
            with patch.object(self.window, "current_tab", return_value=None):
                QTest.keyClick(self.shell.view, Qt.Key_Escape)
                QApplication.processEvents()
            self.assertEqual(len(calls), 1,
                             "一次物理 Esc 只能降一层；重复触发会连关两层")
            self.assertEqual(self.shell.current_page, "detect",
                             "结果页 Esc 应回初判页")
        finally:
            self.shell.on_escape = original

    def test_direct_view_event_is_forwarded_to_shell(self):
        calls = []
        original = self.shell.on_escape
        self.shell.on_escape = lambda: calls.append("esc")
        try:
            event = QKeyEvent(QEvent.Type.KeyPress, Qt.Key_Escape,
                              Qt.KeyboardModifier.NoModifier)
            self.shell.view.keyPressEvent(event)
            QApplication.processEvents()
            self.assertEqual(calls, ["esc"],
                             "WebView 的 Esc 必须转发给顶层 WebShell")
        finally:
            self.shell.on_escape = original

    def test_dismiss_key_rebind_updates_webshell_shortcut(self):
        original = self.shell.dismiss_key
        try:
            self.studio.settings.data["hotkeys"]["dismiss"] = "Alt+Escape"
            # 走真链路：HTML 设置页保存 → chain 落盘 → reload_settings
            self.studio.reload_settings(self.studio.settings.as_dict())
            QApplication.processEvents()
            keys = [s.key().toString()
                    for s in self.shell.findChildren(QShortcut)]
            expected = QKeySequence("Alt+Escape").toString()
            self.assertIn(expected, keys,
                          "设置页改 dismiss 键后 WebShell 必须跟着改")
        finally:
            self.shell.set_dismiss_key(original)

    def test_four_layers_from_focused_webview(self):
        # 绿-at-RED：沿用票 36 的四层语义，焦点换成 QWebEngineView。
        self.window._input_active = lambda: True
        self.shell.set_page("detect")
        QTest.keyClick(self.shell.view, Qt.Key_Escape)
        QApplication.processEvents()
        self.assertEqual(self.shell.current_page, "detect")
        self.assertTrue(self.shell.isVisible())

        self.window._input_active = lambda: False
        self.window.query_edit.setText("组词abc")
        with patch.object(QApplication, "focusWidget",
                          return_value=self.window.query_edit):
            QTest.keyClick(self.shell.view, Qt.Key_Escape)
            QApplication.processEvents()
        self.assertEqual(self.window.query_edit.text(), "")

        self.shell.set_page("result")
        with patch.object(self.window, "current_tab", return_value=None):
            QTest.keyClick(self.shell.view, Qt.Key_Escape)
            QApplication.processEvents()
        self.assertEqual(self.shell.current_page, "detect")

        with patch.object(self.window, "current_tab", return_value=None):
            QTest.keyClick(self.shell.view, Qt.Key_Escape)
            QApplication.processEvents()
        self.assertFalse(self.shell.isVisible())
        self.assertTrue(self.studio._alive, "隐藏不等于退出")


if __name__ == "__main__":
    unittest.main()
