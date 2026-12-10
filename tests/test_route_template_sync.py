"""Ticket 06 gate tests: one-way route/template sync (T025-T029).

RED first: no route_registry/route_template_sync API, no default prompt
injection, no json_writeback_forbidden guard. All tests use in-memory dicts;
no network and no UI.

票32 改写：夹具 fields 从字符串数组改为 FieldDescriptor 描述对象；用 field_names
读取名字序列。保留“新增路由注入默认提示词”的全部语义，并补老格式兼容读取门。
"""
import copy
import unittest

from clipllm02 import Settings, load_defaults
from clipllm02 import prompts as prompts_mod
from clipllm02 import settings as settings_mod
from clipllm02.field_descriptor import field_names, normalize_fields

DEFAULT_PROMPT = getattr(
    prompts_mod, "GENERIC_TEMPLATE", {}).get("prompt", "__missing_generic_template__")


class TestT026RegistryIsSingleSource(unittest.TestCase):
    def setUp(self):
        self.settings = load_defaults()

    def test_settings_exposes_route_registry(self):
        fn = getattr(self.settings, "route_registry", None)
        self.assertIsNotNone(fn, "Settings must expose route_registry")
        self.assertEqual(set(fn()), set(self.settings.enabled_route_ids()))

    def test_add_route_syncs_template(self):
        fn = getattr(settings_mod, "sync_route_templates", None)
        self.assertIsNotNone(fn, "settings.py must expose sync_route_templates")
        data = self.settings.as_dict()
        data["routes"]["my_route"] = {
            "id": "my_route", "label": "我的路由", "enabled": True,
            "query_type": "general",
            # 票32 旧："fields": ["title", "answer"]（字符串数组）。
            # 票32 新：两个 FieldDescriptor 对象，name 仍是 title/answer 且顺序不变；
            # 注入默认提示词的条件（routes 新增 + route_prompts 为空）完全没变，语义等价。
            "fields": [
                {"name": "title", "type": "text", "display_instruction": "输入的简短标题"},
                {"name": "answer", "type": "text", "display_instruction": "读者的答案"},
            ],
            "prompt": "", "sections": {},
        }
        out = fn(data)
        self.assertIn("my_route", out["route_prompts"])
        self.assertIn(DEFAULT_PROMPT, out["route_prompts"]["my_route"])
        # 票32 新增门：字段描述对象的 name 序列仍是 title/answer，
        # 形状变化不得改变路由注册表里“这条路由有哪些字段”的语义。
        self.assertEqual(list(field_names(out["routes"]["my_route"]["fields"])),
                         ["title", "answer"])
        # 票32 兼容门（验收项 3）：老字符串数组调用方按 text 读成描述对象、不崩；
        # 名字序列不变，保证旧调用方仍能沿用同一字段契约。
        legacy_fields = ["title", "answer"]
        self.assertEqual(list(field_names(legacy_fields)), ["title", "answer"])
        self.assertEqual([f["type"] for f in normalize_fields(legacy_fields)],
                         ["text", "text"])

    def test_delete_route_removes_template(self):
        fn = getattr(settings_mod, "sync_route_templates", None)
        self.assertIsNotNone(fn)
        data = self.settings.as_dict()
        data["routes"].pop("英语单词")
        out = fn(data)
        self.assertNotIn("英语单词", out.get("route_prompts", {}))


class TestT028DefaultPrompt(unittest.TestCase):
    def test_new_template_gets_default_prompt(self):
        fn = getattr(prompts_mod, "new_template_prompt", None)
        self.assertIsNotNone(fn, "prompts.py must expose new_template_prompt")
        self.assertEqual(fn(), DEFAULT_PROMPT)

    def test_default_prompt_constant_in_settings(self):
        self.assertEqual(getattr(settings_mod, "NEW_TEMPLATE_DEFAULT_PROMPT", None),
                         DEFAULT_PROMPT)


class TestT025NoJsonWriteback(unittest.TestCase):
    def test_edit_template_does_not_change_registry(self):
        fn = getattr(settings_mod, "apply_template_edit", None)
        self.assertIsNotNone(fn, "settings.py must expose apply_template_edit")
        settings = load_defaults()
        before = list(settings.route_registry())
        result = fn(settings, "英语单词", "改过的模板")
        after = list(result.route_registry())
        self.assertEqual(after, before, "route_registry must never be written back")
        self.assertEqual(result.route_prompts["英语单词"], "改过的模板")

    def test_json_writeback_forbidden_flag(self):
        flag = getattr(settings_mod, "JSON_WRITEBACK_FORBIDDEN", None)
        self.assertIs(flag, True)
        fn = getattr(settings_mod, "assert_no_json_writeback", None)
        self.assertIsNotNone(fn)
        before = copy.deepcopy(load_defaults().as_dict())
        fn(before, {"route_prompts": {"英语单词": "changed"}})
        # 票32：两端都来自 load_defaults()，fields 变描述对象后仍是同一份深比较数据；
        # 断言原样保留即可继续检测“模板编辑回写 routes”的语义，无需改写。
        self.assertEqual(before["routes"], load_defaults().as_dict()["routes"])

    def test_validation_flags_template_without_route(self):
        data = load_defaults().as_dict()
        data.setdefault("route_prompts", {})["orphan_route"] = DEFAULT_PROMPT
        errors = settings_mod.validate(Settings(data))
        self.assertTrue(any(e.tab == "prompts" for e in errors),
                        "template without a route must be reported")
