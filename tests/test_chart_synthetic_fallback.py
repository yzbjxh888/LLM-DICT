"""2026-12-09 决策：D 方案"数据不足随机赋值＋说明"示意图兜底已移除。

第二段校验失败一律显示明确错误原因（fixed_error 页），不编造示意数值——
避免用户把示意当成真实数据，也让两段链路的对齐问题暴露而非被兜底掩盖。
"""
import json
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

_APP = QApplication.instance() or QApplication([])

from clipllm02.desktop.gateway import GatewayConfig, GatewayResult  # noqa: E402
from clipllm02.studio.web.chain import WebChain  # noqa: E402


def pump(ms=120):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


class FakeGateway:
    """第二段故意返回说明文字（不是合法 JSON），复现校验失败。"""

    def __init__(self, raw):
        self.config = GatewayConfig(api_url="http://fake", api_key="k", model="m")
        self.raw = raw
        self.calls = []

    def explain(self, prompt, content, **kwargs):
        self.calls.append({"prompt": prompt, "content": content})
        return GatewayResult(html="", ok=True, raw=self.raw)


class TestValidationFailureNoFallback(unittest.TestCase):
    def _run(self, raw, content="欧式空间"):
        chain = WebChain(gateway=FakeGateway(raw))
        chain.feed_clipboard(content)
        chain._on_fixed("render.static")
        pump(300)
        payloads = [e["payload"] for e in chain.events if e["type"] == "result"]
        return chain, payloads[-1] if payloads else None

    def test_validation_failure_shows_error_not_synthetic_chart(self):
        raw = "暂无具体数值数据，主题：欧式空间"
        chain, last = self._run(raw)
        self.assertEqual(last["fields_kind"], "fixed_error")
        self.assertEqual(last["fixed_stage"], "validate")
        self.assertNotIn("id=\"echarts-div\"", str(last.get("chart_code") or ""))
        self.assertNotIn("示意图", str(last.get("fields_html") or ""))
        self.assertFalse(any(e["type"] == "container" for e in chain.events),
                         "不得另开独立渲染窗口")
        failed = [e for e in chain.events if e["type"] == "fixed_validation_failed"]
        self.assertTrue(failed, "须有具名校验失败台账")

    def test_named_reason_still_visible(self):
        _, last = self._run('{"query_type":"render.static"}')
        self.assertIn("缺少字段", last["fixed_error_html"])
        self.assertEqual(last["fixed_stage"], "validate")

    def test_model_valid_json_still_uses_real_chart(self):
        raw = json.dumps({
            "query_type": "render.static",
            "code": '<div id="echarts-div" style="width:640px;height:420px;"></div>'
                    "<script>var c=echarts.init(document.getElementById("
                    "'echarts-div'),null,{renderer:'svg'});c.setOption({animation:false,"
                    "xAxis:{type:'category',data:['甲','乙']},yAxis:{type:'value'},"
                    "series:[{type:'bar',data:[3,7]}]});</script>",
        }, ensure_ascii=False)
        _, last = self._run(raw, content="甲 3 乙 7")
        self.assertEqual(last["fixed_stage"], "done")
        self.assertNotIn("示意图", str(last.get("fields_html") or ""))
        self.assertIn("series:[{type:'bar',data:[3,7]}]", last["chart_code"])


if __name__ == "__main__":
    unittest.main()
