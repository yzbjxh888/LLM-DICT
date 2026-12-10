"""票 37 闸门 A：三个设置页入口必须唤起 HTML 设置页。

票 36 把原生窗口藏了；S1 已彻底删除原生 open_settings，
F3 / 托盘 / tab 三处统一指向 HTML 设置页。本闸门把三处入口、
F3 可配置语义与原生方法退役钉死，不碰系统层交互。
"""
import os
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication, QSystemTrayIcon  # noqa: E402

QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts, True)
_APP = QApplication.instance() or QApplication([])

from clipllm02 import load_defaults  # noqa: E402
from clipllm02.studio.app import StudioApp  # noqa: E402


def make_app():
    for widget in QApplication.topLevelWidgets():
        if widget.isVisible():
            widget.hide()
    settings = load_defaults()
    # 本地预览：0 网络，不启请求线程
    for key in ("desktop_api_url", "desktop_api_key", "desktop_model",
                "desktop_vision_api_url", "desktop_vision_api_key",
                "desktop_vision_model"):
        settings.data[key] = ""
    return StudioApp(settings, poll_interval=5.0)


class TestSettingsEntries(unittest.TestCase):
    def setUp(self):
        self.studio = make_app()
        self.studio.start()
        self.shell = self.studio.web_shell
        self.shell.set_page("detect")
        self.studio._raise_webshell()

    def tearDown(self):
        self.studio.shutdown()

    def test_f3_signal_opens_html_settings_page(self):
        self.studio.window.settings_requested.emit()
        QApplication.processEvents()
        self.assertEqual(self.shell.current_page, "settings",
                         "F3 必须切到 HTML 设置页")
        self.assertTrue(self.shell.isVisible())
        self.assertFalse(self.studio.window.isVisible(),
                         "原生窗口必须保持隐藏")

    def test_tray_action_opens_html_settings_page(self):
        with patch.object(QSystemTrayIcon, "isSystemTrayAvailable",
                          return_value=True):
            app = make_app()
        try:
            app.start()
            actions = app.tray.contextMenu().actions()
            action = next(a for a in actions if "设置" in a.text())
            action.trigger()
            QApplication.processEvents()
            self.assertEqual(app.web_shell.current_page, "settings",
                             "托盘设置菜单必须切到 HTML 设置页")
            self.assertTrue(app.web_shell.isVisible())
            self.assertFalse(app.window.isVisible())
        finally:
            app.shutdown()

    def test_tab_signal_opens_html_settings_page(self):
        tab = self.studio.window.current_tab()
        self.assertIsNotNone(tab)
        tab.settings_requested.emit()
        QApplication.processEvents()
        self.assertEqual(self.shell.current_page, "settings",
                         "tab 的设置信号必须切到 HTML 设置页")

    def test_settings_hotkey_rebind_takes_effect(self):
        keys_before = [s.key().toString()
                       for s in self.studio.window._shortcuts]
        self.assertIn("F3", keys_before, "出厂设置键必须是 F3")
        self.studio.settings.data["hotkeys"]["settings"] = "Ctrl+F6"
        self.studio.window.apply_hotkeys()
        keys = [s.key().toString() for s in self.studio.window._shortcuts]
        self.assertIn("Ctrl+F6", keys, "改键后新键必须生效")
        self.assertNotIn("F3", keys, "改键后旧键必须失效")
        shortcut = next(s for s in self.studio.window._shortcuts
                        if s.key().toString() == "Ctrl+F6")
        shortcut.activated.emit()
        QApplication.processEvents()
        self.assertEqual(self.shell.current_page, "settings",
                         "改键后的快捷键仍须唤起 HTML 设置页")

    def test_native_open_settings_is_retired(self):
        # S1 契约变更：原生设置子进程入口已删除，三处入口只走 HTML 设置页。
        self.assertFalse(callable(getattr(self.studio, "open_settings", None)))


if __name__ == "__main__":
    unittest.main()
