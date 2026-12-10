"""多标签三项修复的失败测试（2026-12-10）：
1) 标签名用查询内容（非"查询 N"）；
2) pageReady 按会话定向：切到 A 后 B 的页面报到，只 flush B 的等待队列；
3) Ctrl+W 关当前会话（WebShell 注入 close_tab 快捷键）。
"""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import unittest

from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import QApplication

from clipllm02.studio.web.host import WebShell
from clipllm02.studio.config import DEFAULT_HOTKEYS

_APP = QApplication.instance() or QApplication([])


class TestTabLabel(unittest.TestCase):
    def test_session_label_used_in_tabbar(self):
        shell = WebShell()
        shell.set_session_label(0, "纳维-斯托克斯方程推导")
        bar = shell.tab_bar
        self.assertIn("纳维-斯托克斯", bar.tabText(0),
                      "标签要显示查询内容，不是写死的序号")
        shell.close()

    def test_tab_label_truncated(self):
        shell = WebShell()
        shell.set_session_label(0, "这是一段非常非常长的查询内容用来测试标签截断是否生效")
        label = shell.tab_bar.tabText(0)
        self.assertLessEqual(len(label), 16, "标签必须截断，不能无限长")
        self.assertTrue(label.endswith("…"), "截断的标签要以省略号结尾")
        shell.close()

    def test_new_session_default_label_still_numbered(self):
        shell = WebShell()
        sid = shell.new_session()
        self.assertTrue(shell.tab_bar.tabText(sid).startswith("查询"),
                        "没喂内容的会话仍用序号兜底")
        shell.close()


class TestPageReadyRouting(unittest.TestCase):
    def test_page_ready_flushes_target_session_not_current(self):
        """核心回归：B 的 result 报到时用户已在 A，数据必须进 B 不进 A。"""
        shell = WebShell()
        s1 = shell.new_session()          # B = s1，当前
        shell.switch_session(0)           # 用户切回 A = 0
        # 给 B 的 result 页攒一条等待数据（B 的 waiting）
        payload_b = {"page": "result", "marker": "B-result"}
        shell._sessions[s1].waiting.setdefault("result", []).append(payload_b)
        a_before = list(shell._sessions[0].waiting.get("result", []))
        # B 的页面报到（带 sid=s1）
        shell._on_page_ready("result", session_id=s1)
        # B 的队列被取走
        self.assertNotIn(payload_b, shell._sessions[s1].waiting.get("result", []),
                         "B 报到后应 flush B 自己的等待队列")
        # A 的队列不能被误动
        self.assertEqual(list(shell._sessions[0].waiting.get("result", [])), a_before,
                         "绝不能把 B 的数据 flush 到当前会话 A")
        # 当前会话仍是 A（不打断视线）
        self.assertEqual(shell.current_session_id, 0,
                         "报到回填后用户当前看的标签不能变")
        shell.close()

    def test_page_ready_signal_carries_session_id(self):
        """真实信号路径：B 的 bridge 发 pageReady，必须定向到 B。"""
        shell = WebShell()
        s1 = shell.new_session()
        shell.switch_session(0)  # 当前切回 A
        payload_b = {"page": "detect", "marker": "signal-B"}
        shell._sessions[s1].waiting.setdefault("detect", []).append(payload_b)
        # 直接让 B 的 bridge 发信号（真实链路）
        shell._sessions[s1].bridge.hostReady("detect")
        self.assertNotIn(payload_b, shell._sessions[s1].waiting.get("detect", []),
                         "bridge 信号必须由 B 会话的槽接收并 flush B 队列")
        self.assertEqual(shell.current_session_id, 0)
        shell.close()

    def test_page_ready_without_sid_uses_current(self):
        """兼容旧调用：不带 sid 时仍作用于当前会话（老测试/启动时报到）。"""
        shell = WebShell()
        p = {"page": "detect", "marker": "cur"}
        shell._waiting.setdefault("detect", []).append(p)
        shell._on_page_ready("detect")
        self.assertNotIn(p, shell._waiting.get("detect", []))
        shell.close()


class TestCloseTabShortcut(unittest.TestCase):
    def test_close_tab_key_closes_current_session(self):
        shell = WebShell()
        sid = shell.new_session()
        self.assertEqual(shell.session_count, 2)
        self.assertFalse(shell.close_tab_key.key().isEmpty(),
                         "必须注入 close_tab 快捷键")
        # 直接触发槽（QShortcut.activated 的信号在无焦点测试里不保证发出）
        shell._on_close_tab_key()
        self.assertEqual(shell.session_count, 1, "Ctrl+W 应关掉当前会话")
        shell.close()

    def test_close_tab_default_is_ctrl_w(self):
        self.assertEqual(DEFAULT_HOTKEYS.get("close_tab"), "Ctrl+W")


if __name__ == "__main__":
    unittest.main()
