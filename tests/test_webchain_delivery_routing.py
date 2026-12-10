"""票 A 第三票（回填定向）：请求结果必须回填到发起会话，不串台。

约定：
- _request 产生的 box 携带发起会话 id（session_id），切走会话后结果仍落到发起者。
- _deliver(box) 用 box 的 session_id 定向状态写入与页面注入，用完恢复用户
  当前正在看的会话（不打断视线）。
- 两个会话各自 last_result 互不污染。
"""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import unittest

from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QEventLoop, QTimer

from clipllm02.studio.web.chain import WebChain

_APP = QApplication.instance() or QApplication([])

_RAW = '{"title":"t","answer":"a"}'


class _Result:
    ok = True
    raw = _RAW
    error = ""
    html = ""


class _Config:
    enabled = True


class _GW:
    def __init__(self):
        self.config = _Config()
        self.calls = []

    def explain(self, *args, **kwargs):
        self.calls.append((args, kwargs))
        return _Result()


def _pump(ms=300):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


class TestWebChainDeliveryRouting(unittest.TestCase):
    def _mk(self):
        gw = _GW()
        ch = WebChain(with_shell=True, gateway=gw)
        # 隔离磁盘副作用：本票只关心状态定向，不关心知识库落盘。
        ch._save_library = lambda *a, **k: None
        return ch

    def _capture_box(self, ch, content="查询甲"):
        """发起一次请求，抓 _deliver 实际收到的 box（dispatcher 已接好）。"""
        seen = []
        ch._dispatcher.finished.connect(lambda box: seen.append(box))
        ch.last_content = content
        ch._request(intent_id="general.freeform", content=content)
        _pump()
        self.assertTrue(seen, "请求应产生一次回填 box")
        return seen[0]

    def test_box_carries_origin_session_id(self):
        ch = self._mk()
        box = self._capture_box(ch)
        self.assertIn("session_id", box, "发起请求时 box 必须携带发起会话 id")
        self.assertEqual(box["session_id"], 0)
        ch.shell.close()

    def test_deliver_targets_origin_session_not_current(self):
        ch = self._mk()
        box = self._capture_box(ch)
        # 用户切到会话 1，此时会话 0 的结果才回填
        ch.shell.new_session()
        self.assertEqual(ch.shell.current_session_id, 1)
        ch._deliver(box)
        self.assertIsNotNone(ch._states[0].last_result,
                             "结果应落到发起会话 0")
        self.assertIsNone(ch._states[1].last_result,
                          "当前会话 1 不应被发起会话的结果污染")
        ch.shell.close()

    def test_deliver_restores_users_current_session(self):
        ch = self._mk()
        box = self._capture_box(ch)
        ch.shell.new_session()
        before = ch.shell.current_session_id
        ch._deliver(box)
        self.assertEqual(ch.shell.current_session_id, before,
                         "回填后必须恢复到用户正在看的会话，不打断视线")
        ch.shell.close()


if __name__ == "__main__":
    unittest.main()
