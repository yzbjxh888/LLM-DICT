"""票 36 闸门 D：Esc 四层语义用真实 QKeyEvent 逐层断言。

不直接调用 dismiss：QTest.keyClick 打给 WebShell，由 keyPressEvent 送进
main_window.py:221 的既有状态机。每层单独一条 gate。
"""
import os
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QSystemTrayIcon  # noqa: E402

QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts, True)
_APP = QApplication.instance() or QApplication([])

from clipllm02 import load_defaults  # noqa: E402
from clipllm02.studio.app import StudioApp  # noqa: E402


class TestEscLayers(unittest.TestCase):
    def setUp(self):
        for w in QApplication.topLevelWidgets():
            if w.isVisible():
                w.hide()
        self.studio = StudioApp(load_defaults())
        self.studio.start()
        self.shell = self.studio.web_shell
        self.window = self.studio.window
        # 隔离输入法独立进程的真实活跃状态，逐层注入。
        self.window._input_active = lambda: False
        self.window._ime_last = 0

    def tearDown(self):
        self.studio.shutdown()

    def _esc(self):
        QTest.keyClick(self.shell, Qt.Key_Escape)
        QApplication.processEvents()

    def test_layer1_ime_composition_owns_escape(self):
        self.window._input_active = lambda: True
        self.shell.set_page("detect")
        self._esc()
        self.assertTrue(self.shell.isVisible(),
                        "输入法组词时 Esc 不该动窗口")
        self.assertEqual(self.shell.current_page, "detect")

    def test_layer2_text_in_dialog_only_clears_text(self):
        # 原生窗口按票 36 保持隐藏，headless 下无法给它内部控件真实焦点；
        # 只注入 focusWidget 状态，四层判断仍由既有状态机真跑。
        self.window.query_edit.setText("票36组词abc")
        with patch.object(QApplication, "focusWidget",
                          return_value=self.window.query_edit):
            self._esc()
        self.assertEqual(self.window.query_edit.text(), "",
                         "第一下 Esc 应只清空文字")
        self.assertTrue(self.shell.isVisible(),
                        "有字时 Esc 不该关框")
        self.assertEqual(self.shell.current_page, "detect")

    def test_layer3_result_page_goes_back_to_detect(self):
        self.shell.set_page("result")
        with patch.object(self.window, "current_tab", return_value=None):
            self._esc()
        self.assertEqual(self.shell.current_page, "detect",
                         "结果页 Esc 应回初判页")
        self.assertTrue(self.shell.isVisible(), "回初判不该隐藏窗口")

    def test_layer4_detect_page_hides_but_process_stays(self):
        self.shell.set_page("detect")
        with patch.object(self.window, "current_tab", return_value=None):
            self._esc()
        self.assertFalse(self.shell.isVisible(),
                         "初判页 Esc 应隐藏 WebShell")
        self.assertIsNotNone(QApplication.instance(),
                             "隐藏窗口不等于退出进程")
        self.assertTrue(self.studio._alive, "进程必须后台常驻")

    def test_tray_brings_hidden_shell_back(self):
        self.shell.set_page("detect")
        with patch.object(self.window, "current_tab", return_value=None):
            self._esc()
        self.assertFalse(self.shell.isVisible())
        self.studio._on_tray_activated(
            QSystemTrayIcon.ActivationReason.Trigger)
        self.assertTrue(self.shell.isVisible(), "托盘没能把壳唤回")
        self.assertFalse(self.window.isVisible(),
                         "托盘唤回的必须是 WebShell 而非原生窗口")


if __name__ == "__main__":
    unittest.main()
