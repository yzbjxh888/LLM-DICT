"""票 35 闸门 C：HTML 回传接到 app.py 启动后的真网关链路（假响应注入）。

证明点是"studio.web_chain 由 StudioApp.start() 创建"，探针自己 new 的
WebChain 不算；Key 全程只断言布尔，不打印任何值。
"""
import json
import os
import time
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts, True)
_APP = QApplication.instance() or QApplication([])

from clipllm02 import load_defaults  # noqa: E402
from clipllm02.desktop.gateway import Gateway, GatewayConfig, GatewayResult  # noqa: E402
from clipllm02.studio.app import StudioApp  # noqa: E402

RAW_TEXT = "票35 真链路输入：量子退相干"
STRUCTURED = {
    "title": "票35真链路标题",
    "type": {"kind": "分治", "parts": ["选主元", "分区"]},
    "code": "def quick_sort(a):\n    return a",
    "note_html": "<b>票35自带片段</b>",
}
FIXED = {
    "query_type": "render.interactive",
    "code": "Plotly.newPlot('plotly-div', [{x:[1],y:[2]}], {});",
}


class _AppChain(unittest.TestCase):
    def setUp(self):
        self.studio = StudioApp(load_defaults())
        # for_desktop() 在配置为空时会回退到环境里的 AGNES Key；这些用例
        # 用假响应验证链路，必须显式切断回退，否则会发真实请求。
        self.studio.gateway = Gateway(GatewayConfig())
        self.studio.start()
        self.chain = self.studio.web_chain
        self.shell = self.studio.web_shell
        self.chain.feed_clipboard(RAW_TEXT, input_kind="text")

    def tearDown(self):
        self.studio.shutdown()

    def _wait_result(self, since=0, timeout=5.0):
        """票 37/40：结果由界面线程稍后回填；票 40 还需页面报到才 flush。"""
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            QApplication.processEvents()
            # 真实页面会在 QWebChannel 回调里主动 hostReady；夹具显式补上，
            # 避免依赖 WebEngine 异步回调的时序。
            if (self.shell.current_page == "result"
                    and not self.chain.bridge.is_ready("result")):
                self.chain.bridge.hostReady("result")
                QApplication.processEvents()
            count = sum(1 for e in self.chain.events if e["type"] == "result")
            if count > since and self.chain.bridge.snapshot():
                return
            time.sleep(0.01)
        self.fail("异步请求在超时内没有回填结果")


class TestLiveRequest(_AppChain):
    def test_intent_from_app_chain_calls_gateway_with_composed_prompt(self):
        result = GatewayResult(html="<p>fake</p>", ok=True,
                               raw=json.dumps(STRUCTURED, ensure_ascii=False))
        with patch.object(GatewayConfig, "enabled", property(lambda self: True)), \
                patch.object(Gateway, "explain", return_value=result) as explain:
            self.chain.bridge.intentSubmitted.emit("zh.legacy")
            self._wait_result()

        explain.assert_called_once()
        sent_prompt = explain.call_args.args[0]
        self.assertIs(self.chain, self.studio.web_chain,
                      "必须用 app 创建的 chain，不是旁挂探针")
        recs = [e["record"] for e in self.chain.events
                if e["type"] == "intent"]
        self.assertEqual(sent_prompt, recs[-1]["prompt"],
                         "网关收到的必须就是本链 compose_prompt 的正文")
        self.assertIn("title(text)", sent_prompt)
        self.assertNotIn("字段范围：", sent_prompt)

    def test_gateway_raw_is_expanded_onto_html_result_page(self):
        result = GatewayResult(html="<p>fake</p>", ok=True,
                               raw=json.dumps(STRUCTURED, ensure_ascii=False))
        with patch.object(GatewayConfig, "enabled", property(lambda self: True)), \
                patch.object(Gateway, "explain", return_value=result):
            self.chain.bridge.intentSubmitted.emit("zh.legacy")
            self._wait_result()

        self.assertEqual(self.shell.current_page, "result")
        fed = self.chain.bridge.snapshot()
        html = fed.get("fields_html") or ""
        for token in ("票35真链路标题", "分治", "选主元",
                      "class='card'", "def quick_sort", "票35自带片段"):
            self.assertIn(token, html, f"结果页缺字段：{token}")

    def test_fixed_template_uses_validate_and_feeds_chart_to_html_result(self):
        result = GatewayResult(html="", ok=True,
                               raw=json.dumps(FIXED, ensure_ascii=False))
        validation = type("V", (), {"ok": True, "error": "",
                                    "code": FIXED["code"]})()
        with patch.object(GatewayConfig, "enabled", property(lambda self: True)), \
                patch.object(Gateway, "explain", return_value=result), \
                patch("clipllm02.studio.web.chain.validate_fixed_response",
                      create=True, return_value=validation) as validate:
            self.chain.bridge.fixedTemplateSelected.emit("render.interactive")
            self._wait_result()

        self.assertEqual(validate.call_count, 1, "固定模板未走票 31 校验")
        self.assertEqual(validate.call_args.args[1], result.raw)
        # 票 40：图直接喂进 HTML 结果页，不再另开窗口调 render_fixed。
        fed = self.chain.bridge.snapshot()
        self.assertEqual(self.shell.current_page, "result")
        self.assertEqual(fed.get("fields_kind"), "chart")
        self.assertEqual(fed.get("chart_code"), FIXED["code"])
        self.assertTrue(fed.get("chart_libraries"), "结果页缺图表库绑定")

    def test_bad_fixed_format_shows_named_error_but_normal_result_falls_back(self):
        bad = type("V", (), {"ok": False, "error": "票35具名格式错误",
                             "code": ""})()
        result = GatewayResult(html="", ok=True, raw="bad-format-raw")
        with patch.object(GatewayConfig, "enabled", property(lambda self: True)), \
                patch.object(Gateway, "explain", return_value=result), \
                patch("clipllm02.studio.web.chain.validate_fixed_response",
                      create=True, return_value=bad), \
                patch("clipllm02.studio.web.chain.render_fixed",
                      create=True) as render:
            before = sum(1 for e in self.chain.events if e["type"] == "result")
            self.chain.bridge.fixedTemplateSelected.emit("render.static")
            self._wait_result(since=before)
        render.assert_not_called()
        fed = self.chain.bridge.snapshot()
        self.assertIn("票35具名格式错误", fed.get("fixed_error_html") or "")
        self.assertEqual(fed.get("fixed_stage"), "validate")

        good = GatewayResult(html="<p>fake</p>", ok=True,
                             raw=json.dumps(STRUCTURED, ensure_ascii=False))
        with patch.object(GatewayConfig, "enabled", property(lambda self: True)), \
                patch.object(Gateway, "explain", return_value=good):
            before = sum(1 for e in self.chain.events if e["type"] == "result")
            self.chain.bridge.intentSubmitted.emit("zh.legacy")
            self._wait_result(since=before)
        fed = self.chain.bridge.snapshot()
        self.assertIn("票35真链路标题", fed.get("fields_html") or "",
                      "普通结果必须静默回退，不受固定格式错误污染")

    def test_no_key_uses_local_preview_and_never_calls_gateway(self):
        self.assertIsInstance(bool(self.studio.gateway.config.enabled), bool)
        with patch.object(Gateway, "explain") as explain:
            self.chain.bridge.intentSubmitted.emit("zh.legacy")
            self._wait_result()
        explain.assert_not_called()
        fed = self.chain.bridge.snapshot()
        self.assertIn("本地请求预览", fed.get("fields_html") or "")
        self.assertEqual(fed.get("fields_kind"), "preview")


if __name__ == "__main__":
    unittest.main()
