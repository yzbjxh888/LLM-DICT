"""template_pack —— 12-08 定案的唯一读写口：自由模板背景 + variants 覆盖层。

背景（freeform_template.fields/prompt/sections）是唯一事实源，variants 按
作用域只存三样：prompt / 启用字段表 / 写作要求覆盖。结构（type/items/
children/enum/required/minLength/render_html）只在背景定义，覆盖层不能改写。

作用域键三层，从粗到细：
    query_method:<intent_id>
    query_method:<intent_id>/category:<category_id>
    query_method:<intent_id>/category:<category_id>/child:<child_id>

读：resolve_effective_template —— 按祖先链合并，字段定义永远从背景按名取。
写：set_template_pack —— descriptor 写背景（唯一结构入口），其余写 variant；
    不修改传入 data（深拷贝），无效字段引用/非法描述符直接抛 ValueError。
"""
from __future__ import annotations

import copy
from typing import Any

from .field_descriptor import (descriptors_to_json_schema,
                               validate_field_descriptors)


def _scope_chain(scope: str | None) -> list[str]:
    """把作用域键拆成祖先链，从最粗到最细。None 返回空链（纯背景）。"""
    if not scope:
        return []
    parts = [p for p in str(scope).split("/") if p]
    return ["/".join(parts[:i]) for i in range(1, len(parts) + 1)]


def _variants(data: dict[str, Any]) -> dict[str, Any]:
    tpl = data.get("freeform_template") or {}
    v = tpl.get("variants")
    return v if isinstance(v, dict) else {}


def _background(data: dict[str, Any]) -> dict[str, Any]:
    tpl = data.get("freeform_template") or {}
    return tpl if isinstance(tpl, dict) else {}


def _bg_fields(data: dict[str, Any]) -> list[dict[str, Any]]:
    fields = _background(data).get("fields") or []
    return [f for f in fields if isinstance(f, dict) and f.get("name")]


def _field_names(spec: Any) -> list[str]:
    """启用字段表元素可为字段名字符串或带 name 的描述符，统一取名字。"""
    out: list[str] = []
    for item in spec or ():
        if isinstance(item, str):
            name = item
        elif isinstance(item, dict):
            name = str(item.get("name") or "")
        else:
            continue
        if name and name not in out:
            out.append(name)
    return out


def resolve_effective_template(data: dict[str, Any],
                               scope: str | None | list[str]) -> dict[str, Any]:
    """返回 {prompt, fields, sections, json_schema}；fields 是背景描述符的有效子集。

    scope 可为单个键或候选键列表：列表按优先级从高到低合并，先列出的作用域
    覆盖后列出的（例如 template_route 作用域优先于 intent.id）。单键/None 时
    行为与改造前逐字一致。用于自定义查询方式：UI 按模板页选中的 route id 写
    （query_method:<route_id>），请求却按 intent.id 解析，两者不一致会让用户
    设置的字段永远读不到——同时查两个作用域即可兼容。
    """
    tpl = _background(data)
    if isinstance(scope, list):
        scopes = [s for s in scope if s]
    else:
        scopes = [scope] if scope else []
    chain: list[str] = []
    for sc in reversed(scopes):          # 先列出的优先级最高 → 放到链尾让其胜出
        for part in _scope_chain(sc):
            if part not in chain:
                chain.append(part)
    variants = _variants(data)

    # 1) prompt：最靠近且非空的一层，否则背景
    prompt = str(tpl.get("prompt") or "")
    for sc in chain:
        var = variants.get(sc)
        if not isinstance(var, dict):
            continue
        candidate = var.get("prompt")
        if isinstance(candidate, str) and candidate.strip():
            prompt = candidate

    # 2) 启用字段表：最靠近且定义了 fields 的作用域。
    #    元素可为 str（从背景按名取，兼容旧配置）或 dict（自带描述符副本，乙方案）。
    raw_fields: list[Any] | None = None
    for sc in reversed(chain):
        var = variants.get(sc)
        if isinstance(var, dict) and "fields" in var:
            raw_fields = var.get("fields")
            break
    by_name = {str(f.get("name")): f for f in _bg_fields(data)}
    if raw_fields is None:
        configured = tpl.get("default_fields")
        raw_fields = (configured if configured is not None
                      else [str(f.get("name")) for f in _bg_fields(data)])

    fields: list[dict[str, Any]] = []
    seen: set[str] = set()
    for item in (raw_fields or ()):
        if isinstance(item, dict):
            desc = copy.deepcopy(item)          # 副本自带结构，改它只改本类别
        elif isinstance(item, str):
            desc = copy.deepcopy(by_name.get(item))  # 旧配置：从背景按名取
        else:
            desc = None
        if not isinstance(desc, dict):
            continue
        name = str(desc.get("name") or "")
        if not name or name in seen:
            continue
        seen.add(name)
        fields.append(desc)

    # 3) 写作要求：背景打底，逐层合并，更具体覆盖同名键（含点分路径）
    sections: dict[str, Any] = copy.deepcopy(tpl.get("sections") or {})
    for sc in chain:  # 从粗到细，后写覆盖先写
        var = variants.get(sc)
        if isinstance(var, dict) and isinstance(var.get("sections"), dict):
            sections.update(copy.deepcopy(var["sections"]))

    return {
        "prompt": prompt,
        "fields": fields,
        "sections": sections,
        "json_schema": descriptors_to_json_schema(fields),
    }


def set_template_pack(data: dict[str, Any], scope: str | None, *,
                      prompt: str | None = None,
                      fields: list[Any] | None = None,
                      sections: dict[str, str] | None = None,
                      descriptor: dict | None = None) -> dict[str, Any]:
    """唯一写入口；descriptor 非 None 表示写背景，其余写 variant；不修改传入 data。"""
    out = copy.deepcopy(data)
    tpl = out.setdefault("freeform_template", {})
    if not isinstance(tpl, dict):
        tpl = out["freeform_template"] = {}
    tpl.setdefault("variants", {})

    # 结构写背景：校验 → 同名覆盖 / 新字段追加
    if descriptor is not None:
        errors = validate_field_descriptors([descriptor])
        if errors:
            raise ValueError("非法字段描述符：" + "；".join(errors))
        bg = tpl.get("fields") or []
        name = str(descriptor.get("name") or "")
        replaced = False
        for i, f in enumerate(bg):
            if isinstance(f, dict) and str(f.get("name")) == name:
                bg[i] = copy.deepcopy(descriptor)
                replaced = True
                break
        if not replaced:
            bg.append(copy.deepcopy(descriptor))
        tpl["fields"] = bg
        return out

    # 其余写 variant
    if not scope:
        raise ValueError("写 variant 需要非空 scope；写背景请传 descriptor")
    variant = tpl["variants"].setdefault(scope, {})
    if fields is not None:
        available = {str(f.get("name")) for f in _bg_fields(out)}
        saved: list[Any] = []
        for item in fields:
            if isinstance(item, dict):
                # 乙方案：描述符副本自带结构，校验合法性但不要求背景已定义。
                name = str(item.get("name") or "")
                if not name:
                    raise ValueError("字段描述符缺 name")
                errors = validate_field_descriptors([item])
                if errors:
                    raise ValueError("非法字段描述符：" + "；".join(errors))
                saved.append(copy.deepcopy(item))
            else:
                name = str(item)
                if name not in available:
                    raise ValueError(f"字段 {[name]} 不在背景定义中，请先建背景字段")
                saved.append(name)
        variant["fields"] = saved
    if prompt is not None:
        variant["prompt"] = prompt
    if sections is not None:
        variant.setdefault("sections", {}).update(copy.deepcopy(sections))
    return out
