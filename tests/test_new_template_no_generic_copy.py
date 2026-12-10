"""2026-12-09 修复：Web 两条新建路径都不得复制「通用解析」整份字段/prompt。

唯一模板生成机制 = 复用背景：新建只写路由元数据（空壳），正文/字段由
template_pack 从背景解析。新增决策模型类别还要派生同名「查询方式」子项，
与 settings.sync_decision_model_templates 的约束链第 3 环保持一致。
"""
from __future__ import annotations

import copy

from clipllm02.settings import load_defaults
from clipllm02.studio.web.settings_actions import add_item


def _base():
    return load_defaults().data


def test_new_route_is_empty_shell_not_generic_copy():
    """提示词模板新建：空 prompt / 空 fields，绝不复制通用解析八字段。"""
    out = add_item(copy.deepcopy(_base()), "route", {"label": "全新模板"})
    route = out["routes"]["全新模板"]
    assert route["prompt"] == ""
    assert route["fields"] == []
    assert route["sections"] == {}
    assert route["derived_template_source"] == "user"


def test_new_route_does_not_clone_general_prompt_text():
    """新建模板的 prompt 不能带通用解析那段 2498 字正文。"""
    base = _base()
    general = base["routes"].get("通用解析") or {}
    general_prompt = str(general.get("prompt") or "")
    if not general_prompt:
        return
    out = add_item(copy.deepcopy(base), "route", {"label": "另一个模板"})
    assert str(out["routes"]["另一个模板"].get("prompt") or "") != general_prompt


def test_new_decision_category_derives_same_named_query_method():
    """决策模型新增类别：空壳路由 + 一条同名「复用主路由模板」查询方式。"""
    out = add_item(copy.deepcopy(_base()), "category", {"label": "新语种"})
    route = out["routes"]["新语种"]
    assert route["fields"] == [] and route["prompt"] == ""
    assert route["derived_template_source"] == "decision_model"
    matches = [i for i in out["intents"]
               if isinstance(i, dict) and i.get("id") == "新语种"]
    assert len(matches) == 1
    intent = matches[0]
    assert intent["primary_route"] == "新语种"
    assert intent["label"] == "新语种"
    assert intent["derived_template_source"] == "decision_model"
    assert intent["custom"] is True


def test_new_category_query_method_is_idempotent():
    """同名类别已派生过查询方式时，不重复追加。"""
    first = add_item(copy.deepcopy(_base()), "category", {"label": "幂等类别"})
    second = add_item(copy.deepcopy(first), "category", {"label": "幂等类别2"})
    ids = [i.get("id") for i in second["intents"]
           if isinstance(i, dict) and i.get("id") in ("幂等类别", "幂等类别2")]
    assert ids.count("幂等类别") == 1
    assert ids.count("幂等类别2") == 1
