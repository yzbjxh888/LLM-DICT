"""票 37 闸门 C：真请求必须离开界面线程，结果必须回到界面线程。

票 35 接的真链路 web/chain.py:276 是同步 gw.explain()，一发请求整个
界面线程卡住。本闸门用阻塞式假网关观测：调用是否立刻返回、请求跑在
哪个线程、结果回填跑在哪个线程、期间界面事件循环是否还能转。
全程假响应，0 网络。
"""
import os
import socket
import threading
import time
import unittest
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts, True)
_APP = QApplication.instance() or QApplication([])

from clipllm02 import load_defaults  # noqa: E402
from clipllm02.desktop.gateway import GatewayResult  # noqa: E402
from clipllm02.studio.web.chain import WebChain  # noqa: E402

RAW = "票37异步请求测试原文"


class BlockingGateway:
    """explain 阻塞在 gate 上，记录真正执行请求的线程。"""

    def __init__(self, gate):
        self.gate = gate
        self.config = SimpleNamespace(enabled=True)
        self.call_threads = []

    def explain(self, prompt, content, **kwargs):
        self.call_threads.append(threading.get_ident())
        self.gate.wait(5)
        return GatewayResult(
            html="<p>STALE</p>", ok=True,
            raw='{"title": "票37回填", "body": "字段描述"}')


class TestAsyncRequest(unittest.TestCase):
    def setUp(self):
        self.main_ident = threading.get_ident()
        self.gate = threading.Event()
        self.gw = BlockingGateway(self.gate)
        self.chain = WebChain(settings=load_defaults(), gateway=self.gw)

    def tearDown(self):
        self.gate.set()

    def _pump_until_result(self, timeout=3.0):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            QApplication.processEvents()
            if any(e.get("type") == "result" for e in self.chain.events):
                return True
            time.sleep(0.01)
        return False

    def test_submit_returns_immediately_while_request_blocks(self):
        started = time.monotonic()
        self.chain.submit_intent("zh.legacy", content=RAW)
        elapsed = time.monotonic() - started
        self.assertLess(elapsed, 1.0,
                        "发请求必须立刻返回，不能把界面线程堵在 explain 上")
        self.gate.set()
        self.assertTrue(self._pump_until_result())

    def test_gateway_call_runs_off_gui_thread(self):
        self.chain.submit_intent("zh.legacy", content=RAW)
        self.gate.set()
        self.assertTrue(self._pump_until_result())
        self.assertEqual(len(self.gw.call_threads), 1)
        self.assertNotEqual(self.gw.call_threads[0], self.main_ident,
                            "模型请求必须在工作线程，不能在界面线程")

    def test_result_is_delivered_on_gui_thread(self):
        delivered = []
        original = self.chain._dispatcher._deliver

        def spy(box):
            delivered.append(threading.get_ident())
            return original(box)

        self.chain._dispatcher._deliver = spy
        try:
            self.chain.submit_intent("zh.legacy", content=RAW)
            self.gate.set()
            self.assertTrue(self._pump_until_result())
            self.assertEqual(delivered, [self.main_ident],
                             "UI 回填必须切回界面线程")
        finally:
            self.chain._dispatcher._deliver = original

    def test_event_loop_keeps_spinning_while_request_in_flight(self):
        ticks = []
        timer_cb = lambda: ticks.append("tick")
        from PySide6.QtCore import QTimer
        timer = QTimer()
        timer.timeout.connect(timer_cb)
        timer.start(10)
        try:
            self.chain.submit_intent("zh.legacy", content=RAW)
            deadline = time.monotonic() + 0.4
            while time.monotonic() < deadline:
                QApplication.processEvents()
                time.sleep(0.01)
            self.assertGreater(len(ticks), 0,
                               "请求未返回时界面事件循环必须还能转")
            self.assertFalse(
                any(e.get("type") == "result" for e in self.chain.events),
                "本条必须在请求仍在途时计时，不能等请求完了再数 tick")
        finally:
            timer.stop()
            self.gate.set()
            self._pump_until_result()

    def test_no_network_with_fake_response(self):
        original_socket = socket.socket

        def blocked(*args, **kwargs):
            raise AssertionError("假响应路径不允许任何网络调用")

        socket.socket = blocked
        try:
            self.chain.submit_intent("zh.legacy", content=RAW)
            self.gate.set()
            self.assertTrue(self._pump_until_result())
        finally:
            socket.socket = original_socket

    def test_preview_path_stays_synchronous(self):
        # 绿-at-RED：无 Key 的本地预览不是网络请求，保持原同步语义。
        chain = WebChain(settings=load_defaults(), gateway=None)
        rec = chain.submit_intent("zh.legacy", content=RAW)
        self.assertEqual(rec["request"].get("path"), "preview")


if __name__ == "__main__":
    unittest.main()
