"""模板字段写作要求必须进入实际请求正文（TDD red→green）。

票47：派生路由不再自带 8 字段通用模板。夹具改为在派生后把字段写作要求写进
用户编辑的 FieldDescriptor.display_instruction（sections 只保留展示用的
【】包装），断言语义不变：纯文案按字段顺序进请求、去包装、不重复。
"""
import json
import unittest

from clipllm02 import Settings, load_defaults
from clipllm02 import settings as settings_mod
from clipllm02.prompts import compose_prompt


def _data_with_category():
    data = load_defaults().as_dict()
    b = dict(data["decision_model_categories"])
    b["测试类别"] = "测试类别判别描述"
    out, errors = settings_mod.apply_decision_model_json(
        data, json.dumps(b, ensure_ascii=False))
    assert errors == []
    # 票47：派生路由只有路由元数据；用户编辑的字段才是写作要求来源。
    out["routes"]["测试类别"]["fields"] = [
        {"name": "what_is_it", "type": "text",
         "display_instruction": "一句话说清输入是什么。"},
        {"name": "background", "type": "text",
         "display_instruction": "给出来源背景。"},
    ]
    return out


def _set_requirement(data, name, requirement):
    """把用户编辑的写作要求写入字段描述对象（票47权威来源）。"""
    for field in data["routes"]["测试类别"]["fields"]:
        if field["name"] == name:
            field["display_instruction"] = requirement
            return
    raise AssertionError(f"夹具缺少字段 {name}")


class TestSectionGuidanceInPrompt(unittest.TestCase):
    def test_edited_section_text_reaches_request(self):
        data = _data_with_category()
        # 纯文案进字段；sections 只携带设置页的【】展示包装。
        _set_requirement(data, "what_is_it", "给出哲学家名称。")
        data["routes"]["测试类别"]["sections"]["what_is_it"] = (
            "【作者是谁】给出哲学家名称。")
        from tests._prompt_authority import project_route_fields_to_variant
        project_route_fields_to_variant(data, "测试类别", "测试类别")
        settings = Settings(data)
        composed = compose_prompt(settings.intent("测试类别"), settings)
        self.assertIn("what_is_it：给出哲学家名称。", composed.prompt,
                      "字段写作要求（纯文案，不带【】包装）必须发给模型")
        self.assertNotIn("【作者是谁】", composed.prompt)

    def test_all_edited_sections_reach_request_in_field_order(self):
        data = _data_with_category()
        _set_requirement(data, "what_is_it", "作者是谁")
        _set_requirement(data, "background", "给出哲学家名称")
        data["routes"]["测试类别"]["sections"]["what_is_it"] = "【A】作者是谁"
        data["routes"]["测试类别"]["sections"]["background"] = "【B】给出哲学家名称"
        from tests._prompt_authority import project_route_fields_to_variant
        project_route_fields_to_variant(data, "测试类别", "测试类别")
        settings = Settings(data)
        composed = compose_prompt(settings.intent("测试类别"), settings)
        self.assertIn("what_is_it：作者是谁", composed.prompt)
        self.assertIn("background：给出哲学家名称", composed.prompt)
        self.assertLess(composed.prompt.index("what_is_it："),
                        composed.prompt.index("background："))

    def test_no_duplicate_when_main_prompt_already_has_text(self):
        data = _data_with_category()
        text = "【作者是谁】给出哲学家名称。"
        _set_requirement(data, "what_is_it", "给出哲学家名称。")
        data["routes"]["测试类别"]["sections"]["what_is_it"] = text
        data["route_prompts"]["测试类别"] = "你是专家。\n" + text
        from tests._prompt_authority import project_route_fields_to_variant
        project_route_fields_to_variant(data, "测试类别", "测试类别")
        settings = Settings(data)
        composed = compose_prompt(settings.intent("测试类别"), settings)
        self.assertEqual(composed.prompt.count(text), 1)


if __name__ == "__main__":
    unittest.main()
