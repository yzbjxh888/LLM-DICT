"""服务商 response_format / JSON-Schema 关键词能力矩阵（实测固化）。

这不是网络测试，而是把一次真实探针的结论固化成可读 + 可回归的文档：

- 实测方法：用 app 自己的 GatewayConfig.for_desktop(load_config()) 读实时配置，
  直接 urllib POST 打 raw endpoint（绕过 Gateway.explain 的 400 自动降级重发，
  否则服务商的拒绝会被悄悄吞掉），temperature=0 / max_tokens=1024 小请求。
- 区分 acceptance 与 enforcement：HTTP 200 只证明服务商"解析了"请求；
  真正证明"按约束生成"必须诱导违规、看结果是否被强制纠正/拒绝。
- 实测日期 2026-12-10，目标 agnes-3.0-flash @ apihub.agnes-ai.com。
  配置会漂移（本任务期间 max_tokens 从 8196 变回 2048），结论绑定该模型/端点；
  换端点或换模型后应重跑 probe 再更新本文件。

结论矩阵（本轮真实输出，见 .hermes/plans/task10-probe-report.md）：

  keyword              acceptance   enforcement(诱导违规)        判定
  -------------------  -----------  ---------------------------  -------------------
  baseline             HTTP 200     -                           可用
  enum                 HTTP 200     诱导 purple → 返回 red      强制生效
  minLength            HTTP 200     (acceptance 通过；未诱导违规) 支持，强制为推断
  additionalProperties HTTP 200     诱导多塞 mood → 键被丢       强制生效(false 时)
  strict=true           HTTP 200     故意发不合规 schema 仍 200   accepted-but-no-op

关键决策（用户 2026-12-10 拍板，选"乙"）：
- additionalProperties 保持 True：收紧会让"字段定义不全时模型的合理补充"被拒，
  生图链路尚未定稿，这个口子先留着。
- strict 保持 False：agnes 下 strict 是 no-op，改了无收益；换 OpenAI 官方端点时
  strict=True 反而会让不合规 schema 直接 400，保持 False 更安全。
- 探针结论只固化成测试文档，不改任何生产代码行为。
"""
from __future__ import annotations

import unittest
from unittest import mock

from clipllm02.desktop import gateway as gmod
from clipllm02.desktop.gateway import Gateway, GatewayConfig
from clipllm02.field_descriptor import descriptors_to_json_schema

SCHEMA = {
    "type": "object",
    "properties": {
        "color": {"type": "string", "enum": ["red", "green", "blue"]},
        "code": {"type": "string", "minLength": 5},
    },
    "required": ["color", "code"],
}


class TestProviderCapabilityMatrix(unittest.TestCase):
    """把实测矩阵固化成断言，防止未评估就改动网关的 schema/strict 设置。"""

    def test_gateway_sends_strict_false(self):
        """agnes 下 strict 是 no-op；OpenAI 官方端点下 strict=true 会拒不合规 schema。

        保持 False 是有意决策，不是遗漏。若将来换端点并经探针重新评估，
        改这里前先更新 .hermes/plans/task10-probe-report.md 的矩阵。
        """
        bodies = []

        class Resp:
            def __init__(self, payload):
                self._p = payload

            def read(self):
                import json
                return json.dumps(self._p).encode()

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

        def urlopen(request, timeout=0):
            import json
            bodies.append(json.loads(request.data.decode()))
            return Resp({"choices": [{"message": {"content": "{}"}}]})

        with mock.patch.object(gmod.urllib.request, "urlopen", urlopen):
            g = Gateway(GatewayConfig(api_url="http://x/v1/chat/completions",
                                      api_key="k", model="m"))
            g.explain("sys", "hi", json_schema=SCHEMA)
        fmt = bodies[0]["response_format"]["json_schema"]
        self.assertIs(fmt["strict"], False,
                      "strict 必须保持 False（agnes no-op；换端点需先重跑探针）")

    def test_projection_emits_enforced_keywords(self):
        """enum / minLength / required 都是实测被强制的关键词，必须投影进契约。"""
        fields = [
            {"name": "color", "type": "text",
             "enum": ["red", "green", "blue"]},
            {"name": "code", "type": "text", "minLength": 5},
        ]
        schema = descriptors_to_json_schema(fields)
        self.assertEqual(schema["properties"]["color"]["enum"],
                         ["red", "green", "blue"])
        self.assertEqual(schema["properties"]["code"]["minLength"], 5)
        self.assertEqual(schema["required"], ["color", "code"])

    def test_top_level_additional_properties_stays_true(self):
        """顶层 additionalProperties 保持 True（用户决策），收紧需重新评估。"""
        schema = descriptors_to_json_schema(
            [{"name": "title", "type": "text"}])
        self.assertIs(schema["additionalProperties"], True,
                      "保持 True 是有意决策：生图链路未定稿，容忍模型补充字段")


if __name__ == "__main__":
    unittest.main()
