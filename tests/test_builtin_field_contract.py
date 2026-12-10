"""出厂字段声明必须和写作要求同构：RED 先于 spec 修复。

ChatGPT 审读指出的类型冲突：concepts/relations/evidence 等字段写
"严格输出对象数组"，字段卡却声明 type=text；大量 list 字段没有 items，
输出契约因此无法约束元素结构。本测试只读出厂 spec，不依赖运行时配置。
"""
from __future__ import annotations

import json
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# 明确要求"对象数组/短数组"且此前声明为 text 的字段（不含 identification：
# 用户 2026-12-07 对该字段另有待执行的格式决策，本次不动）。
OBJECT_ARRAY_FIELDS = {
    ("中文句解", "concepts"): ("name", "explanation"),
    ("中文句解", "relations"): ("name", "relation", "description"),
    ("中文答疑", "evidence"): ("claim", "basis", "supports"),
    ("中文段落", "premises"): ("name", "explanation"),
    ("中文段落", "assumptions"): ("name", "explanation"),
    ("LaTeX 公式", "structure"): ("part", "role", "note", "link"),
    ("LaTeX 公式", "derivation"): ("step", "justification"),
    ("LaTeX 公式", "behavior"): ("condition", "result"),
    ("LaTeX 公式", "applications"): ("field", "use"),
    ("代码", "io"): ("name", "kind", "meaning"),
    ("代码", "subgoals"): ("goal", "code", "note"),
    ("代码", "trace"): ("after_step", "state", "value"),
    ("代码", "example"): ("input", "expected"),
    ("通用解析", "perspectives"): ("perspective", "claim", "evidence", "relation"),
    ("化学物质", "micro"): ("particle", "structure", "explanation"),
    ("化学物质", "macro"): ("property", "condition", "value"),
    ("化学物质", "bridge"): ("level_a", "level_b", "link"),
}
STRING_ARRAY_FIELDS = {
    ("中文答疑", "key_points"), ("中文段落", "key_points"),
    ("中文段落", "anchors"), ("代码", "anchors"),
    ("通用解析", "caveats"), ("化学物质", "safety"), ("化学物质", "uses"),
}
# 已有 list 声明但同样要求对象数组的字段：补 items 才算真正有契约。
EXISTING_OBJECT_ARRAYS = {
    ("英语单词", "definitions"): ("pos", "meaning", "cue"),
    ("英语单词", "examples"): ("en", "cn"),
    ("英语短语", "examples"): ("en", "cn"),
    ("中文词语", "neighbors"): ("concept", "relation", "axis", "boundary", "mistake"),
    ("中文词语", "examples"): ("cn", "demonstrates", "swap"),
    ("LaTeX 公式", "symbols"): ("symbol", "explanation"),
    ("通用解析", "examples"): ("scenario", "case", "use"),
}


def _spec():
    return json.loads((ROOT / "spec/builtin_settings.json").read_text(encoding="utf-8"))


def _field(routes, rid, name):
    return next(f for f in routes[rid]["fields"] if f.get("name") == name)


class TestBuiltinFieldContract(unittest.TestCase):
    def setUp(self):
        self.routes = _spec()["routes"]

    def test_object_array_fields_are_list_with_propertied_items(self):
        for (rid, name), keys in OBJECT_ARRAY_FIELDS.items():
            with self.subTest(field=f"{rid}/{name}"):
                f = _field(self.routes, rid, name)
                self.assertEqual(f.get("type"), "list")
                items = f.get("items") or {}
                self.assertEqual(items.get("type"), "object")
                self.assertEqual(set(items.get("properties") or {}), set(keys))

    def test_string_array_fields_are_list_with_string_items(self):
        for rid, name in STRING_ARRAY_FIELDS:
            with self.subTest(field=f"{rid}/{name}"):
                f = _field(self.routes, rid, name)
                self.assertEqual(f.get("type"), "list")
                self.assertEqual((f.get("items") or {}).get("type"), "string")

    def test_existing_object_arrays_declare_element_shape(self):
        for (rid, name), keys in EXISTING_OBJECT_ARRAYS.items():
            with self.subTest(field=f"{rid}/{name}"):
                items = _field(self.routes, rid, name).get("items") or {}
                self.assertEqual(items.get("type"), "object")
                self.assertEqual(set(items.get("properties") or {}), set(keys))

    def test_no_positive_array_wording_is_declared_as_text(self):
        """正向写"输出对象数组/短数组"却声明 text，是最直接的冲突。"""
        for rid, pack in self.routes.items():
            secs = pack.get("sections") or {}
            for f in pack.get("fields") or []:
                own = str(f.get("display_instruction") or "") + " " \
                      + str(secs.get(f.get("name")) or "")
                if "严禁对象数组" in own or "不写成短数组" in own:
                    continue
                positive = bool(re.search(r"(严格输出|输出|按).{0,6}对象数组|短数组|短字符串数组", own))
                if positive and f.get("name") != "identification":
                    self.assertNotEqual(f.get("type"), "text",
                                        f"{rid}/{f.get('name')} 写作要求与类型冲突")


if __name__ == "__main__":
    unittest.main()
