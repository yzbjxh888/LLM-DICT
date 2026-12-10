"""票 48：结果页只渲染标题+层级（不暴露 💡 提示词），生图模板配对联动与回退。

- 结果页统一走原生 render_json_result：字段说明（display_instruction / 💡【读者问…】）
  绝不出现在结果页；返回内容渲染成「① 类型 ② 辨识…」层级。
- 带前言后记的坏 JSON 也能被清洗救回，不铺 <pre> 原文。
- A 方案：生图模板与提示词模板没配对时不发错模板的 JSON 契约，改走普通查询
  并给具名提示（可回退重配）。
"""
from __future__ import annotations

import html
import json
import os
import threading
import time
import unittest
from types import SimpleNamespace

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts, True)
_APP = QApplication.instance() or QApplication([])

from clipllm02 import load_defaults  # noqa: E402
from clipllm02.desktop.gateway import GatewayResult  # noqa: E402
from clipllm02.studio.web import resources_rc  # noqa: F401,E402
from clipllm02.studio.web.chain import WebChain  # noqa: E402


class RecordingGateway:
    def __init__(self, raw: str):
        self.config = SimpleNamespace(enabled=True)
        self.raw = raw
        self.calls: list[dict] = []

    def explain(self, prompt, content, **kwargs):
        self.calls.append({"prompt": prompt, "content": content})
        return GatewayResult(html="<pre>%s</pre>" % html.escape(self.raw),
                             ok=True, raw=self.raw)


def _pump(chain, predicate, timeout=3.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.01)
    return False


def _result_events(chain):
    return [e for e in chain.events if e.get("type") == "result"]


class ResultRenderTests(unittest.TestCase):
    def test_prompt_instructions_never_leak_into_result(self):
        raw = json.dumps({
            "query_type": "chinese", "type": "common", "title": "前言",
            "identification": [{"target": "文体", "domain": "出版物"}],
            "definition": "正文前的说明性文字。",
        }, ensure_ascii=False)
        gw = RecordingGateway(raw)
        c = WebChain(settings=load_defaults(), gateway=gw)
        c.last_content = "前言"
        c._deliver({"intent_id": "", "content": "前言", "followup": False,
                    "result": gw.explain("", "")})
        ev = _result_events(c)[-1]["payload"]
        h = ev["fields_html"]
        self.assertEqual(ev["fields_kind"], "structured")
        # 发给大模型的字段说明绝不出现在结果页
        self.assertNotIn("读者问", h)
        self.assertNotIn("💡", h)
        self.assertNotIn("枚举 term/common", h)
        # 只渲染标题+层级（无描述符时按值形状推断：identification 的 list[dict]
        # 展开成表格，表头用中文标签，不泄漏 display_instruction）
        self.assertIn("类型", h)
        self.assertIn("译文", h)          # identification 子键的中文标签
        self.assertIn("出版物", h)        # 表格单元格实际值
        self.assertIn("common", h)
        self.assertIn("说明性文字", h)

    def test_bad_json_with_surrounding_prose_still_renders(self):
        raw = ("下面是解析结果：\n" + json.dumps(
            {"title": "熵", "definition": "度量混乱程度的物理量"},
            ensure_ascii=False) + "\n以上。")
        gw = RecordingGateway(raw)
        c = WebChain(settings=load_defaults(), gateway=gw)
        c.last_content = "熵"
        c._deliver({"intent_id": "", "content": "熵", "followup": False,
                    "result": gw.explain("", "")})
        h = _result_events(c)[-1]["payload"]["fields_html"]
        # 前言后记里的正文被救回渲染；标题「熵」因与 query_text 重复被正确去掉。
        self.assertIn("混乱程度", h)
        self.assertIn("定义", h)
        # 前后说明文字作为 fringe 保留（不铺成 <pre> 原文）；不出现读者问提示词。
        self.assertNotIn("<pre>", h)
        self.assertNotIn("读者问", h)

    def test_structured_field_expansion_still_available(self):
        # 旧函数保留可用，老测试契约不破（test_ticket34_chain 仍绿）。
        from clipllm02.studio.web.chain import render_structured_fields
        h = render_structured_fields(
            {"structure": {"kind": "分治"}},
            [{"name": "structure", "type": "object",
              "display_instruction": "结构",
              "children": [{"name": "kind", "type": "text"}]}])
        self.assertIn("分治", h)


class RenderPairingTests(unittest.TestCase):
    def _chain(self):
        from clipllm02.settings import Settings
        s = load_defaults()
        data = json.loads(json.dumps(getattr(s, "data", {})))
        data.setdefault("intents", []).append({
            "id": "custom.pair", "label": "生图子项", "enabled": True,
            "primary_route": "中文词语", "template_route": "中文词语",
            "render_route": "gen.static", "followup_route": "",
            "default_format": "static", "order": 1, "includes": [],
        })
        s = Settings(data)   # 不写盘，避免污染用户真实配置
        gw = RecordingGateway(json.dumps({"title": "x", "answer": "y"}))
        return WebChain(settings=s, gateway=gw), gw

    def test_mismatched_pair_goes_two_stage_in_plan_a(self):
        """A 方案：第一段模板与生图模板本就不同名，属正常两段配置。

        B 方案曾要求两者配成同一个 id 才走两段，否则退回普通查询——那正是
        用户报的"组装没成功、发出带 JSON 契约的普通请求"的根因。A 方案里
        第一段用任意可编辑提示词模板，第二段固定出图，不再配对校验。
        """
        c, gw = self._chain()
        rec = c.submit_intent("custom.pair", content="前言")
        # A 方案：即便 template_route（中文词语）≠ render_route（gen.static），
        # 也走两段链路，且不再有 B 方案的具名警告。
        self.assertTrue(any(e.get("type") == "two_stage" for e in c.events))
        self.assertNotEqual(rec.get("path"), "compose_prompt")
        self.assertFalse(any(e.get("type") == "render_warning" for e in c.events))

    def test_matched_pair_goes_two_stage(self):
        from clipllm02.settings import Settings
        c, gw = self._chain()
        # 把模板位对齐到生图模板（模拟设置页 change 联动的结果），不写盘。
        data = json.loads(json.dumps(getattr(c.settings, "data", {})))
        for item in data["intents"]:
            if item["id"] == "custom.pair":
                item["template_route"] = "gen.static"
        c.settings = Settings(data)
        rec = c.submit_intent("custom.pair", content="数据")
        self.assertEqual(rec.get("path"), "two_stage")
        self.assertTrue(any(e.get("type") == "two_stage" for e in c.events))
        self.assertFalse(any(e.get("type") == "render_warning" for e in c.events))


if __name__ == "__main__":
    unittest.main(verbosity=2)
