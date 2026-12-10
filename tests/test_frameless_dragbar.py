"""甲方案（无框顶栏）locked tests.

- WebShell 构造时即无边框（FramelessWindowHint），且提供 start_drag()
  用 Qt 原生 startSystemMove（不让 Chromium 吃拖动事件）。
- bridge 有 dragWindowRequested 信号 + dragWindow 槽；chain 接到 shell.start_drag。
- 三页顶栏有 drag-handle 和 close ×；detect 页已删 raw-text / query_methods 冗余区。
"""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import unittest
from pathlib import Path
from unittest.mock import patch

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from clipllm02.studio.web.host import WebShell
from clipllm02.studio.web.bridge import PageBridge
from clipllm02.studio.web.chain import WebChain
from clipllm02.settings import load_defaults

_APP = QApplication.instance() or QApplication([])
_PAGES = Path(__file__).resolve().parents[1] / "src/clipllm02/studio/web/pages"


class TestFrameless(unittest.TestCase):
    def test_shell_is_frameless(self):
        shell = WebShell()
        self.assertTrue(shell.windowFlags() & Qt.FramelessWindowHint,
                        "WebShell 必须无边框（去掉系统标题栏）")
        # 标题字符串保留给无障碍/诊断，即便标题栏不显示。
        self.assertTrue(shell.windowTitle())
        shell.close()

    def test_shell_has_start_drag(self):
        shell = WebShell()
        self.assertTrue(hasattr(shell, "start_drag"),
                        "必须有 start_drag() 供网页拖动条调用")
        # startSystemMove 在无窗口句柄时也不应抛异常（幂等安全）。
        shell.start_drag()
        shell.close()


class TestDragBridge(unittest.TestCase):
    def test_bridge_has_drag_signal(self):
        b = PageBridge()
        self.assertTrue(hasattr(b, "dragWindowRequested"))
        self.assertTrue(hasattr(b, "dragWindow"))
        seen = []
        b.dragWindowRequested.connect(lambda: seen.append(1))
        b.dragWindow()
        self.assertEqual(seen, [1])

    def test_chain_wires_drag_to_shell(self):
        chain = WebChain(settings=load_defaults(), with_shell=True)
        shell = chain.shell
        with patch.object(shell, "start_drag") as sd:
            chain._bridge.dragWindow()
            self.assertTrue(sd.called, "网页拖动条必须触发 shell.start_drag")


class TestTopbarLayout(unittest.TestCase):
    def test_all_pages_have_drag_handle_and_close(self):
        for name in ("detect", "result", "settings"):
            html = (_PAGES / f"{name}.html").read_text(encoding="utf-8")
            self.assertIn("drag-handle", html, f"{name} 顶栏需有拖动条")
            self.assertIn("b.closeWindow()", html, f"{name} 顶栏需有关闭按钮")

    def test_detect_redundant_zones_removed(self):
        html = (_PAGES / "detect.html").read_text(encoding="utf-8")
        # 冗余区从视图隐藏（legacy-hidden），但 DOM 保留供数据链/回归使用。
        self.assertIn('id="raw-text" class="legacy-hidden"', html,
                      "raw-text 应从视图隐藏（保留 DOM）")
        self.assertIn('id="query_methods" data-zone="query_methods" class="legacy-hidden"',
                      html, "query_methods 应从视图隐藏（保留 DOM）")
        self.assertIn(".legacy-hidden", (_PAGES / "all-styles.css").read_text(encoding="utf-8"),
                      "CSS 必须有 legacy-hidden 隐藏规则")
        self.assertIn('id="search-input"', html, "查询框必须保留")
        self.assertIn('id="category-current"', html, "查询分类必须保留")


if __name__ == "__main__":
    unittest.main()
