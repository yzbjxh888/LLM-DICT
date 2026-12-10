"""甲方案第一票（bridge + Qt 层）：网页自画标签行。

隐藏 Qt 的 QTabBar，改由网页顶栏画标签行，输入框与标签红叉同处一行。
- bridge 新增网页→Qt 的切/关标签信号
- WebShell 隐藏 QTabBar 但保留全部切换/关闭/快捷键逻辑
- 每次 feed 注入 tabs 列表，网页据此渲染标签行
- chain 把切/关信号接到会话的 switch/close
"""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import unittest
from unittest.mock import patch

from PySide6.QtWidgets import QApplication

from clipllm02.studio.web.host import WebShell
from clipllm02.studio.web.bridge import PageBridge
from clipllm02.studio.web.chain import WebChain
from clipllm02.settings import load_defaults

_APP = QApplication.instance() or QApplication([])


class TestBridgeTabSignals(unittest.TestCase):
    def test_bridge_has_tab_switch_and_close(self):
        b = PageBridge()
        self.assertTrue(hasattr(b, "switchTabRequested"),
                        "bridge 必须有网页→Qt 的切标签信号")
        self.assertTrue(hasattr(b, "closeTabRequested"),
                        "bridge 必须有网页→Qt 的关标签信号")
        self.assertTrue(hasattr(b, "switchTab"), "必须有切标签槽")
        self.assertTrue(hasattr(b, "closeTab"), "必须有关标签槽")

    def test_slots_emit_signals(self):
        b = PageBridge()
        switched, closed = [], []
        b.switchTabRequested.connect(lambda i: switched.append(i))
        b.closeTabRequested.connect(lambda i: closed.append(i))
        b.switchTab(3)
        b.closeTab(3)
        self.assertEqual(switched, [3])
        self.assertEqual(closed, [3])


class TestQtTabBarHidden(unittest.TestCase):
    def test_qt_tabbar_hidden_but_logic_kept(self):
        shell = WebShell()
        shell.show()
        bar = shell.tab_bar
        self.assertFalse(bar.isVisible(),
                         "Qt 标签栏应隐藏，改由网页顶栏画标签行")
        # 切换/关闭/命名逻辑必须全部保留
        shell.set_session_label(0, "高斯积分")
        s1 = shell.new_session()
        self.assertEqual(shell.session_count, 2)
        shell.switch_session(0)
        self.assertEqual(shell.current_session_id, 0)
        self.assertTrue(shell.close_session(s1))
        self.assertEqual(shell.session_count, 1)
        shell.close()


class TestTabsInPayload(unittest.TestCase):
    def test_deliver_injects_tabs(self):
        shell = WebShell()
        with patch.object(shell.bridge, "feed") as mf:
            shell._deliver({"page": "detect", "raw_text": "x"})
            self.assertTrue(mf.called, "feed 必须到达 bridge")
            payload = mf.call_args[0][0]
        self.assertIn("tabs", payload, "每次 feed 都要带标签列表")
        self.assertEqual(len(payload["tabs"]), 1)
        t = payload["tabs"][0]
        self.assertIn("id", t)
        self.assertIn("label", t)
        self.assertIn("active", t)
        self.assertTrue(t["active"], "唯一会话应为激活态")

    def test_tabs_follow_sessions(self):
        shell = WebShell()
        s1 = shell.new_session()
        shell.set_session_label(0, "A会话")
        shell.set_session_label(s1, "B会话")
        with patch.object(shell.bridge, "feed") as mf:
            shell._deliver({"page": "detect"})
            payload = mf.call_args[0][0]
        labels = {t["label"] for t in payload["tabs"]}
        self.assertEqual(labels, {"A会话", "B会话"})
        actives = [t for t in payload["tabs"] if t["active"]]
        self.assertEqual(len(actives), 1, "恰好一个激活标签")


class TestChainWiresTabSignals(unittest.TestCase):
    def test_switch_and_close_wired_to_shell(self):
        chain = WebChain(settings=load_defaults(), with_shell=True)
        shell = chain.shell
        s1 = shell.new_session()
        # B 会话的 bridge 发切标签信号 → 应切到 B
        shell._sessions[s1].bridge.switchTab(s1)
        self.assertEqual(shell.current_session_id, s1,
                         "网页切标签要切到对应会话")
        # 当前在 B，发关标签信号 → 关掉 B
        shell._sessions[s1].bridge.closeTab(s1)
        self.assertEqual(shell.session_count, 1)
        shell.close()


if __name__ == "__main__":
    unittest.main()
