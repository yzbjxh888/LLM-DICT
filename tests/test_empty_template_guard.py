"""空模板守卫：票47 后正文统一来自 freeform_template 唯一权威。

票47：原断言 X「路由 prompt 与查询方式 override 同时为空应被 validate 拦下」
已废弃，改为 Y「权威正文非空时，派生路由与 override 都为空是合法的，且该
权威正文仍进入实际请求」。理由：正文唯一事实源是 freeform_template.prompt，
出厂默认非空；路由/override 自身为空不再是第二套事实源缺失。
其余三条守卫（override 有值、路由有值、出厂配置无误报）保持不变。
"""
import json
import unittest

from clipllm02 import Settings, load_defaults, validate
from clipllm02 import settings as settings_mod
from clipllm02.prompts import compose_prompt


def _empty_template_data():
    data = load_defaults().as_dict()
    b = dict(data["decision_model_categories"])
    b["哲学术语"] = "哲学术语判别描述"
    out, errors = settings_mod.apply_decision_model_json(
        data, json.dumps(b, ensure_ascii=False))
    assert errors == []
    out["route_prompts"]["哲学术语"] = ""
    out["routes"]["哲学术语"]["prompt"] = ""
    return out


class TestEmptyTemplateGuard(unittest.TestCase):
    def test_empty_route_and_empty_override_still_use_canonical_body(self):
        data = _empty_template_data()
        settings = Settings(data)
        errors = validate(settings)
        self.assertFalse(any("同时为空" in e.message for e in errors),
                         f"票47：权威正文非空时同时为空合法，实际错误："
                         f"{[e.message for e in errors]}")
        self.assertEqual(errors, [])

        canonical = str(data["freeform_template"]["prompt"])
        self.assertTrue(canonical.strip(), "夹具必须带非空权威正文")
        intent = settings.intent("哲学术语")
        assert intent is not None, "夹具必须派生出哲学术语查询方式"
        composed = compose_prompt(intent, settings)
        # 正文来自权威：即使路由与 override 都空，用户仍拿到完整的解析指令。
        self.assertIn(canonical.splitlines()[0].strip(), composed.prompt)
        self.assertIn("请按用户描述生成解析", composed.prompt)

    def test_query_override_present_is_ok(self):
        data = _empty_template_data()
        for item in data["intents"]:
            if isinstance(item, dict) and item.get("id") == "哲学术语":
                item["prompt_override"] = "你是哲学术语专家，请解释概念。"
        self.assertEqual(validate(Settings(data)), [])

    def test_route_prompt_present_is_ok(self):
        data = _empty_template_data()
        data["routes"]["哲学术语"]["prompt"] = "路由自带的出厂正文"
        self.assertEqual(validate(Settings(data)), [])

    def test_factory_config_has_no_false_positive(self):
        # 出厂配置里 route_prompts 多为空，但路由自带 prompt，不得误报
        self.assertEqual(validate(load_defaults()), [])


if __name__ == "__main__":
    unittest.main()
