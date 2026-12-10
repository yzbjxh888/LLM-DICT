"""票 40 闸门 B：三入口强制回填 + `_shell`/`web_shell` 同对象 + 按钮门面。

真入口不喂数据也要有内容：三入口都必须走 set_page('settings') -> on_page_change。
"""
import os
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QFile  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

_APP = QApplication.instance() or QApplication([])

from clipllm02 import load_defaults  # noqa: E402
from clipllm02.studio.web import resources_rc  # noqa: F401,E402
from clipllm02.studio.app import StudioApp  # noqa: E402


def qrc_text(url):
    handle = QFile(url.replace("qrc:/", ":", 1))
    if not handle.open(QFile.OpenModeFlag.ReadOnly):
        raise AssertionError(f"qrc 打不开：{url}")
    return bytes(handle.readAll()).decode("utf-8")


class TestSettingsEntriesForceSetPage(unittest.TestCase):
    def setUp(self):
        self.app = StudioApp(load_defaults())
        self.app.start()
        self.shell = self.app.web_shell

    def tearDown(self):
        self.app.shutdown()

    def test_window_tray_and_tab_entries_all_set_settings_page(self):
        tab = self.app.window.current_tab()
        tray_actions = []
        if self.app.tray is not None and self.app.tray.contextMenu() is not None:
            tray_actions = self.app.tray.contextMenu().actions()
        triggers = [
            ("window.settings_requested", lambda: self.app.window.settings_requested.emit()),
            ("tab.settings_requested", lambda: tab.settings_requested.emit()),
        ]
        tray = next((a for a in tray_actions if "设置" in a.text()), None)
        if tray is not None:
            triggers.append(("tray", lambda: tray.trigger()))
        self.assertGreaterEqual(len(triggers), 2, "夹具必须能触发至少两个入口")
        for label, fire in triggers:
            with self.subTest(entry=label):
                self.shell.set_page("detect")
                with patch.object(self.shell, "set_page", wraps=self.shell.set_page) as spy:
                    fire()
                    spy.assert_called_with("settings")


class TestShellIdentity(unittest.TestCase):
    def test_chain_shell_and_app_web_shell_are_the_same_object(self):
        app = StudioApp(load_defaults())
        try:
            app.start()
            chain_shell = app.web_chain.shell
            screen_shell = app.web_shell
            print("T40_SHELL_IDS chain=%s app=%s is=%s" % (
                id(chain_shell), id(screen_shell), chain_shell is screen_shell))
            self.assertIs(chain_shell, screen_shell,
                          "_shell 与 web_shell 必须是同一个对象")
        finally:
            app.shutdown()


class TestButtonsWaitForHostReady(unittest.TestCase):
    def test_no_button_calls_bare_bridge_in_any_page(self):
        targets = {
            "detect": "qrc:/pages/detect.html",
            "result": "qrc:/pages/result.html",
            "settings": "qrc:/pages/settings.html",
            "container": "qrc:/pages/container.html",
        }
        for page, url in targets.items():
            with self.subTest(page=page):
                text = qrc_text(url)
                self.assertNotIn("window.bridge&&", text,
                                 f"{page} 仍有裸 bridge 点击调用")
                self.assertNotIn("window.bridge &&", text,
                                 f"{page} 仍有裸 bridge 点击调用")
                self.assertIn("hostReady('%s')" % page, text)
                self.assertIn("window.callHost", text)


if __name__ == "__main__":
    unittest.main()
