"""新增类别的通用模板是填空骨架；占位标题不进结果页（TDD red→green）。

票32 改写：fields 从字符串数组改为 FieldDescriptor 描述对象，sections 由
display_instruction 派生。原断言保护的“填空标题位 + 读者问指引 + 占位标题过滤”
语义全部保留，取值入口改为 field_names / normalize_fields。

票47：原断言「新增类别 route.fields/sections 等于 GENERIC_TEMPLATE」废弃——派生
路由不再自带第二套模板。改为：派生路由无字段时断言字段来自 freeform_template，
把填空骨架写进自由模板后由 compose_prompt 验证同一填空/读者问能力。
"""
import copy
import json
import unittest

from clipllm02 import Settings, compose_prompt, load_defaults
from clipllm02 import settings as settings_mod
from clipllm02.field_descriptor import field_names, normalize_fields
from clipllm02.prompts import GENERIC_TEMPLATE
from clipllm02.studio.json_render import section_label_map


class TestFillInTheBlankTemplate(unittest.TestCase):
    def test_generic_sections_are_fill_in_blank_with_reader_question(self):
        # 票32 旧：for key in GENERIC_TEMPLATE["fields"]（key 是字段名字符串）。
        # 票32 新：遍历描述对象并用 name 作 key，跳过 title 的条件不变；取值入口统一走
        # normalize_fields，老字符串数组调用方也能读，故“逐字段检查指引”的语义等价。
        for field in normalize_fields(GENERIC_TEMPLATE["fields"]):
            key = field["name"]
            if key == "title":
                continue
            # 票32 旧：text = GENERIC_TEMPLATE["sections"][key]。
            # 票32 新：仍从 sections 取文本——它现由 display_instruction 派生但文案逐字未变，
            # 所以下面三条“填空标题位 / 读者问 / 先后顺序”断言一字不改，语义完全等价。
            text = GENERIC_TEMPLATE["sections"][key]
            self.assertIn("【（填写显示标题", text, f"{key} 应保留填空标题位")
            self.assertIn("】读者问：", text, f"{key} 应带读者问式说明")
            self.assertLess(text.index("【"), text.index("】读者问："))
            # 票32 新增一致性断言：读者问文案现在来自字段的 display_instruction，
            # 断言单一事实源里仍有它，防止 sections 派生链断开而旧文本断言仍走缓存。
            self.assertIn("读者问：", field["display_instruction"],
                          f"{key} 的读者问指引应并入描述对象")

    def test_placeholder_titles_are_filtered(self):
        # 票32 旧：section_label_map(GENERIC_TEMPLATE["sections"])。
        # 票32 新：入口不变（sections 仍在，仅改为派生），占位【】不得当标题的保证不变；
        # 断言原样保留即语义等价。
        labels = section_label_map(GENERIC_TEMPLATE["sections"])
        self.assertEqual(labels, {},
                         f"占位【】不得当标题，实际：{labels}")

    def test_filled_title_is_extracted(self):
        sections = dict(GENERIC_TEMPLATE["sections"])
        sections["structure"] = "【现状】（注释：写下当前主流观点）"
        labels = section_label_map(sections)
        self.assertEqual(labels, {"structure": "现状"})

    def test_new_category_gets_fill_in_blank_template(self):
        # 票47：派生路由不再自带第二套模板，字段/正文来自 freeform_template。
        data = load_defaults().as_dict()
        b = dict(data["decision_model_categories"])
        b["测试新类"] = "测试类别"
        out, errors = settings_mod.apply_decision_model_json(
            data, json.dumps(b, ensure_ascii=False))
        self.assertEqual(errors, [])
        pack = out["routes"]["测试新类"]
        self.assertEqual(pack["fields"], [], "派生路由不注入第二套字段")
        self.assertEqual(pack["sections"], {}, "派生路由不注入第二套写作要求")

        # 用户把填空骨架写进唯一事实源：派生类别应通过 compose_prompt 拿到它。
        canonical_fields = normalize_fields(GENERIC_TEMPLATE["fields"])
        out["freeform_template"]["fields"] = copy.deepcopy(canonical_fields)
        out["freeform_template"]["sections"] = copy.deepcopy(
            GENERIC_TEMPLATE["sections"])
        settings = Settings(out)
        intent = settings.intent("测试新类")
        assert intent is not None
        composed = compose_prompt(intent, settings)
        self.assertEqual(list(composed.fields),
                         [f["name"] for f in canonical_fields])
        for field in canonical_fields:
            self.assertIn(field["name"], composed.prompt)
        self.assertIn("【字段写作要求（按此顺序）】", composed.prompt)
        self.assertIn("读者问：", composed.prompt)
        self.assertEqual(section_label_map(out["freeform_template"]["sections"]), {})

        # 占位标题被用户填实后，结果读注释里的真实写作要求，标题包装不进提示词。
        out["freeform_template"]["sections"]["structure"] = (
            "【现状】（注释：写下当前主流观点）")
        settings = Settings(out)
        intent = settings.intent("测试新类")
        assert intent is not None
        composed = compose_prompt(intent, settings)
        self.assertIn("写下当前主流观点", composed.prompt)
        self.assertNotIn("【现状】", composed.prompt)
        self.assertEqual(section_label_map(out["freeform_template"]["sections"]),
                         {"structure": "现状"})
        self.assertEqual(settings_mod.validate(settings), [])


if __name__ == "__main__":
    unittest.main()
