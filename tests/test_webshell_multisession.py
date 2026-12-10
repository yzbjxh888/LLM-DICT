"""票 A 第一票（承载层）失败测试：WebShell 多会话容器。

约定（用真实对象、offscreen）：
- WebShell 默认只有一个会话，self.view/self.bridge 指向当前会话（零改动兼容）。
- new_session() 新建一个独立会话（独立 view/bridge/QWebChannel/page 状态）。
- 切回旧会话后，它的 view/bridge/_page_name 还是离开时的那份（DOM 由 QWebEngine 保留）。
- close_session() 关闭指定会话；关到剩一个时不允许再关（守住单会话基线）。
"""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import unittest

from PySide6.QtWidgets import QApplication

from clipllm02.studio.web.host import WebShell

_APP = QApplication.instance() or QApplication([])


class TestWebShellMultiSession(unittest.TestCase):
    def test_default_single_session_and_aliases(self):
        shell = WebShell()
        self.assertEqual(shell.session_count, 1)
        self.assertIs(shell.view, shell.current_session.view)
        self.assertIs(shell.bridge, shell.current_session.bridge)
        self.assertEqual(shell.current_page, "detect")
        shell.close()

    def test_new_session_creates_independent_view_and_bridge(self):
        shell = WebShell()
        v0, b0 = shell.view, shell.bridge
        sid = shell.new_session()
        self.assertEqual(shell.session_count, 2)
        self.assertIsNot(shell.view, v0, "新会话必须有独立 view")
        self.assertIsNot(shell.bridge, b0, "新会话必须有独立 bridge")
        self.assertNotEqual(shell.current_session_id, sid - 1)
        shell.close()

    def test_switch_preserves_old_session_state(self):
        shell = WebShell()
        old_view, old_bridge = shell.view, shell.bridge
        shell._page_name = "result"  # 让旧会话停在 result 页
        s1 = shell.new_session()
        self.assertEqual(shell.current_page, "detect", "新会话从 detect 开始")
        shell._page_name = "settings"
        # 切回旧会话
        shell.switch_session(s1 - 1)
        self.assertIs(shell.view, old_view)
        self.assertIs(shell.bridge, old_bridge)
        self.assertEqual(shell.current_page, "result", "旧会话页面状态保留")
        shell.close()

    def test_close_session_keeps_at_least_one(self):
        shell = WebShell()
        s1 = shell.new_session()
        self.assertTrue(shell.close_session(s1))
        self.assertEqual(shell.session_count, 1)
        self.assertFalse(shell.close_session(s0 := 0), "最后一个会话不允许关闭")
        self.assertEqual(shell.session_count, 1)
        shell.close()


class TestWebShellTabBar(unittest.TestCase):
    """票 A-4：可见标签栏 + 新标签真正开会话（甲方案）。"""

    def test_tabbar_hidden_but_synced(self):
        """甲方案：Qt 标签栏隐藏（网页自绘标签行），但状态逻辑全保留。"""
        shell = WebShell()
        shell.show()
        bar = shell.tab_bar
        self.assertIsNotNone(bar, "QTabBar 对象保留（测试/快捷键访问器用）")
        self.assertFalse(bar.isVisible(), "甲方案：Qt 标签栏隐藏，网页画标签行")
        self.assertEqual(bar.count(), 1, "初始一个会话一个标签")
        s1 = shell.new_session()
        self.assertEqual(bar.count(), 2, "新会话要同步加标签")
        bar.setCurrentIndex(0)
        self.assertEqual(shell.current_session_id, 0, "点标签要切到对应会话")
        shell.close_session(s1)
        self.assertEqual(bar.count(), 1, "关会话要同步删标签")
        shell.close()

    def test_new_tab_request_opens_session_with_text(self):
        from clipllm02.studio.web.chain import WebChain
        from clipllm02.settings import load_defaults
        chain = WebChain(settings=load_defaults(), with_shell=True)
        chain.feed_clipboard("原始文档")
        n0 = chain.shell.session_count
        chain.bridge.requestNewTab("看不懂的片段")
        self.assertEqual(chain.shell.session_count, n0 + 1,
                         "＋新标签必须开一个真正的新会话")
        self.assertEqual(chain.last_content, "看不懂的片段",
                         "新会话要装入选中文字")
        chain.shell.close()


class TestWebShellStartupTiming(unittest.TestCase):
    """真机启动时序：pageReady 可能在首个会话构造完成前报到。

    offscreen 下 JS 报到晚于构造，掩盖了这个 bug；xcb 真机里 _load 的嵌套
    事件循环期间页面就报到，若 _active_id 尚未赋值就会 AttributeError。
    """

    def test_active_id_ready_and_page_ready_safe_during_first_load(self):
        import clipllm02.studio.web.host as host_mod
        orig = host_mod._load_async
        observed = {}

        def spy(view, url):
            shell = view
            while shell is not None and not isinstance(shell, host_mod.WebShell):
                shell = shell.parent()
            if shell is None:
                observed["in_sessions"] = False
                observed["ready_ok"] = False
                observed["err"] = "NO_SHELL"
                return orig(view, url)
            active = getattr(shell, "_active_id", "MISSING")
            observed["active"] = active
            observed["in_sessions"] = bool(active in getattr(shell, "_sessions", {}))
            # 模拟 JS 在 load 期间报到（真机时序）：异步加载下 pageReady
            # 走信号，这里直接调以验证 _active_id 已就绪、报到不抛异常。
            try:
                shell._on_page_ready("detect")
                observed["ready_ok"] = True
            except Exception as exc:  # noqa: BLE001 - 探针要记录任何异常
                observed["ready_ok"] = False
                observed["err"] = repr(exc)
            return orig(view, url)

        host_mod._load_async = spy
        try:
            shell = WebShell()
            self.assertTrue(
                observed["in_sessions"],
                "首个会话 load 期间 _active_id 就应指向有效会话，"
                f"实际={observed.get('active')}")
            self.assertTrue(
                observed["ready_ok"],
                f"load 期间 pageReady 不应抛异常: {observed.get('err')}")
            shell.close()
        finally:
            host_mod._load_async = orig


if __name__ == "__main__":
    unittest.main()
