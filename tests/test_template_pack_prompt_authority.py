"""Task 5：compose_prompt 的字段/正文/写作要求来自 template_pack 有效模板。

12-08 定案：自由模板（顶层全局背景 + variants）是提示词唯一事实源；
routes[rid].fields/sections/prompt 降级为迁移期只读投影，绝不参与组装。
"""
from __future__ import annotations

from clipllm02 import compose_prompt
from clipllm02.settings import Settings, load_defaults
from clipllm02.template_pack import set_template_pack


def _fixture():
    data = load_defaults().as_dict()
    intent = next(i for i in Settings(data).intents if i.id == "zh.legacy")
    return data, intent


def test_variant_field_and_writing_requirement_reach_prompt():
    """Step 1：variant 启用的字段与改写的写作要求进入提示词，routes 投影不出现。"""
    data, intent = _fixture()
    data["routes"]["中文词语"]["fields"] = [
        {"name": "投影幽灵字段", "type": "text"}]
    data = set_template_pack(
        data, f"query_method:中文词语",
        fields=["what_is_it"],
        sections={"what_is_it": "变体专属写作要求XYZ"},
    )
    c = compose_prompt(intent, Settings(data))
    assert "变体专属写作要求XYZ" in c.prompt
    assert "投影幽灵字段" not in c.prompt
    assert "投影幽灵字段" not in c.fields


def test_route_fields_never_authoritative_without_variant():
    """无 variant 时启用表来自背景 default_fields，而不是 routes 投影。"""
    data, intent = _fixture()
    data["routes"]["中文词语"]["fields"] = [
        {"name": "投影幽灵字段2", "type": "text"}]
    c = compose_prompt(intent, Settings(data))
    assert "投影幽灵字段2" not in c.prompt
    assert "投影幽灵字段2" not in c.fields
    assert "title" in c.fields


def test_category_scope_overrides_query_method_scope():
    """更细的 scope 覆盖更粗的 scope（字段表整层替换）。"""
    data, intent = _fixture()
    base = f"query_method:中文词语"
    child = base + "/category:中文词语"
    data = set_template_pack(data, base, fields=["what_is_it"],
                             sections={"what_is_it": "查询方式层要求"})
    data = set_template_pack(data, child, fields=["structure"],
                             sections={"structure": "类别层要求"})
    c = compose_prompt(intent, Settings(data), scope=child)
    assert "类别层要求" in c.prompt
    assert "查询方式层要求" not in c.prompt
    assert "structure" in c.fields
    assert "what_is_it" not in c.fields


def test_variant_prompt_is_used_when_no_route_prompt():
    """variant 的 prompt 槽进入正文（无 intent override / route_prompts 时）。"""
    data, intent = _fixture()
    data["route_prompts"] = {}
    data["routes"]["中文词语"]["prompt"] = ""
    data = set_template_pack(data, f"query_method:中文词语",
                             prompt="变体正文：{custom_instruction}")
    c = compose_prompt(intent, Settings(data))
    assert "变体正文" in c.prompt


def test_freeform_prompt_uses_default_fields_not_whole_background():
    """自由输入也走有效模板：默认只启用 default_fields，不发全量背景。"""
    from clipllm02.prompts import freeform_prompt
    data, _ = _fixture()
    tpl = data["freeform_template"]
    assert len(tpl["fields"]) > len(tpl["default_fields"])
    c = freeform_prompt("解释欧式空间", settings=Settings(data))
    assert set(c.fields) == set(tpl["default_fields"])
