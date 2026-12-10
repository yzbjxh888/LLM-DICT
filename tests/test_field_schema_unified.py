"""统一递归字段 Schema（P0+P1）门禁。

覆盖 ChatGPT 2026-12-08 审查里可复现的四个缺陷：三级嵌套丢孙层、$ref
子字段非法类型漏检、children 写成字符串能保存、新增重复字段绕过 cards
校验。所有断言都走真实模块与真实配置构造器，不用假桩。
"""
from __future__ import annotations

import json
import os
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parents[1]
SPEC = str(ROOT / "spec")

THREE_LEVELS = [
    {"name": "profile", "type": "object", "children": [
        {"name": "contact", "type": "object",
         "display_instruction": "联系方式", "children": [
             {"name": "email", "type": "text",
              "display_instruction": "电子邮箱"}]}]}]


class TestRecursiveSchema(unittest.TestCase):
    def test_canonical_schema_uses_local_ref_for_children(self):
        from clipllm02.field_descriptor import (
            field_descriptor_definition, load_field_schema)

        schema = load_field_schema(SPEC)
        definition = field_descriptor_definition(root=schema)
        self.assertEqual(
            definition["properties"]["children"]["items"],
            {"$ref": "#/$defs/FieldDescriptor"})
        self.assertIn("display_instruction", definition["properties"])
        self.assertIn("items", definition["properties"])

    def test_authoritative_descriptor_exposes_constraints(self):
        from clipllm02.field_descriptor import field_descriptor_definition

        props = field_descriptor_definition()["properties"]
        self.assertTrue({"enum", "required", "minLength"} <= set(props),
                        sorted(props))

    def test_render_expands_three_levels(self):
        from clipllm02.field_descriptor import render_field_descriptors

        text = render_field_descriptors(THREE_LEVELS)
        self.assertIn("profile(object)：", text)
        self.assertIn("  contact(object)：联系方式", text)
        self.assertIn("    email(text)：电子邮箱", text)

    def test_normalize_dedupes_and_keeps_grandchildren(self):
        from clipllm02.field_descriptor import normalize_fields

        fields = [{"name": "title", "type": "text"},
                  {"name": "title", "type": "list"},
                  THREE_LEVELS[0]]
        out = normalize_fields(fields)
        self.assertEqual([f["name"] for f in out], ["title", "profile"])
        self.assertEqual(out[0]["type"], "text")
        self.assertEqual(out[1]["children"][0]["children"][0]["name"], "email")

    def test_validate_rejects_deep_illegal_type_through_ref(self):
        from clipllm02.field_descriptor import validate_field_descriptors

        fields = [{"name": "profile", "type": "object", "children": [
            {"name": "contact", "type": "object", "children": [
                {"name": "email", "type": "nonsense"}]}]}]
        errors = validate_field_descriptors(fields, path="fields")
        self.assertTrue(any("nonsense" in e for e in errors), errors)

    def test_validate_rejects_children_as_string(self):
        from clipllm02.field_descriptor import validate_field_descriptors

        errors = validate_field_descriptors(
            [{"name": "profile", "type": "object",
              "children": "not-an-array"}], path="fields")
        self.assertTrue(any("应为 array" in e for e in errors), errors)

    def test_json_schema_projection_uses_array_items_properties(self):
        from clipllm02.field_descriptor import descriptors_to_json_schema

        fields = [
            {"name": "concepts", "type": "list",
             "display_instruction": "列出概念",
             "children": [{"name": "name", "type": "text"},
                          {"name": "explanation", "type": "text"}]},
            {"name": "title", "type": "text"}]
        schema = descriptors_to_json_schema(fields)
        self.assertEqual(schema["type"], "object")
        self.assertEqual(schema["required"], ["concepts", "title"])
        concepts = schema["properties"]["concepts"]
        self.assertEqual(concepts["type"], "array")
        self.assertEqual(concepts["items"]["type"], "object")
        self.assertEqual(concepts["items"]["required"],
                         ["name", "explanation"])
        self.assertEqual(schema["properties"]["title"]["type"], "string")
        self.assertEqual(concepts["description"], "列出概念")

    def test_explicit_items_overrides_children(self):
        from clipllm02.field_descriptor import descriptors_to_json_schema

        schema = descriptors_to_json_schema(
            [{"name": "rows", "type": "list", "items": {"type": "number"}}])
        self.assertEqual(schema["properties"]["rows"]["items"],
                         {"type": "number"})

    def test_constraints_projected_to_output_schema(self):
        from clipllm02.field_descriptor import descriptors_to_json_schema

        fields = [{"name": "kind", "type": "text",
                   "enum": ["a", "b"], "minLength": 1}]
        s = descriptors_to_json_schema(fields)["properties"]["kind"]
        self.assertEqual(s["enum"], ["a", "b"])
        self.assertEqual(s["minLength"], 1)

    def test_nested_constraints_projected_recursively(self):
        from clipllm02.field_descriptor import descriptors_to_json_schema

        fields = [{"name": "profile", "type": "object", "children": [
            {"name": "level", "type": "text", "enum": ["high", "low"]}]}]
        s = descriptors_to_json_schema(fields)["properties"]["profile"]
        self.assertEqual(s["properties"]["level"]["enum"], ["high", "low"])

    def test_object_own_required_used_in_projection(self):
        from clipllm02.field_descriptor import descriptors_to_json_schema

        fields = [{"name": "profile", "type": "object",
                   "required": ["name"], "children": [
                       {"name": "name", "type": "text"},
                       {"name": "note", "type": "text"}]}]
        s = descriptors_to_json_schema(fields)["properties"]["profile"]
        self.assertEqual(s["required"], ["name"])

    def test_validator_enforces_projected_enum_and_min_length(self):
        from clipllm02.field_descriptor import (
            descriptors_to_json_schema, validate_value_against_schema)

        schema = descriptors_to_json_schema(
            [{"name": "kind", "type": "text",
              "enum": ["a", "b"], "minLength": 2}])
        errors = validate_value_against_schema(
            {"kind": "x"}, schema)
        self.assertTrue(any("枚举" in e for e in errors), errors)
        self.assertTrue(any("长度" in e for e in errors), errors)

    def test_guidance_recursive_with_section_override(self):
        from clipllm02.field_descriptor import field_guidance

        guidance = field_guidance(THREE_LEVELS, {"email": "用户邮箱"})
        self.assertEqual(guidance[-1], (2, "email", "用户邮箱"))


class TestFieldActionsSurfaceErrors(unittest.TestCase):
    def setUp(self):
        from clipllm02 import load_defaults

        self.data = load_defaults().as_dict()

    def test_duplicate_field_raises_instead_of_bypassing_cards(self):
        from clipllm02.cards import CardValidationError
        from clipllm02.studio.web.settings_actions import add_item

        with self.assertRaises(CardValidationError):
            add_item(self.data, "field",
                     {"route_id": "通用解析", "field_id": "title",
                      "title": "重复字段"}, selected_id="通用解析")

    def test_edit_keeps_grandchildren(self):
        from clipllm02.cards import add_field, edit_field_structure

        data = add_field(self.data, "通用解析", "profile", "档案", "")
        children = [{"name": "contact", "type": "object", "children": [
            {"name": "email", "type": "text"}]}]
        out = edit_field_structure(data, "通用解析", "profile", "object",
                                   children)
        field = next(f for f in out["routes"]["通用解析"]["fields"]
                     if f["name"] == "profile")
        self.assertEqual(field["children"][0]["children"][0]["name"], "email")

    def test_edit_rejects_deep_illegal_type(self):
        from clipllm02.cards import CardValidationError, add_field
        from clipllm02.cards import edit_field_structure

        data = add_field(self.data, "通用解析", "profile", "档案", "")
        children = [{"name": "contact", "type": "object", "children": [
            {"name": "email", "type": "nonsense"}]}]
        with self.assertRaises(CardValidationError):
            edit_field_structure(data, "通用解析", "profile", "object",
                                 children)

    def test_apply_route_template_json_rejects_bad_children(self):
        from clipllm02.settings import apply_route_template_json

        pack = json.loads(json.dumps(self.data["routes"]["通用解析"]))
        pack["fields"] = [{"name": "profile", "type": "object",
                           "children": "not-an-array"}]
        _, errors = apply_route_template_json(
            self.data, "通用解析", json.dumps(pack, ensure_ascii=False))
        self.assertTrue(any("应为 array" in e for e in errors), errors)

    def test_chain_surfaces_field_error_instead_of_silent_noop(self):
        from clipllm02.desktop.gateway import GatewayConfig
        from clipllm02.desktop.gateway import Gateway
        from clipllm02.studio.web.chain import WebChain

        chain = WebChain(gateway=Gateway(GatewayConfig()))
        chain.settings_draft = {}
        chain._on_setting_item_add(
            "field", json.dumps({"route_id": "通用解析",
                                 "field_id": "title", "title": "重复字段"},
                                ensure_ascii=False))
        self.assertIsNotNone(chain.settings_error)
        message = (chain.settings_error or {}).get("message", "")
        self.assertIn("重复", message)


if __name__ == "__main__":
    unittest.main()
