"""Task 4：template_pack 唯一读写口 + 三层 variants 合并契约测试。

TDD 顺序：先写断言 → 跑 RED → 最小实现 → 跑 GREEN。
按 12-08 权威定案：背景是唯一事实源，variants 只存 prompt / 启用字段表 /
写作要求覆盖，禁止覆盖结构；字段名表引用背景描述符，不复制。
"""
from __future__ import annotations

import copy

import pytest

from clipllm02.template_pack import (resolve_effective_template,
                                     set_template_pack)


SCOPE_QM = "query_method:qa"
SCOPE_CAT = "query_method:qa/category:chem"
SCOPE_CHILD = "query_method:qa/category:chem/child:equation"


def _mother() -> dict:
    return {
        "prompt": "全局背景正文",
        "fields": [
            {"name": "title", "type": "text", "display_instruction": "标题"},
            {"name": "answer", "type": "text", "display_instruction": "答案"},
            {"name": "evidence", "type": "list",
             "items": {"type": "object", "properties": {"source": {"type": "text"}}},
             "display_instruction": "证据"},
        ],
        "sections": {"title": "背景写标题", "answer": "背景写答案"},
        "default_fields": ["title", "answer"],
        "variants": {},
    }


def _data_with(*packs) -> dict:
    data = {"freeform_template": _mother()}
    for scope, override in packs:
        data["freeform_template"]["variants"][scope] = override
    return data


# --- 三层覆盖优先级 ---

def test_prompt_precedence_child_over_category_over_query_over_background():
    data = _data_with(
        (SCOPE_QM, {"prompt": "查询方式提示词"}),
        (SCOPE_CAT, {"prompt": "类别提示词"}),
        (SCOPE_CHILD, {"prompt": "子项提示词"}),
    )
    assert resolve_effective_template(data, SCOPE_CHILD)["prompt"] == "子项提示词"
    assert resolve_effective_template(data, SCOPE_CAT)["prompt"] == "类别提示词"
    assert resolve_effective_template(data, SCOPE_QM)["prompt"] == "查询方式提示词"
    assert resolve_effective_template(data, "query_method:other")["prompt"] == "全局背景正文"


def test_prompt_empty_falls_back_to_nearest_nonempty():
    data = _data_with(
        (SCOPE_QM, {"prompt": "查询方式提示词"}),
        (SCOPE_CAT, {"prompt": ""}),
        (SCOPE_CHILD, {"prompt": None}),
    )
    assert resolve_effective_template(data, SCOPE_CHILD)["prompt"] == "查询方式提示词"


# --- 有效字段表：取最靠近，描述符从背景按名取 ---

def test_fields_take_nearest_scope_and_descriptors_from_background():
    data = _data_with(
        (SCOPE_QM, {"fields": ["title"]}),
        (SCOPE_CAT, {"fields": ["answer", "evidence"]}),
    )
    eff = resolve_effective_template(data, SCOPE_CHILD)
    names = [f["name"] for f in eff["fields"]]
    assert names == ["answer", "evidence"]  # 子项继承类别，不用查询方式的
    # 描述符来自背景，含 items 结构，不在 variant 里复制
    evidence = next(f for f in eff["fields"] if f["name"] == "evidence")
    assert evidence["items"]["type"] == "object"


def test_fields_fall_back_to_default_fields():
    data = _mother_data()
    eff = resolve_effective_template(data, SCOPE_QM)
    assert [f["name"] for f in eff["fields"]] == ["title", "answer"]


def _mother_data():
    return {"freeform_template": _mother()}


def test_missing_default_fields_falls_back_to_all_background_fields():
    """老配置没有 default_fields 时视为不限制（不返回空字段表）。"""
    data = _mother_data()
    del data["freeform_template"]["default_fields"]
    eff = resolve_effective_template(data, SCOPE_QM)
    assert [f["name"] for f in eff["fields"]] == ["title", "answer", "evidence"]


# --- sections 逐层合并 + 嵌套路径 ---

def test_sections_layered_merge_more_specific_wins():
    data = _data_with(
        (SCOPE_QM, {"sections": {"title": "查询方式写标题", "answer": "查询方式写答案"}}),
        (SCOPE_CAT, {"sections": {"title": "类别写标题"}}),
    )
    sections = resolve_effective_template(data, SCOPE_CAT)["sections"]
    assert sections["title"] == "类别写标题"
    assert sections["answer"] == "查询方式写答案"


def test_nested_dotted_path_section_preserved():
    data = _data_with(
        (SCOPE_CAT, {"sections": {"evidence.source": "必须给出处"}}),
    )
    sections = resolve_effective_template(data, SCOPE_CAT)["sections"]
    assert sections["evidence.source"] == "必须给出处"
    assert sections["title"] == "背景写标题"  # 背景打底不被冲掉


# --- 乙方案（2026-12-09）：变体内描述符副本自带结构，改结构只改本类别 ---

def test_variant_descriptor_copy_owns_its_structure():
    """勾选=从背景复制描述符到变体；改副本结构只影响本作用域，背景不动。"""
    copy_fields = [{"name": "title", "type": "code", "enum": ["x"]}]
    data = _data_with((SCOPE_CAT, {"fields": copy_fields}))
    eff = resolve_effective_template(data, SCOPE_CAT)
    title = next(f for f in eff["fields"] if f["name"] == "title")
    assert title["type"] == "code"  # 变体副本自带结构，生效
    assert title["enum"] == ["x"]
    # 背景原始描述符未被改写
    bg_title = next(f for f in data["freeform_template"]["fields"]
                    if f["name"] == "title")
    assert bg_title["type"] == "text"
    assert "enum" not in bg_title
    # 另一个作用域不受影响
    other = resolve_effective_template(data, SCOPE_QM)
    other_title = next(f for f in other["fields"] if f["name"] == "title")
    assert other_title["type"] == "text"


def test_string_field_still_references_background():
    """兼容旧配置：字符串元素仍从背景按名取描述符。"""
    data = _data_with((SCOPE_CAT, {"fields": ["title"]}))
    eff = resolve_effective_template(data, SCOPE_CAT)
    title = eff["fields"][0]
    assert title["type"] == "text"


def test_empty_variant_fields_does_not_fall_back_to_default():
    """新类别空表：variant.fields=[] 必须保持空，不回落到八字段通用模板。"""
    data = _data_with((SCOPE_QM, {"fields": []}))
    eff = resolve_effective_template(data, SCOPE_QM)
    assert eff["fields"] == []


# --- json_schema 由有效字段生成 ---

def test_json_schema_generated_from_effective_fields():
    data = _data_with((SCOPE_CAT, {"fields": ["answer"]}))
    eff = resolve_effective_template(data, SCOPE_CAT)
    assert set(eff["json_schema"]["properties"]) == {"answer"}


# --- 写入分层 ---

def test_set_pack_writes_variant_without_touching_background():
    data = _mother_data()
    out = set_template_pack(data, SCOPE_CAT,
                            prompt="类别提示词", fields=["title"],
                            sections={"title": "类别写标题"})
    assert out["freeform_template"]["variants"][SCOPE_CAT] == {
        "prompt": "类别提示词", "fields": ["title"],
        "sections": {"title": "类别写标题"}}
    # 背景完全没变
    assert out["freeform_template"]["prompt"] == "全局背景正文"
    assert [f["name"] for f in out["freeform_template"]["fields"]] == [
        "title", "answer", "evidence"]


def test_set_pack_does_not_mutate_input():
    data = _mother_data()
    before = copy.deepcopy(data)
    set_template_pack(data, SCOPE_CAT, fields=["title"])
    assert data == before


def test_set_pack_descriptor_writes_background():
    data = _mother_data()
    new = {"name": "concepts", "type": "list",
           "items": {"type": "object", "properties": {"label": {"type": "text"}}}}
    out = set_template_pack(data, None, descriptor=new)
    names = [f["name"] for f in out["freeform_template"]["fields"]]
    assert "concepts" in names
    # 同名覆盖背景里的描述符（结构改动写背景）
    changed = {"name": "title", "type": "code"}
    out2 = set_template_pack(data, None, descriptor=changed)
    title = next(f for f in out2["freeform_template"]["fields"] if f["name"] == "title")
    assert title["type"] == "code"


def test_set_pack_rejects_unknown_field_reference():
    data = _mother_data()
    with pytest.raises(ValueError, match="背景"):
        set_template_pack(data, SCOPE_CAT, fields=["不存在的字段"])


def test_set_pack_rejects_invalid_descriptor():
    data = _mother_data()
    with pytest.raises(ValueError):
        set_template_pack(data, None, descriptor={"name": "bad", "type": "不合法"})
