"""Ticket 34 gates: HTML 接入 + 返回内容渲染的纯逻辑层。

RED 阶段这些门按预期失败（缺 clipllm02.studio.web.chain），不是拼写错误。
所有期望值手抄自票 34 与 spec 出厂数据，不从被测对象反推。
"""
from __future__ import annotations

import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW_TEXT = "票34 用户复制的原文：量子退相干与薛定谔方程的对应关系"
IMAGE_HINT = "粘贴或输入内容后回车查询..."


def _factory():
    return json.loads((ROOT / "spec/builtin_settings.json").read_text(encoding="utf-8"))


class TestClipboardToDetectPayload(unittest.TestCase):
    def test_text_payload_has_original_text_and_no_probe(self):
        from clipllm02.studio.web.chain import build_detect_payload
        payload = build_detect_payload(RAW_TEXT, input_kind="text")
        self.assertEqual(payload.get("raw_text"), RAW_TEXT)
        self.assertEqual(payload.get("input_kind"), "text")
        self.assertNotIn("probe", json.dumps(payload, ensure_ascii=False))

    def test_text_and_image_routes_have_different_menu_content(self):
        from clipllm02.studio.web.chain import build_detect_payload
        text = build_detect_payload(RAW_TEXT, input_kind="text")
        image = build_detect_payload(IMAGE_HINT, input_kind="image_screenshot")
        self.assertEqual(image.get("input_kind"), "image_screenshot")
        self.assertNotEqual(text.get("menu"), image.get("menu"))
        self.assertIn("中文词语", json.dumps(text["menu"], ensure_ascii=False))
        self.assertIn("图片识别", json.dumps(image, ensure_ascii=False))
        for label in ("提取文字与公式（LaTeX）", "提取表格与数据",
                      "理解这张图", "在原图标出关键处"):
            self.assertIn(label, json.dumps(image["menu"], ensure_ascii=False))

    def test_three_zones_use_factory_labels_verbatim(self):
        from clipllm02.studio.web.chain import build_detect_payload
        payload = build_detect_payload(RAW_TEXT, input_kind="text")
        zones = payload.get("zones") or []
        self.assertEqual([z.get("id") for z in zones],
                         ["query_methods", "other_angles", "custom_input"])
        self.assertEqual([z.get("caption") for z in zones],
                         ["查询方式", "其他角度", "自定义"])
        factory = _factory()
        others = [x.get("label") for x in factory["other_views"]["items"]]
        rendered = json.dumps(payload, ensure_ascii=False)
        for label in others[:3]:
            self.assertIn(label, rendered)


class TestIntentAndTemplateWiring(unittest.TestCase):
    def test_normal_intent_uses_field_descriptor_composition(self):
        from clipllm02.studio.web.chain import WebChain
        chain = WebChain()
        rec = chain.submit_intent("zh.legacy", content=RAW_TEXT)
        prompt = rec.get("prompt", "")
        self.assertIn("按 type 返回", prompt)
        self.assertIn("title(text)", prompt)
        self.assertNotIn("字段范围：", prompt)
        self.assertEqual(rec.get("path"), "compose_prompt")

    def test_fixed_selection_records_mark_selection_for_three_entries(self):
        from clipllm02.studio.web.chain import WebChain
        chain = WebChain()
        plans = []
        for entry, kw in (
            ("text", {"template_id": "render.interactive"}),
            ("image_direct", {"template_id": "render.interactive"}),
            ("image_followup", {"followup_route": "render.interactive"}),
        ):
            rec = chain.select_fixed(entry, **kw)
            self.assertEqual(rec.get("template_id"), "render.interactive")
            self.assertEqual(rec.get("path"), "mark_selection")
            plans.append(rec.get("plan"))
        self.assertEqual(plans[0], plans[1])
        self.assertEqual(plans[1], plans[2])


class TestFakeReturnRendering(unittest.TestCase):
    def test_structured_result_expands_object_children_code_html(self):
        from clipllm02.studio.web.chain import render_structured_fields
        fake = {
            "title": "示例：快速排序",
            "structure": {"kind": "分治", "parts": ["选主元", "分区", "递归"]},
            "formula": "def quick_sort(a):\n    return a",
            "note_html": "<b>提示：</b>平均复杂度 O(n log n)",
            "render_html": "<div class='badge'>字段自带片段</div>",
        }
        descriptors = [
            {"name": "title", "type": "text", "display_instruction": "标题"},
            {"name": "structure", "type": "object", "display_instruction": "结构",
             "children": [{"name": "kind", "type": "text"},
                          {"name": "parts", "type": "list"}]},
            {"name": "formula", "type": "code", "display_instruction": "代码"},
            {"name": "note_html", "type": "html", "display_instruction": "注释"},
        ]
        html = render_structured_fields(fake, descriptors)
        self.assertIn("示例：快速排序", html)
        self.assertIn("分治", html)
        self.assertIn("选主元", html)
        self.assertIn("def quick_sort", html)
        self.assertIn("<b>提示：</b>", html)
        self.assertIn("字段自带片段", html)

    def test_fake_returns_need_no_network_and_no_key(self):
        from clipllm02.studio.web.chain import FAKE_RETURNS
        self.assertIn("structured", FAKE_RETURNS)
        self.assertIn("render.interactive", FAKE_RETURNS)
        self.assertIn("render.static", FAKE_RETURNS)
        blob = json.dumps(FAKE_RETURNS, ensure_ascii=False)
        self.assertNotIn("http://", blob)
        self.assertNotIn("https://", blob)
        self.assertNotIn("sk-", blob)


if __name__ == "__main__":
    unittest.main()
