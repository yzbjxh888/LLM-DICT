"""票 35 闸门 B：真启动入口创建并显示 HTML 三页 WebShell，剪贴板原文转发。

红线（用户原话）：用 .venv/bin/clipllm02-desktop 启动后屏幕出现 HTML 三页，
不是老原生界面。这里用 offscreen 构造同一 StudioApp.start() 真路径验 DOM。
"""
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts, True)
_APP = QApplication.instance() or QApplication([])

from unittest.mock import patch  # noqa: E402

from clipllm02 import load_defaults  # noqa: E402
from clipllm02.studio.app import StudioApp  # noqa: E402
from clipllm02.studio.web.host import DOM_MARKERS, PAGE_URLS  # noqa: E402

RAW = "票35 用户真复制的原文：量子退相干与薛定谔方程的对应关系"


class _StartedApp(unittest.TestCase):
    def setUp(self):
        self.studio = StudioApp(load_defaults())
        self.studio.start()

    def tearDown(self):
        self.studio.shutdown()


class TestRealEntryShowsHTML(_StartedApp):
    def test_start_creates_web_chain_with_shell_from_the_real_app(self):
        chain = getattr(self.studio, "web_chain", None)
        self.assertIsNotNone(chain, "StudioApp.start() 未构造 WebChain")
        shell = getattr(self.studio, "web_shell", None)
        self.assertIsNotNone(shell, "StudioApp.start() 未构造 WebShell")
        self.assertIs(chain.shell, shell, "web_shell 不是 app 创建的 chain 的壳")
        self.assertEqual(shell.objectName(), "webShell")
        self.assertTrue(shell.isVisible(), "WebShell 没显示，用户仍只看到原生界面")
        self.assertEqual(shell.current_page, "detect")

    def test_three_html_pages_are_qrc_backed(self):
        """green-at-RED 回归门：三页资源未被本票破坏。"""
        from PySide6.QtCore import QFile

        self.assertEqual(set(PAGE_URLS), {"detect", "result", "settings"})
        for name, url in PAGE_URLS.items():
            handle = QFile(url.replace("qrc:/", ":/", 1))
            self.assertTrue(handle.open(QFile.OpenModeFlag.ReadOnly), url)
            text = bytes(handle.readAll()).decode("utf-8")
            handle.close()
            self.assertIn(DOM_MARKERS[name], text)
            self.assertIn("<!doctype html>", text.lower())

    def test_only_webshell_visible_not_native_window(self):
        """票 36 改写：原生窗口保持隐藏，屏幕只留 HTML 壳（原门不删）。"""
        self.assertFalse(self.studio.window.isVisible(),
                         "票 36：原生窗口不得再显示")
        self.assertTrue(self.studio.web_shell.isVisible(),
                        "HTML WebShell 必须可见")


class TestClipboardForwarding(_StartedApp):
    def test_text_found_forwards_original_text_and_keeps_native_handler(self):
        chain = self.studio.web_chain
        with patch.object(self.studio, "process_text") as native:
            self.studio.clip_monitor.text_found.emit(RAW)
        native.assert_called_once_with(RAW, source="clipboard")
        feeds = [e["payload"] for e in chain.events if e["type"] == "feed"]
        self.assertTrue(feeds, "剪贴板文本没有喂给 WebChain")
        self.assertEqual(feeds[-1]["raw_text"], RAW)
        self.assertEqual(feeds[-1]["input_kind"], "text")
        self.assertEqual(feeds[-1]["page"], "detect")
        zones = [z["id"] for z in feeds[-1]["zones"]]
        self.assertEqual(zones, ["query_methods", "other_angles", "custom_input"])

    def test_image_found_forwards_image_kind_and_keeps_native_handler(self):
        chain = self.studio.web_chain
        with patch.object(self.studio, "on_vision") as native:
            self.studio.clip_monitor.image_found.emit()
        native.assert_called_once_with(source="clipboard")
        feeds = [e["payload"] for e in chain.events if e["type"] == "feed"]
        self.assertTrue(feeds, "剪贴板图片没有喂给 WebChain")
        self.assertEqual(feeds[-1]["input_kind"], "image_screenshot")
        self.assertEqual(feeds[-1]["page"], "detect")
        self.assertNotEqual(
            [t["label"] for t in feeds[-1]["menu"]["recommended"]],
            [t["label"] for t in chain.feed_clipboard(RAW, input_kind="text")[
                "menu"]["recommended"]],
            "图片与文本必须走两套不同路由内容")


if __name__ == "__main__":
    unittest.main()
