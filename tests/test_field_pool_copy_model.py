"""乙方案（2026-12-09）：背景=只读公共池，勾选=复制描述符，改结构只改本类别。

固化张哥最终拍板：生成结构由背景定义、修改结构由各自类别定义。
决策模型路由分配因此有实际意义——同一字段在不同类别可长成不同结构。
"""
from __future__ import annotations

import copy

import pytest

from clipllm02.cards import (bg_enable_field, bg_edit_field_structure,
                             bg_move_field, bg_insert_field,
                             CardValidationError)
from clipllm02.template_pack import resolve_effective_template


SCOPE_A = "query_method:latin"
SCOPE_B = "query_method:history"


def _data() -> dict:
    """背景公共池含 title(text) 与 evidence(list)；两个类别变体初始为空表。"""
    return {
        "freeform_template": {
            "prompt": "背景",
            "fields": [
                {"name": "title", "type": "text",
                 "display_instruction": "标题"},
                {"name": "evidence", "type": "list",
                 "items": {"type": "object",
                           "properties": {"source": {"type": "text"}}},
                 "display_instruction": "证据"},
            ],
            "sections": {},
            "default_fields": ["title", "evidence"],
            "variants": {
                SCOPE_A: {"fields": []},
                SCOPE_B: {"fields": []},
            },
        },
        "routes": {},
    }


def test_new_category_empty_table_not_generic_fallback():
    """新类别显式空表 → 有效字段为空，不回落到通用默认字段。"""
    eff = resolve_effective_template(_data(), SCOPE_A)
    assert eff["fields"] == []
    assert eff["json_schema"]["properties"] == {}


def test_enable_field_copies_descriptor_from_background():
    """勾选字段 = 从背景复制一份完整描述符到本类别变体。"""
    out = bg_enable_field(_data(), SCOPE_A, "evidence")
    eff = resolve_effective_template(out, SCOPE_A)
    assert [f["name"] for f in eff["fields"]] == ["evidence"]
    assert eff["fields"][0]["items"]["type"] == "object"
    # 变体里存的是完整副本，不是名字
    var = out["freeform_template"]["variants"][SCOPE_A]
    assert isinstance(var["fields"][0], dict)
    assert var["fields"][0]["name"] == "evidence"


def test_edit_structure_only_touches_this_category():
    """改 A 类别的 title 结构为 code；背景与 B 类别不受影响。"""
    out = bg_enable_field(_data(), SCOPE_A, "title")
    out = bg_enable_field(out, SCOPE_B, "title")
    out = bg_edit_field_structure(out, SCOPE_A, "title", "code")

    a = resolve_effective_template(out, SCOPE_A)["fields"][0]
    b = resolve_effective_template(out, SCOPE_B)["fields"][0]
    bg = next(f for f in out["freeform_template"]["fields"]
              if f["name"] == "title")
    assert a["type"] == "code"
    assert b["type"] == "text"      # B 类别不受影响
    assert bg["type"] == "text"     # 背景公共池不受影响


def test_reorder_uses_descriptor_copies():
    """排序基于描述符副本，不把副本打回字符串。"""
    out = bg_enable_field(_data(), SCOPE_A, "title")
    out = bg_enable_field(out, SCOPE_A, "evidence")
    out = bg_move_field(out, SCOPE_A, "evidence", -1)
    var = out["freeform_template"]["variants"][SCOPE_A]
    assert [f["name"] for f in var["fields"]] == ["evidence", "title"]
    assert all(isinstance(f, dict) for f in var["fields"])


def _pool_with_object() -> dict:
    """背景公共池含一个 object 字段 detail（带 source 子字段）。"""
    data = _data()
    data["freeform_template"]["fields"].append({
        "name": "detail", "type": "object",
        "children": [{"name": "source", "type": "text"}],
    })
    return data


def test_insert_field_at_top_level_index():
    """在顶层指定位置插入新字段副本。"""
    out = bg_enable_field(_data(), SCOPE_A, "title")
    out = bg_insert_field(out, SCOPE_A, "evidence", index=0)
    var = out["freeform_template"]["variants"][SCOPE_A]
    assert [f["name"] for f in var["fields"]] == ["evidence", "title"]


def test_insert_field_into_object_subtree():
    """把新字段插进某 object 字段的 children 子树，仅本类别受影响。"""
    data = _pool_with_object()
    # 新字段先在背景公共池定义一次（"新建字段"动作），再插到子树
    from clipllm02.template_pack import set_template_pack
    data = set_template_pack(data, None,
                             descriptor={"name": "note", "type": "text"})
    out = bg_enable_field(data, SCOPE_A, "detail")
    out = bg_insert_field(out, SCOPE_A, "note", parent="detail", index=1)
    eff = resolve_effective_template(out, SCOPE_A)
    detail = next(f for f in eff["fields"] if f["name"] == "detail")
    assert [c["name"] for c in detail["children"]] == ["source", "note"]
    # 背景公共池的 detail 未被改动
    bg_detail = next(f for f in out["freeform_template"]["fields"]
                     if f["name"] == "detail")
    assert [c["name"] for c in bg_detail["children"]] == ["source"]


def test_insert_field_rejects_missing_parent():
    with pytest.raises(CardValidationError):
        bg_insert_field(_data(), SCOPE_A, "note", parent="不存在")


def test_input_not_mutated():
    data = _data()
    before = copy.deepcopy(data)
    bg_enable_field(data, SCOPE_A, "title")
    assert data == before
