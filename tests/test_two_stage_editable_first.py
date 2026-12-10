"""票 47 D3：第一段用唯一事实源 + 输出契约真发请求；第二段用固定模板出图。

用户 2026-12-07 最终拍板：
- FREEFORM_TEMPLATE 是唯一事实源；用户编辑正文存 freeform_template["prompt"]，
  第一段带【输出契约】请求模型，模型按字段返回 JSON；
- 第二段把 JSON 展平（json_to_brief）成简报后喂出厂固定模板，不再读 gen.*；
- 第一段若返回非 JSON 原文，原文直供第二段（brief_stage 记为 template:raw）。
"""
import json
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

_APP = QApplication.instance() or QApplication([])

from clipllm02 import load_defaults  # noqa: E402
from clipllm02.desktop.gateway import (  # noqa: E402
    GatewayConfig, GatewayResult, clean_output)
from clipllm02.studio.fixed_render import get_fixed_template  # noqa: E402
from clipllm02.studio.web.chain import WebChain  # noqa: E402
from clipllm02.studio.web.chart_conversion import first_stage_prompt  # noqa: E402


def pump(ms=120):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


class FakeGateway:
    """第一段返回自定义文案，第二段返回固定图表 JSON。"""

    def __init__(self, first_raw=None, second_raw=None):
        self.config = GatewayConfig(api_url="http://fake", api_key="k", model="m")
        self.first_raw = first_raw or '{"title":"T","answer":"A"}'
        self.second_raw = second_raw
        self.calls = []

    def explain(self, prompt, content, **kwargs):
        self.calls.append({"prompt": prompt, "content": content, "kwargs": kwargs})
        # 第二段 prompt 含固定出图模板的"最高优先级固定输出格式"硬约束。
        if "固定输出格式（最高优先级）" in prompt:
            return GatewayResult(html="", ok=True, raw=self.second_raw or _chart_raw())
        return GatewayResult(html="", ok=True, raw=self.first_raw)


def _chart_raw():
    return json.dumps({
        "query_type": "render.static",
        "code": '<div id="echarts-div" style="width:640px;height:420px;"></div>'
                "<script>var c=echarts.init(document.getElementById('echarts-div'),"
                "null,{renderer:'svg'});c.setOption({animation:false,"
                "xAxis:{type:'category',data:['甲','乙']},yAxis:{type:'value'},"
                "series:[{type:'bar',data:[3,7]}]});</script>",
    }, ensure_ascii=False)


def _settings_with_render_intent(template_route="中文词语", render_route="gen.static"):
    from clipllm02.models import IntentOption
    settings = load_defaults()
    data = settings.data
    intents = list(data.get("intents") or [])
    injected = {
        "id": "test.render", "label": "测试生图", "primary_route": "中文词语",
        "template_route": template_route, "render_route": render_route,
        "enabled": True, "order": 999, "default_format": "static",
        "supported_formats": ["static"], "modalities": ["text", "image"],
    }
    intents.append(injected)
    data["intents"] = intents
    # Settings 在 __init__ 时把 data['intents'] 快照成对象元组，改完需重建。
    settings.intents = tuple(IntentOption.from_dict(i) for i in intents)
    return settings


class TestFirstStageUsesEditableTemplate(unittest.TestCase):
    def test_first_stage_prompt_is_composed_from_template(self):
        """第一段 prompt 来自唯一事实源，带用户编辑的模板正文 + 输出契约。"""
        settings = _settings_with_render_intent()
        # 用户编辑正文存在唯一事实源 freeform_template["prompt"]。
        edited = "【我改过的模板】请按我的字段解释"
        settings.data["freeform_template"]["prompt"] = edited + "：{custom_instruction}"
        # 直接走公开链路，验证第一段请求里带编辑文案。
        gw = FakeGateway()
        chain = WebChain(gateway=gw, settings=settings)
        chain.feed_clipboard("功能")
        chain.submit_intent("test.render", content="功能")
        pump(400)
        self.assertGreaterEqual(len(gw.calls), 2, "应有两段请求")
        first = gw.calls[0]["prompt"]
        self.assertNotIn("【图表数据简报", first, "第一段不得是本地抽数简报")
        self.assertIn(edited, first, "第一段必须用唯一事实源的可编辑正文")
        self.assertIn("输出契约", first, "第一段带字段输出契约")

    def test_second_stage_uses_fixed_template_not_gen_route(self):
        gw = FakeGateway(first_raw="随便一段不是 JSON 的返回文本")
        settings = _settings_with_render_intent()
        chain = WebChain(gateway=gw, settings=settings)
        chain.feed_clipboard("甲 3 乙 7")
        chain.submit_intent("test.render", content="甲 3 乙 7")
        pump(400)
        self.assertGreaterEqual(len(gw.calls), 2)
        second = gw.calls[1]
        self.assertIn("echarts.init(", second["prompt"])
        self.assertIn("随便一段不是 JSON 的返回文本", second["content"],
                      "第一段原文（任意形态）必须作为第二段输入")
        payloads = [e["payload"] for e in chain.events if e["type"] == "result"]
        self.assertTrue(payloads)
        self.assertEqual(payloads[-1]["fields_kind"], "chart")
        self.assertIn(payloads[-1]["brief_stage"],
                      ("template:raw", "template:freeform"))


class TestCleanOutputPreambleSuffix(unittest.TestCase):
    def test_strips_preamble_and_suffix(self):
        raw = '好的，结果如下：\n{"title":"功能","answer":"解释"}\n以上仅供参考。'
        self.assertEqual(clean_output(raw), '{"title":"功能","answer":"解释"}')

    def test_fixed_validate_accepts_preamble(self):
        from clipllm02.studio.fixed_render import (
            validate_fixed_response, get_fixed_template)
        raw = "下面给你代码：\n" + _chart_raw() + "\n喜欢的"
        template = get_fixed_template("render.static")
        result = validate_fixed_response(template, raw)
        self.assertTrue(result.ok, result.error)


class TestDataDrivenRenderRoutes(unittest.TestCase):
    def test_new_type_addable_from_spec(self):
        """生成器映射写进出厂 JSON，加新类型不改 Python 字典。"""
        from clipllm02.studio.web.render_routes import GENERIC_RENDER_ROUTES
        self.assertIn("gen.static", GENERIC_RENDER_ROUTES)
        self.assertEqual(GENERIC_RENDER_ROUTES["gen.static"], "render.static")


if __name__ == "__main__":
    unittest.main()
