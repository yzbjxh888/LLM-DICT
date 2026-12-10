"""票：复制后初判页必须可靠置顶。

根因：票 36 后显示的是裸 QWidget WebShell，没有接原生窗口的
_NET_WM_STATE_ABOVE 机制；不抢焦点时 raise_() 被 Mutter 焦点保护拒绝，
窗口落到别的层。这里锁住 WebShell 的置顶契约与两个调用入口。
"""
import os
import unittest
from unittest.mock import MagicMock, patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication  # noqa: E402

_APP = QApplication.instance() or QApplication([])

import clipllm02.studio.web.host as host  # noqa: E402
from clipllm02.studio.app import StudioApp  # noqa: E402
from clipllm02.studio.web.host import WebShell  # noqa: E402


def _shell_stub():
    shell = MagicMock()
    shell._floated = False
    shell.winId.return_value = 4242
    return shell


class TestWebshellAbove(unittest.TestCase):
    def setUp(self):
        self.shell = _shell_stub()

    def test_flash_sets_above_and_arms_400ms_timer(self):
        with patch.object(host.QGuiApplication, "platformName", return_value="xcb"), \
             patch.object(host.x11_state, "set_above") as above, \
             patch.object(host.QTimer, "singleShot") as single:
            WebShell._flash_on_top(self.shell)
            above.assert_called_once_with(4242, True)
            self.assertTrue(self.shell._floated)
            self.shell._pin_timer.start.assert_called_once_with()
            # WM 异步：120ms 后补发一次幂等重申，仍指向同一窗口。
            delay, callback = single.call_args[0]
            self.assertEqual(delay, 120)
            callback()
            self.assertEqual(above.call_count, 2)
            # 已解除置顶后补发回调不得再把 ABOVE 加回去。
            self.shell._floated = False
            callback()
            self.assertEqual(above.call_count, 2)

    def test_unfloat_clears_above_and_stops_timer(self):
        self.shell._floated = True
        with patch.object(host.QGuiApplication, "platformName", return_value="xcb"), \
             patch.object(host.x11_state, "set_above") as above:
            WebShell._unfloat(self.shell)
        above.assert_called_once_with(4242, False)
        self.assertFalse(self.shell._floated)
        self.shell._pin_timer.stop.assert_called_once_with()

    def test_unfloat_is_noop_when_not_floated(self):
        with patch.object(host.QGuiApplication, "platformName", return_value="xcb"), \
             patch.object(host.x11_state, "set_above") as above:
            WebShell._unfloat(self.shell)
        above.assert_not_called()

    def test_extend_flash_restarts_timer_for_image_menu(self):
        self.shell._floated = True
        with patch.object(host.QGuiApplication, "platformName", return_value="xcb"):
            WebShell.extend_flash(self.shell, 1500)
        self.shell._pin_timer.stop.assert_called_once_with()
        self.shell._pin_timer.start.assert_called_once_with(1500)

    def test_extend_flash_ignored_when_not_floated(self):
        with patch.object(host.QGuiApplication, "platformName", return_value="xcb"):
            WebShell.extend_flash(self.shell, 1500)
        self.shell._pin_timer.start.assert_not_called()

    def test_offscreen_never_touches_x11(self):
        with patch.object(host.QGuiApplication, "platformName", return_value="offscreen"), \
             patch.object(host.x11_state, "set_above") as above:
            WebShell._flash_on_top(self.shell)
            self.shell._floated = True
            WebShell._unfloat(self.shell)
        above.assert_not_called()

    def test_hide_clears_above(self):
        self.shell._floated = True
        self.shell._unfloat = lambda: WebShell._unfloat(self.shell)
        with patch.object(host.QGuiApplication, "platformName", return_value="xcb"), \
             patch.object(host.x11_state, "set_above") as above, \
             patch.object(host.QWidget, "hideEvent"):
            WebShell.hideEvent(self.shell, MagicMock())
        above.assert_called_once_with(4242, False)


class TestRaiseEntry(unittest.TestCase):
    def test_every_raise_entry_flashes_above(self):
        stub = MagicMock()
        StudioApp._raise_webshell(stub)
        shell = stub.web_shell
        shell.follow_mouse.assert_called_once_with()
        shell.show.assert_called_once_with()
        shell.raise_.assert_called_once_with()
        shell._flash_on_top.assert_called_once_with()
        shell.suppress_demands_attention.assert_called_once_with()


class TestImageEnvelopeEntry(unittest.TestCase):
    def test_extension_lands_on_webshell_not_hidden_native_window(self):
        stub = MagicMock()
        stub.settings = {}
        stub.state = MagicMock()
        stub.state.stats = {}
        env = MagicMock()
        env.text = ""
        flow = MagicMock()
        pre = MagicMock()
        pre.allowed = True
        with patch("clipllm02.studio.app.run_flow", return_value=flow), \
             patch("clipllm02.studio.app.preflight", return_value=pre), \
             patch("clipllm02.studio.app.suggest", return_value=MagicMock()), \
             patch("clipllm02.studio.app.build_menu", return_value=MagicMock()):
            StudioApp._present_envelope(stub, env)
        stub.web_shell.extend_flash.assert_called_once_with(1500)
        stub.window.extend_flash.assert_not_called()
