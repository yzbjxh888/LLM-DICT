"""票 A 第二票（会话状态隔离）：WebChain 按标签隔离可变状态 + 新 bridge 接线。

约定：
- 每个会话有独立的 last_content/_chat_history/_last_fields_html 等状态。
- shell.new_session() 新建的 bridge 必须已接上 chain 的信号槽：点击新会话的
  submitIntent 能触发 chain 的事件台账（证明不是哑 bridge）。
- 切换会话后各自状态保留、互不污染。
"""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import unittest

from PySide6.QtWidgets import QApplication

from clipllm02.studio.web.chain import WebChain, _SessionState

_APP = QApplication.instance() or QApplication([])


class _FakeGW:
    """零网络：explain 返回可解析的最小结构。"""
    def __init__(self):
        self.calls = []

    def explain(self, prompt, content, **kwargs):
        self.calls.append((prompt, content))
        return {"content": '{"title":"t","answer":"a"}', "ok": True,
                "raw": '{"title":"t","answer":"a"}', "finish_reason": "stop"}


class TestWebChainSessionState(unittest.TestCase):
    def _mk(self):
        gw = _FakeGW()
        ch = WebChain(with_shell=True, gateway=gw)
        return ch, gw

    def test_states_are_independent_per_session(self):
        ch, _ = self._mk()
        ch.last_content = "会话零"
        ch._chat_history = [{"role": "user", "content": "零"}]
        s1 = ch.shell.new_session()
        self.assertEqual(ch.last_content, "", "新会话状态必须是干净的")
        self.assertEqual(ch._chat_history, [])
        ch.last_content = "会话一"
        self.assertEqual(ch.last_content, "会话一")
        # 切回会话 0，原状态保留
        ch.shell.switch_session(0)
        self.assertEqual(ch.last_content, "会话零")
        self.assertEqual(ch._chat_history, [{"role": "user", "content": "零"}])
        ch.shell.close()

    def test_new_session_bridge_is_wired(self):
        ch, _ = self._mk()
        s1 = ch.shell.new_session()
        new_bridge = ch.shell.current_session.bridge
        n_before = len(ch.events)
        new_bridge.submitIntent("general.freeform")
        n_after = len(ch.events)
        self.assertGreater(n_after, n_before,
                           "新会话的 bridge 必须已接 chain 槽，submitIntent 要产生事件")
        ch.shell.close()

    def test_bridge_property_follows_active_session(self):
        ch, _ = self._mk()
        b0 = ch.bridge
        ch.shell.new_session()
        self.assertIsNot(ch.bridge, b0, "bridge 属性必须指向当前会话")
        ch.shell.switch_session(0)
        self.assertIs(ch.bridge, b0)
        ch.shell.close()

    def test_session_state_defaults_fresh(self):
        st = _SessionState()
        self.assertEqual(st.last_content, "")
        self.assertEqual(st._chat_history, [])
        self.assertIsNone(st.last_result)


if __name__ == "__main__":
    unittest.main()
