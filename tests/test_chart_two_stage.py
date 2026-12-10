"""两段出图链路：转换 -> 固定模板提示词 -> HTML 结果页渲染。"""
import json
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

_APP = QApplication.instance() or QApplication([])

from clipllm02.desktop.gateway import GatewayConfig, GatewayResult  # noqa: E402
from clipllm02.studio.fixed_render import get_fixed_template  # noqa: E402
from clipllm02.studio.web.chain import WebChain  # noqa: E402
from clipllm02.studio.web.chart_conversion import text_brief, to_chart_brief  # noqa: E402


def pump(ms=120):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


class FakeGateway:
    def __init__(self, raw):
        self.config = GatewayConfig(api_url="http://fake", api_key="k", model="m")
        self.raw = raw
        self.calls = []

    def explain(self, prompt, content, **kwargs):
        self.calls.append({"prompt": prompt, "content": content, "kwargs": kwargs})
        return GatewayResult(html="", ok=True, raw=self.raw)


STATIC_RAW = json.dumps({
    "query_type": "render.static",
    "code": '<div id="echarts-div" style="width:640px;height:420px;"></div>'
            "<script>var c=echarts.init(document.getElementById('echarts-div'),"
            "null,{renderer:'svg'});c.setOption({animation:false,"
            "xAxis:{type:'category',data:['甲','乙']},"
            "yAxis:{type:'value'},series:[{type:'bar',data:[3,7]}]});</script>",
}, ensure_ascii=False)


class TestTemplatePrompts(unittest.TestCase):
    def test_both_templates_have_real_prompts(self):
        for template_id, marker, dom in (
            ("render.static", "echarts.init(", "echarts-div"),
            ("render.interactive", "Plotly.newPlot(", "plotly-div"),
        ):
            with self.subTest(template=template_id):
                template = get_fixed_template(template_id)
                self.assertGreater(len(template.prompt), 200)
                self.assertIn(marker, template.prompt)
                self.assertIn(dom, template.prompt)
                self.assertIn("query_type", template.prompt)


class TestConversion(unittest.TestCase):
    def test_text_brief_keeps_numbers_and_labels(self):
        brief = text_brief("月度销量\n甲 3 台\n乙 7 台")
        self.assertIn("月度销量", brief)
        self.assertIn("甲 3 台", brief)
        self.assertIn("乙 7 台", brief)
        self.assertIn("本地转换", brief)

    def test_image_uses_vision_prompt_from_settings(self):
        class S:
            def get(self, key):
                return "这是视觉提示词" if key == "desktop_vision_prompt" else None

        gw = FakeGateway("识别结果：甲 3，乙 7")
        brief, stage = to_chart_brief(
            "[图片]", input_kind="image_screenshot", settings=S(),
            gateway=gw, image=(b"png", "image/png"))
        self.assertEqual(stage, "vision")
        self.assertIn("识别结果", brief)
        self.assertIn("这是视觉提示词", gw.calls[0]["prompt"])
        self.assertEqual(gw.calls[0]["kwargs"]["image"], (b"png", "image/png"))


class TestChainTwoStage(unittest.TestCase):
    def test_fixed_request_converts_then_renders_in_page(self):
        chain = WebChain(gateway=FakeGateway(STATIC_RAW))
        chain.feed_clipboard("月度销量\n甲 3 台\n乙 7 台")
        chain._on_fixed("render.static")
        pump(300)
        gw = chain.gateway
        self.assertEqual(len(gw.calls), 1)
        self.assertIn("【图表数据简报", gw.calls[0]["prompt"])
        self.assertIn("echarts.init(", gw.calls[0]["prompt"])
        payloads = [e["payload"] for e in chain.events if e["type"] == "result"]
        self.assertTrue(payloads, "结果必须进入 HTML 结果页")
        last = payloads[-1]
        self.assertEqual(last["fields_kind"], "chart")
        self.assertEqual(last["chart_libraries"], ["ECharts"])
        self.assertIn('id="echarts-div"', last["chart_code"])
        self.assertFalse(any(e["type"] == "container" for e in chain.events),
                         "不得再开独立渲染容器窗口")

    def test_bad_fixed_format_shows_named_error(self):
        chain = WebChain(gateway=FakeGateway('{"query_type":"render.static"}'))
        chain.feed_clipboard("甲 3")
        chain._on_fixed("render.static")
        pump(300)
        payloads = [e["payload"] for e in chain.events if e["type"] == "result"]
        last = payloads[-1]
        # 2026-12-09：D 方案示意图兜底已砍。校验失败显示明确错误页 + 具名原因，
        # 不编造示意数值，让两段链路对齐问题暴露出来。
        self.assertEqual(last["fields_kind"], "fixed_error")
        self.assertEqual(last["fixed_stage"], "validate")
        self.assertIn("缺少字段", last["fixed_error_html"])
        self.assertTrue(any(e["type"] == "fixed_validation_failed"
                            for e in chain.events))


class TestRealChartDom(unittest.TestCase):
    """真 QWebEngine 页面：库注入 + 图表代码在结果页里真出图。"""

    @classmethod
    def setUpClass(cls):
        from clipllm02.studio.web.host import WebShell
        cls.shell = WebShell()
        cls.shell.resize(1000, 700)
        cls.shell.show()
        pump(250)

    @classmethod
    def tearDownClass(cls):
        cls.shell.hide()
        pump()

    def _render(self, payload):
        self.shell.set_page("result")
        pump(250)
        self.shell.feed(payload)
        pump(2000)
        return json.loads(self.shell.js(
            "JSON.stringify({chart:document.body.dataset.chart||'',"
            "fed:document.body.dataset.fed||'',"
            "host:document.getElementById('render-host').innerHTML.length});"))

    def test_static_chart_renders_svg_in_result_page(self):
        import json as _json
        raw = _json.loads(STATIC_RAW)
        state = self._render({
            "page": "result", "fields_html": "", "fields_kind": "chart",
            "chart_code": raw["code"], "chart_libraries": ["ECharts"],
        })
        self.assertEqual(state["fed"], "1")
        self.assertEqual(state["chart"], "rendered")
        nodes = self.shell.js(
            "document.querySelectorAll('#echarts-div svg path').length")
        self.assertGreater(int(nodes or 0), 0, "ECharts SVG 节点必须真的画出来")

    def test_interactive_chart_renders_in_result_page(self):
        code = ('<div id="plotly-div" style="width:640px;height:420px;"></div>'
                "<script>Plotly.newPlot('plotly-div', "
                "[{x:[1,2,3],y:[2,4,3],type:'scatter'}], "
                "{title:'交互图'}, {responsive:true});</script>")
        state = self._render({
            "page": "result", "fields_html": "", "fields_kind": "chart",
            "chart_code": code, "chart_libraries": ["plotly.js"],
        })
        self.assertEqual(state["chart"], "rendered")
        nodes = self.shell.js(
            "document.querySelectorAll('#plotly-div .main-svg').length")
        self.assertGreater(int(nodes or 0), 0, "Plotly 节点必须真的画出来")


if __name__ == "__main__":
    unittest.main()
