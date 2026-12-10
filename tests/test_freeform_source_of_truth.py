"""票 47：自由模板单一事实源 —— Task A1/A2/A3/A6 契约测试。

TDD 顺序：先写断言→跑 RED→最小实现→跑 GREEN。
"""
from __future__ import annotations

import copy

import pytest

from clipllm02.prompts import freeform_prompt
from clipllm02.settings import (Settings, load_defaults,
                                migrate_freeform_template)


def _migrated(data: dict) -> dict:
    return migrate_freeform_template(copy.deepcopy(data))


def test_freeform_template_is_canonical():
    """A1：出厂配置必须带唯一权威对象，prompt 含插值点，字段与 sections 对齐。"""
    tpl = load_defaults().data["freeform_template"]
    assert "{custom_instruction}" in tpl["prompt"]
    assert isinstance(tpl["fields"], list) and tpl["fields"]
    assert set(tpl["sections"]) == {f["name"] for f in tpl["fields"]}


def test_migration_imports_legacy_fields_once():
    """A2：老配置一次性导入，且幂等；用户已有权威对象绝不覆盖。"""
    data = {"routes": {"中文词语": {"fields": [
                {"name": "新字段", "type": "list"}]}},
            "route_prompts": {"中文词语": "用户写的提示词"}}
    out = _migrated(data)
    assert out["freeform_template"]["fields"][0]["name"] == "新字段"
    assert out["freeform_template"]["prompt"] == "用户写的提示词"
    out2 = _migrated(out)
    assert out2 == out  # 幂等
    # 用户已有权威值时再迁移不动
    existing = _migrated(out)
    existing["freeform_template"]["fields"][0]["name"] = "用户改过的字段"
    assert _migrated(existing)["freeform_template"]["fields"][0]["name"] == "用户改过的字段"


def test_migration_missing_fields_falls_back_to_default():
    """A2：无 legacy 可导入时回落母模板背景，不抛异常（Task 3 升级）。"""
    out = _migrated({"routes": {}, "route_prompts": {}})
    names = {f["name"] for f in out["freeform_template"]["fields"]}
    assert "title" in names
    assert len(names) > 8, "无 legacy 时回落的是母模板背景，不是三字段兜底"
    assert {"title", "definitions", "what_is_it"} <= names


def test_freeform_contract_uses_edited_fields():
    """A3：自由输入契约读权威字段，不再写死 title/answer/sections。"""
    data = load_defaults().as_dict()
    data["freeform_template"] = {
        "prompt": "{custom_instruction}",
        "fields": [{"name": "新字段", "type": "list"},
                   {"name": "sections", "type": "text"}],
        "sections": {"新字段": "", "sections": ""},
    }
    c = freeform_prompt("解释欧式空间", settings=Settings(data))
    assert "新字段(list)" in c.prompt
    assert "sections(list)" not in c.prompt
    assert c.query_type == "freeform"
    assert c.fields == ("新字段", "sections")


def test_freeform_prompt_body_from_authority():
    """A3：用户在权威对象里改的正文原样进入请求。"""
    data = load_defaults().as_dict()
    data["freeform_template"]["prompt"] = "这是用户改过的正文：{custom_instruction}"
    c = freeform_prompt("随便", settings=Settings(data))
    assert "这是用户改过的正文：随便" in c.prompt


def test_compose_prompt_reads_authority_fields():
    """12-08：字段来自自由模板有效视图；routes 投影不再权威。

    用户编辑写入 variant，compose_prompt 按作用域解析背景 + 覆盖层；
    即使 routes[rid].fields 里塞了别的字段，也绝不进入提示词。
    """
    from clipllm02 import compose_prompt
    from clipllm02.template_pack import set_template_pack
    data = load_defaults().as_dict()
    settings = Settings(data)
    intent = next(i for i in settings.intents
                  if (i.primary_route or "") == "中文词语" and not i.prompt_override)
    # 12-09：UI 按模板页选中的 route id 写变体，测试要跟着走同一作用域。
    # 写在 intent.id 上会被 template_route 的出厂变体覆盖（优先级更高）。
    data = set_template_pack(data, f"query_method:中文词语",
                             fields=["what_is_it", "structure"],
                             sections={"what_is_it": "类别卡改过的写作要求"})
    data["routes"]["中文词语"]["fields"] = [
        {"name": "投影幽灵字段", "type": "text"}]
    c = compose_prompt(intent, Settings(data))
    assert intent.primary_route == "中文词语", "夹具必须命中主路由分支"
    assert "类别卡改过的写作要求" in c.prompt
    assert "what_is_it" in c.fields
    assert "投影幽灵字段" not in c.prompt
    assert "投影幽灵字段" not in c.fields


def test_derived_route_has_no_second_template():
    """A4：决策派生只写路由元数据，不再复制第二套字段/提示词。"""
    from clipllm02.settings import sync_decision_model_templates
    data = load_defaults().as_dict()
    previous = copy.deepcopy(data["decision_model_categories"])
    data["decision_model_categories"]["测试新类别"] = "测试判别描述"
    out = sync_decision_model_templates(data, previous_categories=previous)
    pack = out["routes"]["测试新类别"]
    assert not pack.get("fields"), "派生路由不应自带字段副本"
    assert not (out.get("route_prompts") or {}).get("测试新类别"), \
        "派生路由不应注入第二套提示词"


def test_factory_freeform_is_mother_template():
    """Task 3：出厂自由模板即母模板背景——全字段并集 + variants + default_fields。"""
    from clipllm02.settings import default_freeform_template
    tpl = default_freeform_template()
    assert len(tpl["fields"]) > 8, "出厂字段必须超过 GENERIC 八字段"
    assert "variants" in tpl and isinstance(tpl["variants"], dict)
    assert "default_fields" in tpl and isinstance(tpl["default_fields"], list)
    assert tpl["default_fields"], "默认启用表不能为空"
    names = {f["name"] for f in tpl["fields"]}
    assert {"title", "definitions", "what_is_it", "core_meaning",
            "background"} <= names
    for f in tpl["fields"]:
        assert f.get("type") in {"text", "list", "object", "code", "html"}, f
        assert isinstance(f.get("display_instruction"), str) and f["display_instruction"], f


def test_migration_imports_legacy_fields_into_background():
    """Task 3：老配置 routes[*].fields 合并进背景（不覆盖同名），幂等。"""
    data = {
        "routes": {"中文词语": {"fields": [
            {"name": "新字段", "type": "list", "display_instruction": "自定义"},
            {"name": "title", "type": "code", "display_instruction": "用户改过title"},
        ]}},
        "route_prompts": {"中文词语": "用户写的提示词"},
    }
    out = _migrated(data)
    tpl = out["freeform_template"]
    fields = {f["name"]: f for f in tpl["fields"]}
    assert "新字段" in fields, "老配置独有字段进背景"
    assert fields["title"]["type"] == "code", "背景已存在的 title 不覆盖"
    assert tpl["prompt"] == "用户写的提示词"
    assert "variants" in tpl and "default_fields" in tpl
    assert _migrated(out) == out, "幂等"
