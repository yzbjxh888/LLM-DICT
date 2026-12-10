"""票 36 闸门 C：托盘 / 复制 / IPC 三入口都唤起 WebShell，原生窗口仍隐藏。

green-at-RED 门：三处入口在闸门 A 的最小 GREEN 中已随收口 helper 一并改好，
故首跑预期为绿；每条都由 scripts/ticket36_counterproof.py 改坏 → 具名失败 →
字节还原 → sha256 一致来证明门真的咬住那条线。
"""
import os
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QBuffer, QByteArray, Qt  # noqa: E402
from PySide6.QtGui import QColor, QImage  # noqa: E402
from PySide6.QtWidgets import QApplication, QSystemTrayIcon  # noqa: E402

QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts, True)
_APP = QApplication.instance() or QApplication([])

from clipllm02 import load_defaults  # noqa: E402
from clipllm02.studio.app import StudioApp  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def _png_bytes() -> bytes:
    img = QImage(8, 8, QImage.Format_ARGB32)
    img.fill(QColor("red"))
    ba = QByteArray()                      # 必须持有引用，临时对象会被回收
    buf = QBuffer(ba)
    buf.open(QBuffer.OpenModeFlag.WriteOnly)
    assert img.save(buf, "PNG")
    data = bytes(ba)
    buf.close()
    return data


class _WakeApp(unittest.TestCase):
    def setUp(self):
        for w in QApplication.topLevelWidgets():
            if w.isVisible():
                w.hide()
        self.studio = StudioApp(load_defaults())
        self.studio.start()
        self.shell = self.studio.web_shell
        self.shell.hide()          # 先隐藏，才能证明入口真的把它唤起

    def tearDown(self):
        self.studio.shutdown()

    def _assert_only_shell_visible(self):
        self.assertTrue(self.shell.isVisible(), "入口没有唤起 WebShell")
        self.assertFalse(self.studio.window.isVisible(),
                         "入口又把原生窗口显示出来了")
        visible = [w for w in QApplication.topLevelWidgets() if w.isVisible()]
        self.assertEqual(len(visible), 1,
                         f"可见顶层窗口数应为 1，实际 {len(visible)}")
        self.assertIs(visible[0], self.shell)


class TestWakeEntries(_WakeApp):
    def test_tray_activation_wakes_webshell_only(self):
        self.studio._on_tray_activated(
            QSystemTrayIcon.ActivationReason.Trigger)
        self._assert_only_shell_visible()

    def test_clipboard_text_wakes_webshell_only(self):
        self.studio.clip_monitor.text_found.emit("票36 复制触发")
        self._assert_only_shell_visible()

    def test_ipc_vision_cmd_wakes_webshell_only(self):
        (self.studio.ipc_dir / "vision.cmd").write_text("")
        with patch("clipllm02.studio.app.capture_screenshot",
                   return_value=(_png_bytes(), "image/png")):
            self.studio._check_ipc()
        self._assert_only_shell_visible()

    def test_no_native_show_call_sites_remain(self):
        src = (ROOT / "src/clipllm02/studio/app.py").read_text(
            encoding="utf-8")
        self.assertEqual(src.count("self.window.show_without_focus("), 0,
                         "app.py 仍有唤起原生窗口的调用点")


if __name__ == "__main__":
    unittest.main()
