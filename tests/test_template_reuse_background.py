"""新增决策模型类别 = 纯本地复用背景（唯一模板生成机制）。

A 决策（2026-12-09）：砍掉大模型生成分支（template_generation.py），
新增类别只建空路由元数据，正文/字段/写作要求全部由
template_pack.resolve_effective_template 从背景 + variants 解析。
任何生成式调用、草稿报告、整份复制通用解析都是被禁止的回归。
"""
from __future__ import annotations

import copy

import pytest

from clipllm02.settings import apply_decision_model_json, load_defaults
from clipllm02.studio.web.settings_actions import add_item
from clipllm02.template_pack import resolve_effective_template


def _base() -> dict:
    return dict(load_defaults().data)


def _fresh_without_category() -> dict:
    d = _base()
    d["decision_model_categories"] = {}
    d["routes"] = {}
    d["intents"] = []
    return d


# --- 1. 新增类别不得整份复制通用解析 -----------------------------------

def test_add_category_route_is_empty_metadata_only():
    out = add_item(_fresh_without_category(), "category",
                   {"label": "拉丁句子", "description": "拉丁语短句"})
    route = out["routes"].get("拉丁句子")
    assert route is not None
    assert route.get("prompt") == ""
    assert route.get("fields") == []
    assert route.get("sections") == {}
    assert route.get("derived_template_source") == "decision_model"


def test_add_category_does_not_attach_draft_report():
    out = add_item(_fresh_without_category(), "category",
                   {"label": "历史事件", "description": "什么算历史事件"})
    assert "_template_draft_report" not in out


def test_add_category_template_resolves_from_background():
    out = add_item(_fresh_without_category(), "category",
                   {"label": "拉丁句子", "description": "拉丁语短句"})
    base_eff = resolve_effective_template(out, "query_method:general.freeform")
    eff = resolve_effective_template(out, "query_method:拉丁句子")
    # 新类别没有任何 variant，解析结果必须等于背景默认（8 个 default_fields）。
    assert eff["prompt"] == base_eff["prompt"]
    assert [f["name"] for f in eff["fields"]] == [
        f["name"] for f in base_eff["fields"]]
    assert eff["json_schema"] == base_eff["json_schema"]


def test_add_category_does_not_write_variant():
    out = add_item(_fresh_without_category(), "category",
                   {"label": "化学方程式", "description": "什么算化学方程式"})
    variants = ((out.get("freeform_template") or {}).get("variants") or {})
    # 12-09：出厂类别变体已在 load_defaults 迁入；断言的是"新类别自己不留变体"。
    assert "query_method:化学方程式" not in variants


# --- 2. 大模型生成入口必须彻底消失 -------------------------------------

def test_add_item_has_no_draft_generator_parameter():
    import inspect
    from clipllm02.studio.web import settings_actions
    sig = inspect.signature(settings_actions.add_item)
    assert "draft_generator" not in sig.parameters


def test_apply_decision_model_json_has_no_draft_generator_parameter():
    import inspect
    sig = inspect.signature(apply_decision_model_json)
    assert "draft_generator" not in sig.parameters


def test_template_generation_module_is_gone():
    import importlib.util
    assert importlib.util.find_spec("clipllm02.template_generation") is None


# --- 3. 批量 JSON 路径同样纯本地 ---------------------------------------

def test_batch_json_category_is_empty_metadata_only():
    import json
    out, errors = apply_decision_model_json(
        _fresh_without_category(),
        json.dumps({"历史事件": "什么算历史事件"}, ensure_ascii=False))
    assert errors == []
    route = out["routes"].get("历史事件")
    assert route is not None
    assert route.get("prompt") == ""
    assert route.get("fields") == []
    assert "_template_draft_report" not in out
    variants = ((out.get("freeform_template") or {}).get("variants") or {})
    # 12-09：同上，只断言新类别自己不留变体。
    assert "query_method:历史事件" not in variants
