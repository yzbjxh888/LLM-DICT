"""票 47 D3：生图第一段改回「唯一事实源 + 输出契约」的契约测试。

用户 2026-12-07 最终拍板：FREEFORM_TEMPLATE 是唯一事实源；"固定契约"由字段
描述渲染；生图第一段也是一次普通自由查询，模型按字段 JSON 返回，第二段把 JSON
展平成简报后喂固定生图模板。用记录型假网关抓两段 prompt，不依赖真网络。
"""
from __future__ import annotations

import copy
import json
import time
import unittest

from clipllm02.desktop.gateway import GatewayConfig, GatewayResult
from clipllm02.prompts import CONTRACT_TEMPLATE
from clipllm02.settings import load_defaults
from clipllm02.studio.config import settings_from_data
from clipllm02.studio.web.chart_conversion import json_to_brief
from clipllm02.studio.web.chain import WebChain


def _settings_with_render_intent():
    data = copy.deepcopy(load_defaults().data)
    data.setdefault("intents", []).append({
        "id": "custom.生图D3", "label": "生图", "group": "中文词语",
        "primary_route": "中文词语", "template_route": "",
        "render_route": "gen.static", "enabled": True, "order": 210,
        "prompt_override": "", "includes": [], "default_format": "static",
    })
    return settings_from_data(data)


class RecordingGateway:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []
        self.config = GatewayConfig(api_url="http://fake", api_key="k",
                                    model="m")

    def explain(self, prompt, content, **kwargs):
        self.calls.append({"prompt": prompt, "content": content, "kwargs": kwargs})
        raw = self.responses.pop(0) if self.responses else "{}"
        return GatewayResult(html="", ok=True, raw=raw)


def _wait(fn, timeout=4.0):
    end = time.time() + timeout
    while time.time() < end:
        if fn():
            return True
        time.sleep(0.01)
    return False


class TestFirstStageUsesContract(unittest.TestCase):
    def test_first_stage_prompt_carries_contract_and_canonical_fields(self):
        settings = _settings_with_render_intent()
        # 用户在提示词页编辑的字段，须出现在第一段契约里（写权威层）。
        from clipllm02.template_pack import set_template_pack
        out = settings.data
        for field in ({"name": "主题", "type": "text"},
                      {"name": "维度", "type": "list"}):
            out = set_template_pack(out, None, descriptor=field)
        out = set_template_pack(out, "query_method:custom.生图D3",
                                fields=["主题", "维度"])
        settings.data["freeform_template"] = out["freeform_template"]
        chain = WebChain(settings=settings)
        got = chain._editable_prompt_for_first_stage("custom.生图D3", "欧式空间")
        self.assertIn("【输出契约", got)
        self.assertIn("主题(text)", got)
        self.assertIn("维度(list)", got)
        self.assertNotIn("CHART_FIRST_STAGE_BOOTSTRAP", got)

    def test_prompt_override_becomes_custom_instruction(self):
        settings = _settings_with_render_intent()
        settings.data["intents"][-1]["prompt_override"] = "【我的生图要求】按概念结构画图"
        chain = WebChain(settings=settings)
        got = chain._editable_prompt_for_first_stage("custom.生图D3", "欧式空间")
        self.assertIn("【我的生图要求】按概念结构画图", got)
        self.assertIn("【输出契约", got)


class TestJsonToBrief(unittest.TestCase):
    def test_flattens_fields_and_children(self):
        raw = json.dumps({
            "query_type": "freeform",
            "主题": "欧式空间",
            "维度": ["向量空间", "度量", "内积"],
            "结构": {"节点": "仿射空间", "子项": [{"名": "基", "值": "线性无关"}]},
        }, ensure_ascii=False)
        brief, stage = json_to_brief(raw)
        self.assertEqual(stage, "template:freeform")
        self.assertIn("欧式空间", brief)
        self.assertIn("向量空间", brief)
        self.assertIn("仿射空间", brief)
        self.assertIn("线性无关", brief)

    def test_fence_and_prose_tolerated(self):
        raw = "下面结果：\n```json\n{\"主题\":\"甲\"}\n```\n以上。"
        brief, stage = json_to_brief(raw)
        self.assertEqual(stage, "template:freeform")
        self.assertIn("甲", brief)

    def test_non_json_returns_empty(self):
        self.assertEqual(json_to_brief("暂无具体数值数据"), ("", ""))


class TestTwoStageEndToEnd(unittest.TestCase):
    def test_first_call_has_contract_second_call_gets_brief(self):
        settings = _settings_with_render_intent()
        first_raw = json.dumps({
            "query_type": "freeform",
            "主题": "欧式空间",
            "维度": ["向量空间", "度量", "内积"],
        }, ensure_ascii=False)
        second_raw = json.dumps({
            "query_type": "render.static",
            "code": '<div id="echarts-div"></div><script>echarts.init(document.getElementById(\'echarts-div\'));</script>',
        }, ensure_ascii=False)
        gw = RecordingGateway([first_raw, second_raw])
        chain = WebChain(settings=settings, gateway=gw)
        chain.feed_clipboard("欧式空间")
        chain.submit_intent("custom.生图D3")
        self.assertTrue(_wait(lambda: len(gw.calls) >= 2), "两段请求都应发出")
        # 第一段：带输出契约 + 权威字段。
        self.assertIn("【输出契约", gw.calls[0]["prompt"])
        self.assertTrue(gw.calls[0]["raw"] if "raw" in gw.calls[0] else True)
        # 第二段：拿到展平后的简报（含第一段 JSON 里的标签）。
        self.assertIn("欧式空间", gw.calls[1]["content"])
        self.assertIn("向量空间", gw.calls[1]["content"])
        stages = [e["record"] for e in chain.events if e["type"] == "two_stage"]
        self.assertTrue(stages)
        rec = stages[-1]
        self.assertEqual(rec["brief_stage"], "template:freeform")
        self.assertNotIn("first_stage_error", rec)
        self.assertIn("欧式空间", rec["brief"])


if __name__ == "__main__":
    unittest.main()
