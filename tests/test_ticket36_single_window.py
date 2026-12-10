"""票 36 闸门 A：屏幕只留 WebShell，原生窗口隐藏，系统层对象一个不删。

红线（用户截图）：前景原生窗口标题 `__main__.py`，背景 HTML 页，两个界面同时出现。
票 35 只验 WebShell VISIBLE 的探针不算数。
"""
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts, True)
_APP = QApplication.instance() or QApplication([])

from clipllm02 import load_defaults  # noqa: E402
from clipllm02.studio.app import StudioApp  # noqa: E402


class TestSingleWindow(unittest.TestCase):
    def setUp(self):
        # 同一 pytest 进程里 QApplication 复用：先隐藏前一条测试遗留的壳，
        # 让"可见顶层窗口数=1"等价于全新进程的真入口状态。
        for w in QApplication.topLevelWidgets():
            if w.isVisible():
                w.hide()
        self.studio = StudioApp(load_defaults())
        self.studio.start()

    def tearDown(self):
        self.studio.shutdown()

    def test_start_shows_only_html_webshell(self):
        shell = self.studio.web_shell
        self.assertTrue(shell.isVisible(), "WebShell 必须可见")
        self.assertFalse(self.studio.window.isVisible(),
                         "原生窗口仍可见：屏幕出现两个界面")
        visible = [w for w in QApplication.topLevelWidgets() if w.isVisible()]
        self.assertEqual(len(visible), 1,
                         f"可见顶层窗口数应为 1，实际 {len(visible)}")
        self.assertIs(visible[0], shell, "唯一可见的必须是 WebShell")

    def test_webshell_has_real_title_not_main_py(self):
        title = self.studio.web_shell.windowTitle().strip()
        self.assertTrue(title, "WebShell 没有设置标题")
        self.assertNotEqual(title, "__main__.py", "标题栏仍显示 __main__.py")
        self.assertIn("clip-llm", title)

    def test_system_layer_objects_still_created(self):
        """green-at-RED：系统层对象照常创建，只改显示哪个窗口。"""
        for name in ("clip_monitor", "ipc_timer", "input_bridge",
                     "web_chain", "tray"):
            self.assertTrue(hasattr(self.studio, name),
                            f"系统层对象被删：{name}")
        self.assertIsNotNone(self.studio.clip_monitor)
        self.assertIsNotNone(self.studio.ipc_timer)
        self.assertIsNotNone(self.studio.input_bridge)

    def test_escape_hook_installed_on_webshell(self):
        hook = getattr(self.studio.web_shell, "on_escape", None)
        self.assertTrue(callable(hook),
                        "WebShell 没有接管 Escape 的钩子")


if __name__ == "__main__":
    unittest.main()
