"""S1 契约：原生设置子进程链已退役，HTML 设置页是唯一入口。

正向断言打开 HTML 设置页真的被调用，负向断言只用于确认旧链不再可达。
"""
import contextlib
import io
import os
import unittest
from pathlib import Path
from unittest.mock import MagicMock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication  # noqa: E402

_APP = QApplication.instance() or QApplication([])

from clipllm02.studio import input_host  # noqa: E402
from clipllm02.studio.app import StudioApp  # noqa: E402
from clipllm02.studio.input_bridge import InputBridge  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


class TestSettingsChildRetired(unittest.TestCase):
    def test_open_html_settings_is_positive_contract(self):
        stub = MagicMock()
        StudioApp.open_html_settings(stub)
        stub._raise_webshell.assert_called_once_with()
        stub.web_shell.set_page.assert_called_once_with("settings")

    def test_native_entry_and_bridge_signal_removed(self):
        self.assertFalse(hasattr(StudioApp, "open_settings"))
        self.assertFalse(hasattr(InputBridge, "request_settings"))
        self.assertFalse(hasattr(InputBridge, "settings_ready"))

    def test_input_host_rejects_settings_mode(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            with self.assertRaises(SystemExit):
                input_host.main(["--mode", "settings", "--output",
                                 "/tmp/clipllm02-s1-unused.json"])
        self.assertIn("settings", err.getvalue())

    def test_source_has_no_child_settings_chain(self):
        app_src = (ROOT / "src/clipllm02/studio/app.py").read_text(encoding="utf-8")
        bridge_src = (ROOT / "src/clipllm02/studio/input_bridge.py").read_text(encoding="utf-8")
        host_src = (ROOT / "src/clipllm02/studio/input_host.py").read_text(encoding="utf-8")
        self.assertNotIn("def open_settings(", app_src)
        self.assertNotIn("request_settings", app_src)
        self.assertNotIn("settings_ready", app_src)
        self.assertNotIn("request_settings", bridge_src)
        self.assertNotIn("settings_ready", bridge_src)
        self.assertNotIn('"--mode", "settings"', bridge_src)
        self.assertNotIn('choices=["line", "prompt", "settings"]', host_src)


if __name__ == "__main__":
    unittest.main()
