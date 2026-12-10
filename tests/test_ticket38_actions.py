"""票 38 闸门①续：初判页动作接 app.py 既有入口 + 自定义指令挂原文。

不新增后端：放大镜->on_query_submitted、地球->on_search、加号->on_new_tab
都是 app.py 已有方法；底部描述走票 32 通用组装，custom_instruction
挂在原文上、不覆盖查询对象。
"""
import os
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication  # noqa: E402

_APP = QApplication.instance() or QApplication([])

from clipllm02.settings import load_defaults  # noqa: E402
from clipllm02.studio.app import StudioApp  # noqa: E402
from clipllm02.studio.web.chain import WebChain  # noqa: E402


class TestIconActionsReachExistingEntries(unittest.TestCase):
    def test_three_icons_call_existing_app_entries(self):
        app = StudioApp(load_defaults())
        try:
            with patch.object(app, "on_query_submitted") as search, \
                    patch.object(app, "on_search") as web:
                app.start()
                bridge = app.web_chain.bridge
                n0 = app.web_chain.shell.session_count
                bridge.searchRequested.emit("profile")
                bridge.webSearchRequested.emit("google", "profile")
                # 票 A-4：加号语义从「开原生隐藏 tab」改为「开可见新会话」，
                # 由 WebChain 统一接线，不再经过 app.on_new_tab。
                bridge.newTabRequested.emit("profile")
                search.assert_called_once_with("profile")
                web.assert_called_once_with("google", "profile")
                self.assertEqual(app.web_chain.shell.session_count, n0 + 1,
                                 "加号必须开一个真正的新会话")
                self.assertEqual(app.web_chain.last_content, "profile",
                                 "新会话装入加号携带的文字")
        finally:
            app.shutdown()


class TestCustomInstructionAttachesToRawText(unittest.TestCase):
    def test_custom_instruction_keeps_original_content(self):
        chain = WebChain(settings=load_defaults())
        chain.feed_clipboard("原始查询对象 profile")
        with patch.object(chain, "_request", return_value={"path": "preview"}) as req:
            chain._on_custom("请用简单中文解释")
        composed = req.call_args.kwargs["composed"]
        self.assertIn("原始查询对象 profile", composed.prompt,
                      "原文必须仍在请求里，不能被自定义描述覆盖")
        self.assertIn("请用简单中文解释", composed.prompt,
                      "自定义描述必须作为 custom_instruction 挂上")
        self.assertEqual(chain.events[-1]["record"]["query_type"], "freeform")


if __name__ == "__main__":
    unittest.main()
