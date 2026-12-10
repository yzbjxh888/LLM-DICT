"""Task 7：字段增删改移改走 set_template_pack（背景+variant），不再写 routes。

12-08 定案：routes[rid].fields/sections 是只读投影，字段编辑动作必须写
freeform_template 的背景（结构）与 variants（启用/写作），否则改动不生效。
"""
from __future__ import annotations

import copy
import unittest

from clipllm02 import load_defaults
from clipllm02.field_descriptor import field_names
from clipllm02.studio.web import settings_actions as sa

ROUTE = "中文词语"
SCOPE = f"query_method:{ROUTE}"


def _data():
    return copy.deepcopy(load_defaults().data)


def _bg_names(data):
    return [str(f.get("name")) for f in
            (data.get("freeform_template", {}).get("fields") or [])
            if isinstance(f, dict) and f.get("name")]


def _variant(data, scope=SCOPE):
    return ((data.get("freeform_template", {}).get("variants") or {})
            .get(scope) or {})


def _variant_names(data, scope=SCOPE):
    """乙方案：variant.fields 是描述符副本列表，断言时按 name 提取。"""
    return [str(f.get("name")) for f in _variant(data, scope).get("fields", [])
            if isinstance(f, dict) and f.get("name")]


def _route_fields(data, rid=ROUTE):
    return list(field_names((data.get("routes", {}).get(rid) or {}).get("fields") or []))


class TestFieldActionsWriteBackground(unittest.TestCase):
    def test_add_field_writes_background_and_variant_not_routes(self):
        data = _data()
        before_route = _route_fields(data)
        data = sa.add_item(data, "field", {
            "route_id": ROUTE, "field_id": "task7_new",
            "title": "任务七字段", "question": "是什么？",
        }, selected_id=ROUTE)
        self.assertIn("task7_new", _bg_names(data))
        self.assertIn("task7_new", _variant_names(data))
        self.assertIn("task7_new", _variant(data).get("sections", {}))
        self.assertEqual(_route_fields(data), before_route)

    def test_add_duplicate_field_rejected(self):
        data = _data()
        with self.assertRaises(ValueError):
            sa.add_item(data, "field", {
                "route_id": ROUTE, "field_id": "definition",
                "title": "重复", "question": "",
            }, selected_id=ROUTE)

    def test_edit_writing_requirement_writes_variant_not_routes(self):
        data = _data()
        before_route = _route_fields(data)
        ident = f"{ROUTE}:definition"
        data = sa.update_item(data, "field", ident, {
            "label": "新标题", "question": "改写后的读者问",
        })
        self.assertEqual(_variant(data).get("sections", {}).get("definition"),
                         "【新标题】改写后的读者问")
        self.assertEqual(_route_fields(data), before_route)

    def test_edit_structure_writes_variant_copy_not_background(self):
        """乙方案：改结构只写本类别变体副本，背景公共池与其他类别不动。"""
        data = _data()
        before_route = _route_fields(data)
        ident = f"{ROUTE}:definition"
        data = sa.update_item(data, "field", ident, {
            "type": "object", "children": [{"name": "sub", "type": "text"}],
        })
        # 变体副本结构已改
        copy_desc = next(f for f in _variant(data).get("fields", [])
                         if isinstance(f, dict) and f.get("name") == "definition")
        self.assertEqual(copy_desc.get("type"), "object")
        self.assertEqual([c["name"] for c in copy_desc.get("children", [])], ["sub"])
        # 背景公共池未被改写
        bg = data["freeform_template"]["fields"]
        bg_desc = next(f for f in bg if f.get("name") == "definition")
        self.assertEqual(bg_desc.get("type"), "text")
        self.assertEqual(_route_fields(data), before_route)

    def test_delete_field_writes_variant_not_routes(self):
        data = _data()
        before_route = _route_fields(data)
        # 先建一个作用域字段，再删
        data = sa.add_item(data, "field", {
            "route_id": ROUTE, "field_id": "task7_del",
            "title": "临时", "question": "",
        }, selected_id=ROUTE)
        data = sa.remove_item(data, "field", f"{ROUTE}:task7_del")
        self.assertNotIn("task7_del", _variant_names(data))
        self.assertEqual(_route_fields(data), before_route)

    def test_move_field_reorders_variant_not_routes(self):
        data = _data()
        before_route = _route_fields(data)
        # 建两个字段固定顺序
        for fid in ("task7_a", "task7_b"):
            data = sa.add_item(data, "field", {
                "route_id": ROUTE, "field_id": fid,
                "title": fid, "question": "",
            }, selected_id=ROUTE)
        order = _variant_names(data)
        idx = order.index("task7_a")
        data = sa.move_item(data, "field", f"{ROUTE}:task7_a", 1)
        new_order = _variant_names(data)
        self.assertEqual(new_order[idx], "task7_b")
        self.assertEqual(new_order[idx + 1], "task7_a")
        self.assertEqual(_route_fields(data), before_route)

    def test_explicit_scope_respected(self):
        data = _data()
        custom = "query_method:custom.scope"
        data = sa.add_item(data, "field", {
            "route_id": ROUTE, "field_id": "task7_scoped",
            "title": "指定作用域", "question": "", "scope": custom,
        }, selected_id=ROUTE)
        self.assertIn("task7_scoped", _variant_names(data, custom))


if __name__ == "__main__":
    unittest.main()
