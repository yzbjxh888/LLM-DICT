"""字段写作要求：只发纯要求给模型；sections 按 fields 顺序显示（TDD red→green）。
票32：fields 为 FieldDescriptor，字段名经 field_names 读取。
票47：派生路由不再自带通用字段。夹具把 what_is_it/structure/examples 的
写作要求写进用户编辑的 FieldDescriptor.display_instruction；sections 仅用于
模拟设置页的【】/注释包装与显式清空。断言语义不变。
"""
import json
import unittest

from clipllm02 import Settings, load_defaults
from clipllm02 import settings as settings_mod
from clipllm02.field_descriptor import field_names
from clipllm02.prompts import compose_prompt


def _data():
    data = load_defaults().as_dict()
    b = dict(data["decision_model_categories"])
    b["测试类别"] = "测试类别判别描述"
    out, errors = settings_mod.apply_decision_model_json(
        data, json.dumps(b, ensure_ascii=False))
    assert errors == []
    # 票47：用户编辑的字段描述对象是写作要求权威来源。
    out["routes"]["测试类别"]["fields"] = [
        {"name": "what_is_it", "type": "text",
         "display_instruction": "一句话说清输入是什么。"},
        {"name": "structure", "type": "list",
         "display_instruction": "分点列出组成部分及相互关系。"},
        {"name": "examples", "type": "list",
         "display_instruction": "至少两个具体例子。"},
    ]
    return out


class PromptGuidanceClean(unittest.TestCase):
    def test_no_bracket_or_note_wrapper_sent_to_model(self):
        data = _data()
        data["routes"]["测试类别"]["sections"]["what_is_it"] = (
            "【它是什么】（注释：一句话说清这是什么、属于哪个领域。）")
        from tests._prompt_authority import project_route_fields_to_variant
        project_route_fields_to_variant(data, "测试类别", "测试类别")
        settings = Settings(data)
        prompt = compose_prompt(settings.intent("测试类别"), settings).prompt
        self.assertIn("what_is_it：一句话说清这是什么、属于哪个领域。", prompt)
        self.assertNotIn("【它是什么】", prompt)
        self.assertNotIn("（注释：", prompt)

    def test_placeholder_title_stripped(self):
        data = _data()
        data["routes"]["测试类别"]["sections"]["structure"] = (
            "【（填写显示标题，如：内部结构）】（注释：分点列出组成部分及相互关系）")
        from tests._prompt_authority import project_route_fields_to_variant
        project_route_fields_to_variant(data, "测试类别", "测试类别")
        settings = Settings(data)
        prompt = compose_prompt(settings.intent("测试类别"), settings).prompt
        self.assertIn("structure：分点列出组成部分及相互关系", prompt)
        self.assertNotIn("填写显示标题", prompt)

    def test_empty_section_skipped(self):
        data = _data()
        # sections 显式空串表示用户清空该格，必须压掉该字段写作要求。
        data["routes"]["测试类别"]["sections"]["examples"] = ""
        from tests._prompt_authority import project_route_fields_to_variant
        project_route_fields_to_variant(data, "测试类别", "测试类别")
        settings = Settings(data)
        prompt = compose_prompt(settings.intent("测试类别"), settings).prompt
        # 契约清单渲染为 "examples(list)：..."，故本断言只查写作要求行。
        self.assertNotIn("examples：", prompt)


class SectionsFollowFieldOrder(unittest.TestCase):
    def test_route_template_json_orders_sections_by_fields(self):
        data = _data()
        pack = data["routes"]["测试类别"]
        # 编辑区 route_template_json 仍按字段名字符串给 sections 排序。
        names = list(field_names(pack["fields"]))
        pack["fields"] = names
        pack["sections"] = {k: f"【{k}】说明" for k in reversed(names[1:])}
        text = settings_mod.route_template_json(data, "测试类别")
        out = json.loads(text)
        self.assertEqual(list(out["sections"]), list(field_names(pack["fields"])[1:]))


if __name__ == "__main__":
    unittest.main()
