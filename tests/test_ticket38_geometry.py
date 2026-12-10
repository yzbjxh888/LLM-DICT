"""票 38 闸门③：WebShell 几何字节用 QSettings 保存 / 重开恢复。

只验数据层：关闭写 QSettings、新壳读回同一份 QByteArray、空值不炸。
真机拖大关窗重开属于验收①的 Wayland 自测，本文件不冒充。
"""
import os
import tempfile
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QByteArray, QSettings  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

_APP = QApplication.instance() or QApplication([])

from clipllm02.studio.web.host import WebShell  # noqa: E402


class TestWindowGeometry(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, "geometry.ini")
        self.store = QSettings(self.path, QSettings.IniFormat)
        self.shell = WebShell(geometry_settings=self.store)
        self.shell.show()
        _APP.processEvents()

    def tearDown(self):
        self.shell.hide()
        _APP.processEvents()
        self.tmp.cleanup()

    def _stored(self):
        return QSettings(self.path, QSettings.IniFormat).value(
            "geometry", QByteArray())

    def test_close_event_writes_savegeometry_bytes_to_qsettings(self):
        self.shell.resize(917, 633)
        _APP.processEvents()
        expected = self.shell.saveGeometry()
        self.assertFalse(expected.isEmpty(), "夹具必须拿到真实几何字节")

        self.shell.close()
        _APP.processEvents()

        stored = self._stored()
        self.assertIsInstance(stored, QByteArray, "几何必须以字节存，不存宽高整数")
        self.assertFalse(stored.isEmpty(), "关闭后 QSettings 里应有几何字节")
        self.assertEqual(bytes(stored), bytes(expected),
                         "关闭保存的字节必须等于关闭前的 saveGeometry()")

    def test_new_shell_feeds_saved_bytes_into_restoregeometry(self):
        # offscreen 虚拟屏只有 800x800，restoreGeometry 会把大于屏幕的几何
        # 夹到 798；夹具取 640x480，避免把平台夹取误判成生产缺陷。
        self.shell.resize(640, 480)
        _APP.processEvents()
        expected = self.shell.saveGeometry()
        self.shell.close()
        _APP.processEvents()
        stored = self._stored()
        self.assertEqual(bytes(stored), bytes(expected))

        seen = []
        original = WebShell.restoreGeometry

        def spy(shell, geometry):
            seen.append(QByteArray(geometry))
            return original(shell, geometry)

        with patch.object(WebShell, "restoreGeometry", spy):
            second = WebShell(geometry_settings=QSettings(
                self.path, QSettings.IniFormat))
        try:
            self.assertEqual(len(seen), 1, "新壳必须恰好调用一次 restoreGeometry")
            self.assertEqual(bytes(seen[0]), bytes(stored),
                             "喂给 restoreGeometry 的字节必须与关前保存的逐字一致")
            self.assertEqual((second.width(), second.height()), (640, 480),
                             "重开后尺寸必须恢复")
        finally:
            second.hide()

    def test_absent_geometry_does_not_crash(self):
        empty = WebShell(geometry_settings=QSettings(
            os.path.join(self.tmp.name, "none.ini"), QSettings.IniFormat))
        try:
            self.assertFalse(empty.saveGeometry().isEmpty())
        finally:
            empty.hide()


if __name__ == "__main__":
    unittest.main()
