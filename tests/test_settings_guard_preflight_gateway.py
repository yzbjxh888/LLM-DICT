"""票 46：设置页被复制打断、硬拦截失效、模型配置不生效三合一。

A 方案：设置页开着时复制不动设置、不记录、不消耗决策模型 token（对应
原生设置是独立窗口）。HTML 请求路径接回 preflight：BLOCK 不发请求、不弹
结果页。设置保存后重建 gateway，端点/Key/模型名立即生效。
"""
from __future__ import annotations

import os
import unittest
from types import MethodType, SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

_APP = QApplication.instance() or QApplication([])

from clipllm02.desktop.gateway import GatewayConfig, GatewayResult  # noqa: E402
from clipllm02.studio.app import StudioApp  # noqa: E402
from clipllm02.studio.web.chain import WebChain  # noqa: E402

RAW = '{"title":"结果","answer":"答案","sections":[]}'


def pump(ms=120):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


class FakeGateway:
    def __init__(self):
        self.config = GatewayConfig(api_url="http://fake", api_key="k", model="m")
        self.calls = []

    def explain(self, prompt, content, **kwargs):
        self.calls.append({"prompt": prompt, "content": content, "kwargs": kwargs})
        return GatewayResult(html="", ok=True, raw=RAW)


class FakeShell:
    def __init__(self, page="detect"):
        self._page = page
        self.pages = []
        self.fed = []

    @property
    def current_page(self):
        return self._page

    def set_page(self, name):
        if name != self._page:
            self.pages.append(name)
            self._page = name

    def hide(self):
        self.hidden = True

    def feed(self, payload):
        self.fed.append(payload)


class TestSettingsGuard(unittest.TestCase):
    def test_chain_skips_feed_when_settings_open(self):
        """设置页开着 → chain 不切页、不记录原文。"""
        chain = WebChain(gateway=FakeGateway())
        chain._shell = FakeShell("settings")
        self.assertIsNone(chain.feed_clipboard("功能"))
        types = [e.get("type") for e in chain.events]
        self.assertEqual(types[-1], "feed_skipped")
        self.assertEqual(chain.last_content, "")
        self.assertEqual(chain._shell.pages, [])

    def test_chain_feeds_when_not_settings(self):
        """非设置页 → 正常喂初判页，不误伤。"""
        chain = WebChain(gateway=FakeGateway())
        chain._shell = FakeShell("result")
        payload = chain.feed_clipboard("功能")
        self.assertEqual(payload.get("page"), "detect")
        self.assertEqual(chain.last_content, "功能")
        self.assertEqual(chain._shell.pages[-1], "detect")

    def test_app_text_copy_skipped_when_settings_open(self):
        """app 层也不跑 process_text，否则窗口仍会被 raise。"""
        called = []
        stub = SimpleNamespace(_alive=True, _paused=False,
                               web_shell=FakeShell("settings"),
                               process_text=lambda *a, **k: called.append(a))
        stub._settings_page_open = MethodType(StudioApp._settings_page_open, stub)
        StudioApp._on_clipboard_text(stub, "功能")
        self.assertEqual(called, [])

    def test_app_text_copy_runs_when_detect_open(self):
        called = []
        stub = SimpleNamespace(_alive=True, _paused=False,
                               web_shell=FakeShell("detect"),
                               process_text=lambda *a, **k: called.append(a))
        stub._settings_page_open = MethodType(StudioApp._settings_page_open, stub)
        StudioApp._on_clipboard_text(stub, "功能")
        self.assertEqual(len(called), 1)

    def test_blocked_copy_not_fed_to_webshell(self):
        """硬拦截/去重返回 None 时不能再喂初判页，否则拦截形同虚设。"""
        chain = WebChain(gateway=FakeGateway())
        chain._shell = FakeShell("detect")
        stub = SimpleNamespace(_alive=True, _paused=False,
                               web_shell=chain._shell, web_chain=chain,
                               process_text=lambda *a, **k: None)
        stub._settings_page_open = MethodType(StudioApp._settings_page_open, stub)
        StudioApp._on_clipboard_text(stub, "https://example.com")
        types = [e.get("type") for e in chain.events]
        self.assertNotIn("feed", types, "被拦截内容仍喂给了初判页")
        self.assertEqual(chain._shell.pages, [])

    def test_allowed_copy_still_fed_to_webshell(self):
        """未拦截（返回二元组）仍喂初判页，不误伤正常查询。"""
        chain = WebChain(gateway=FakeGateway())
        chain._shell = FakeShell("detect")
        stub = SimpleNamespace(_alive=True, _paused=False,
                               web_shell=chain._shell, web_chain=chain,
                               process_text=lambda *a, **k: (None, None))
        stub._settings_page_open = MethodType(StudioApp._settings_page_open, stub)
        StudioApp._on_clipboard_text(stub, "高斯积分")
        types = [e.get("type") for e in chain.events]
        self.assertIn("feed", types)
        self.assertEqual(chain.last_content, "高斯积分")

    def test_app_image_copy_skipped_when_settings_open(self):
        called = []
        stub = SimpleNamespace(_alive=True, _paused=False,
                               web_shell=FakeShell("settings"),
                               on_vision=lambda *a, **k: called.append(a))
        stub._settings_page_open = MethodType(StudioApp._settings_page_open, stub)
        StudioApp._on_clipboard_image(stub)
        self.assertEqual(called, [])


class TestPreflightInRequest(unittest.TestCase):
    def test_block_rule_stops_request(self):
        """用户自定义 BLOCK 正则命中 → 不发请求、不弹结果页。"""
        chain = WebChain(gateway=FakeGateway())
        chain.feed_clipboard("功能")
        chain.settings.policy.setdefault("rules", {})["ticket46_block"] = {
            "enabled": True, "level": "BLOCK", "detector": "regex",
            "pattern": "功能", "description": "票46 硬拦截",
        }
        rec = chain.submit_intent("general.freeform", content="功能")
        pump()
        self.assertEqual(len(chain.gateway.calls), 0)
        types = [e.get("type") for e in chain.events]
        self.assertIn("blocked", types)
        self.assertNotIn("result", types)
        self.assertEqual(rec.get("request", {}).get("path"), "blocked")

    def test_allow_rule_still_requests(self):
        """无拦截规则时正常发请求，不误伤。"""
        chain = WebChain(gateway=FakeGateway())
        chain.feed_clipboard("功能")
        chain.submit_intent("general.freeform", content="功能")
        pump()
        self.assertEqual(len(chain.gateway.calls), 1)


class TestGatewayRebuild(unittest.TestCase):
    def test_save_rebuilds_gateway(self):
        chain = WebChain(gateway=FakeGateway())
        calls = []
        chain._rebuild_gateway = lambda: calls.append(1)
        chain._on_settings_save()
        self.assertEqual(calls, [1])

    def test_rebuild_uses_current_settings(self):
        chain = WebChain(gateway=FakeGateway())
        old = chain.gateway
        chain._rebuild_gateway()
        self.assertIsNot(chain.gateway, old)
        expect = GatewayConfig.for_desktop(chain.settings)
        self.assertEqual(chain.gateway.config.api_url, expect.api_url)
        self.assertEqual(chain.gateway.config.model, expect.model)


class TestConfirmClosesBackToDetect(unittest.TestCase):
    """票 47：确认按钮关闭设置页时必须切回 detect。

    否则 current_page 永远卡在 settings，票 46 的 A 方案守卫会把此后
    每一次复制都吞掉——用户看到的就是"确认设置后复制不再弹初判"。
    """

    def _chain(self):
        chain = WebChain(gateway=FakeGateway())
        chain._shell = FakeShell("settings")
        chain._on_settings_save = lambda: None  # 不落盘，隔离副作用
        return chain, chain._shell

    def test_confirm_switches_back_to_detect(self):
        chain, shell = self._chain()
        chain._on_settings_confirm()
        self.assertEqual(shell.current_page, "detect")
        self.assertIn("detect", shell.pages)

    def test_copy_works_after_confirm(self):
        chain, shell = self._chain()
        chain._on_settings_confirm()
        payload = chain.feed_clipboard("功能")
        self.assertEqual(payload.get("page"), "detect")
        self.assertEqual(chain.last_content, "功能")
        types = [e.get("type") for e in chain.events]
        self.assertIn("feed", types)
        self.assertNotIn("feed_skipped", types)

    def test_failed_save_keeps_settings_page(self):
        chain, shell = self._chain()
        chain._on_settings_save = lambda: setattr(chain, "settings_error", "bad")
        chain._on_settings_confirm()
        self.assertEqual(shell.current_page, "settings")


if __name__ == "__main__":
    unittest.main()
