"""票 A-5：开新标签/换页不得同步嵌套等待 loadFinished（卡顿根因）。

真机 xcb 下 _load 的 QEventLoop 同步等待会因页面报到触发建/关会话、
view 被 deleteLater 后 loadFinished 永不返回，干等 20s 超时——表现为
"点 + 开新标签卡很久、当前页滚轮失效"。页面就绪本就有 pageReady →
_on_page_ready → _waiting 队列的异步处理，同步等待是多余的历史包袱。

约定：
- new_session / set_page 走 _load_async（fire-and-forget），不开 QEventLoop。
- RenderContainer 仍需同步 _load（构造完立即 render/js/capture DOM）。
- 换页后页面未报到时数据入 _waiting 队列，报到后 flush，不丢。
"""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import unittest
from unittest.mock import patch

from PySide6.QtWidgets import QApplication

import clipllm02.studio.web.host as host
from clipllm02.studio.web.host import RenderContainer, WebShell

_APP = QApplication.instance() or QApplication([])


class TestNoSyncWaitOnSessionOps(unittest.TestCase):
    def test_new_session_does_not_call_sync_load(self):
        shell = WebShell()
        try:
            with patch.object(host, "_load",
                              side_effect=AssertionError("开新标签不得同步嵌套等待")):
                shell.new_session()
        finally:
            shell.close()

    def test_set_page_does_not_call_sync_load(self):
        shell = WebShell()
        try:
            with patch.object(host, "_load",
                              side_effect=AssertionError("换页不得同步嵌套等待")):
                shell.set_page("result")
        finally:
            shell.close()

    def test_render_container_still_uses_sync_load(self):
        """RenderContainer 构造后立即 render/js，仍需同步等到加载完成。"""
        with patch.object(host, "_load") as sync:
            container = RenderContainer()
        sync.assert_called_once()
        container.close()


class _FakePage:
    def __init__(self):
        self.calls = []

    def runJavaScript(self, expr, *args):
        self.calls.append((expr, args))


class _FakeView:
    def __init__(self):
        self._page = _FakePage()

    def page(self):
        return self._page


class _FakeBridge:
    def __init__(self, ready=False):
        self._ready = ready
        self.resets = []
        self.feeds = []

    def is_ready(self, page):
        return self._ready

    def reset_page(self, page):
        self.resets.append(page)

    def feed(self, payload):
        self.feeds.append(payload)


class TestAsyncLoadKeepsData(unittest.TestCase):
    def test_page_change_queues_feed_until_page_ready(self):
        """异步加载下换页数据先入队，报到后 flush，不丢。"""
        shell = WebShell.__new__(WebShell)
        shell._page_name = "detect"
        shell.bridge = _FakeBridge(ready=False)
        shell.view = _FakeView()
        shell.on_page_change = None
        with patch.object(host, "_load_async"), patch.object(host, "_load"):
            shell.set_page("result")
        self.assertEqual(shell.bridge.resets, ["result"])
        shell.feed({"page": "result", "raw_text": "等报到"})
        self.assertEqual(shell.bridge.feeds, [], "未报到不得直接投递")
        self.assertEqual(len(shell._waiting["result"]), 1, "数据要入队等 flush")
        # 模拟页面报到 → 队列 flush
        shell.bridge._ready = True
        shell._on_page_ready("result")
        self.assertEqual(len(shell.bridge.feeds), 1)
        self.assertEqual(shell.bridge.feeds[0]["raw_text"], "等报到")


if __name__ == "__main__":
    unittest.main()
