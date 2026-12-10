"""Category-card / field-card data primitives (ticket 01).

Pure, local, deterministic transforms of the settings dict. Nothing here
writes disk, emits UI, or touches the frozen derivation/prompt/render chains:
category edits reuse ``sync_decision_model_templates`` for downstream
derivation, and a field edit only rewrites that route's ``fields`` and
``sections`` so the two stay in the same order with the same keys.
"""
from __future__ import annotations

import copy
from typing import Any, NoReturn

from .field_descriptor import field_names
from .settings import (
    DECISION_MODEL_CATCH_ALL_ID,
    DERIVED_TEMPLATE_SOURCE,
    load_defaults,
    sync_decision_model_templates,
)


class CardValidationError(ValueError):
    """Local gate failed; the caller must stay in Editing/Blocked, never write."""


def _reject(message: str) -> NoReturn:
    raise CardValidationError(message)


def _categories(data: dict[str, Any]) -> dict[str, Any]:
    return data.get("decision_model_categories") or {}


def _require_category(data: dict[str, Any], category_id: Any) -> dict[str, Any]:
    cid = str(category_id or "").strip()
    if cid not in _categories(data):
        _reject(f"类别不存在：{cid}")
    return _categories(data)


def _clear_tombstone(out: dict[str, Any], category_id: str) -> None:
    removed = out.get("removed_decision_categories")
    if isinstance(removed, list) and category_id in removed:
        out["removed_decision_categories"] = [
            item for item in removed if item != category_id]


def add_category(data: dict[str, Any], category_id: Any,
                 description: Any) -> dict[str, Any]:
    """Add a category and derive its route/template/query method from B."""
    cid = str(category_id or "").strip()
    if not cid:
        _reject("类别名不能为空")
    if cid in _categories(data):
        _reject(f"类别名重复：{cid}")
    text = str(description or "").strip()
    if not text:
        _reject("判别描述不能为空")
    out = copy.deepcopy(data)
    out.setdefault("decision_model_categories", {})[cid] = text
    _clear_tombstone(out, cid)
    return sync_decision_model_templates(
        out, previous_categories=_categories(data))


def _rename_references(out: dict[str, Any], old: str, new: str) -> None:
    """Move the route/template keys and every stored reference, in place."""
    for section_name in ("routes", "route_prompts"):
        section = out.get(section_name)
        if isinstance(section, dict) and old in section:
            section[new] = section.pop(old)
    pack = (out.get("routes") or {}).get(new)
    if isinstance(pack, dict):
        if "id" in pack:
            pack["id"] = new
        if "label" in pack:
            pack["label"] = new
    for intent in out.get("intents") or ():
        if not isinstance(intent, dict):
            continue
        for field in ("primary_route", "template_route", "followup_route"):
            if intent.get(field) == old:
                intent[field] = new
        for include in intent.get("includes") or ():
            if isinstance(include, dict) and include.get("route_id") == old:
                include["route_id"] = new
        # 约束链第 3 环：B 新类别派生的查询方式 id/label/hint 三处同名，
        # 改名必须一起搬走，否则界面上仍显示旧类别名（孤儿标签）。
        if (intent.get("derived_template_source") == DERIVED_TEMPLATE_SOURCE
                and str(intent.get("id") or "") == old):
            intent["id"] = new
            if "label" in intent:
                intent["label"] = new
            if "hint" in intent:
                intent["hint"] = f"复用「{new}」模板"


def edit_category(data: dict[str, Any], old_id: Any, new_id: Any,
                  description: Any) -> dict[str, Any]:
    """Rename a category (or only edit its description), keeping all refs aligned."""
    old = str(old_id or "").strip()
    new = str(new_id or "").strip()
    if old not in _require_category(data, old):
        _reject(f"类别不存在：{old}")
    if not new:
        _reject("类别名不能为空")
    if new != old and new in _categories(data):
        _reject(f"类别名重复：{new}")
    text = str(description or "").strip()
    if not text:
        _reject("判别描述不能为空")
    out = copy.deepcopy(data)
    out["decision_model_categories"] = {
        (new if key == old else key): (text if key == old else value)
        for key, value in _categories(data).items()
    }
    if new != old:
        _rename_references(out, old, new)
        _clear_tombstone(out, new)
        # 改名出厂类别 = 旧 id 被删 + 新 id 新增；旧 id 必须留墓碑，
        # 否则下次 load_settings 的 deep_merge 会把出厂旧类别复活。
        factory_ids = set(load_defaults().as_dict()["decision_model_categories"])
        if old in factory_ids:
            removed = out.setdefault("removed_decision_categories", [])
            if old not in removed:
                removed.append(old)
    return out


def _drop_downstream(out: dict[str, Any], cid: str) -> None:
    """Remove the route/template/query-method references of one category."""
    (out.get("routes") or {}).pop(cid, None)
    (out.get("route_prompts") or {}).pop(cid, None)
    remaining = []
    for intent in out.get("intents") or ():
        if not isinstance(intent, dict):
            remaining.append(intent)
            continue
        if intent.get("primary_route") == cid or intent.get("id") == cid:
            continue
        if intent.get("followup_route") == cid:
            intent.pop("followup_route")
        includes = intent.get("includes")
        if isinstance(includes, list):
            intent["includes"] = [
                inc for inc in includes
                if not (isinstance(inc, dict) and inc.get("route_id") == cid)]
        remaining.append(intent)
    out["intents"] = remaining


def delete_category(data: dict[str, Any], category_id: Any) -> dict[str, Any]:
    """Delete a category; factory ids get a tombstone so deep_merge cannot revive it."""
    cid = str(category_id or "").strip()
    if cid == DECISION_MODEL_CATCH_ALL_ID:
        _reject("兜底类别不可删")
    if cid not in _require_category(data, cid):
        _reject(f"类别不存在：{cid}")
    out = copy.deepcopy(data)
    out["decision_model_categories"].pop(cid)
    factory_ids = set(load_defaults().as_dict()["decision_model_categories"])
    if cid in factory_ids:
        out.setdefault("removed_decision_categories", []).append(cid)
    _drop_downstream(out, cid)
    return sync_decision_model_templates(
        out, previous_categories=_categories(data))


def _require_route(data: dict[str, Any], category_id: Any) -> tuple[str, dict]:
    cid = str(category_id or "").strip()
    # 字段操作只要求 route 存在。自建模板（如 my_route）是合法 route 但
    # 不是 decision_model_categories 的键；旧代码在这里调 _require_category
    # 会把自建模板的增/改/删/排序字段全部挡掉（报「类别不存在」）。
    # 不存在的 ID 仍然拒绝，措辞保留「类别不存在」以兼容既有测试/调用方。
    pack = (data.get("routes") or {}).get(cid)
    if not isinstance(pack, dict):
        _reject(f"类别不存在：{cid}")
    return cid, pack


def _section_text(title: Any, question: Any) -> str:
    heading = str(title or "").strip()
    if not heading:
        _reject("显示标题不能为空")
    detail = str(question or "").strip()
    return f"【{heading}】{detail}" if detail else f"【{heading}】"


def _rewrite(out: dict[str, Any], cid: str, fields: list[Any],
             sections: dict[str, Any]) -> None:
    """One write point: sections follow fields exactly, order and key set.

    票32：fields 是字段描述对象，sections 仍按字段名（字符串）键控。
    """
    pack = out["routes"][cid]
    pack["fields"] = list(fields)
    pack["sections"] = {key: sections[key] for key in field_names(fields)
                        if key in sections}


def add_field(data: dict[str, Any], category_id: Any, field_id: Any,
              title: Any, question: Any = "") -> dict[str, Any]:
    """Append one field card and its 【标题】读者问 text."""
    fid = str(field_id or "").strip()
    if not fid:
        _reject("字段名不能为空")
    cid, pack = _require_route(data, category_id)
    if fid in field_names(pack.get("fields") or []):
        _reject(f"字段重复：{fid}")
    text = _section_text(title, question)
    out = copy.deepcopy(data)
    fields = list(out["routes"][cid].get("fields") or [])
    sections = dict(out["routes"][cid].get("sections") or {})
    fields.append({"name": fid, "type": "text"})
    sections[fid] = text
    _rewrite(out, cid, fields, sections)
    return out


def _field_index(pack: dict[str, Any], field_id: Any) -> int:
    fid = str(field_id or "").strip()
    try:
        return field_names(pack.get("fields") or []).index(fid)
    except ValueError:
        _reject(f"字段不存在：{fid}")


def edit_field(data: dict[str, Any], category_id: Any, field_id: Any,
               title: Any, question: Any = "") -> dict[str, Any]:
    """Replace one field card's text; other cards and their order are untouched."""
    cid, pack = _require_route(data, category_id)
    index = _field_index(pack, field_id)
    fid = field_names(pack["fields"])[index]
    text = _section_text(title, question)
    out = copy.deepcopy(data)
    sections = dict(out["routes"][cid].get("sections") or {})
    sections[fid] = text
    _rewrite(out, cid, list(out["routes"][cid]["fields"]), sections)
    return out


def delete_field(data: dict[str, Any], category_id: Any,
                 field_id: Any) -> dict[str, Any]:
    """Remove one field card and its section together."""
    cid, pack = _require_route(data, category_id)
    index = _field_index(pack, field_id)
    out = copy.deepcopy(data)
    fields = list(out["routes"][cid]["fields"])
    field_ids = field_names(fields)
    fid = field_ids[index]
    fields.pop(index)
    sections = dict(out["routes"][cid].get("sections") or {})
    sections.pop(fid, None)
    _rewrite(out, cid, fields, sections)
    return out


def move_field(data: dict[str, Any], category_id: Any, field_id: Any,
               delta: int) -> dict[str, Any]:
    """Move a field card one slot up/down; out-of-range moves are no-ops."""
    cid, pack = _require_route(data, category_id)
    index = _field_index(pack, field_id)
    out = copy.deepcopy(data)
    fields = list(out["routes"][cid]["fields"])
    target = index + int(delta)
    if 0 <= target < len(fields):
        fields.insert(target, fields.pop(index))
    sections = dict(out["routes"][cid].get("sections") or {})
    _rewrite(out, cid, fields, sections)
    return out


# ---------------------------------------------------------------------------
# Task 7：背景版字段动作（12-08 定案）。上面票 45/47 的旧函数保留供迁移与
# 原生对话框只读使用，但 Web 设置页的增删改写移一律走下面这组——结构写背景
# freeform_template.fields（一次定义全局共享），启用/写作写 variants[scope]。
# 二次确认属 UI 层职责（Task 8）：结构改动被多类别共用时由 HTML 弹确认，
# 数据层只保证写入落到正确的一层、错误冒泡给 WebChain。
# ---------------------------------------------------------------------------

def _pack_scope(scope: Any, route_id: Any) -> str:
    text = str(scope or "").strip()
    return text or f"query_method:{str(route_id or '').strip()}"


def _variant_field_names(data: dict[str, Any], scope: str) -> list[str]:
    """当前作用域的有效字段名表（来自背景或更粗层），供 fields 整体改写用。"""
    from .template_pack import resolve_effective_template
    eff = resolve_effective_template(data, scope)
    return [str(f.get("name")) for f in eff.get("fields") or []
            if isinstance(f, dict) and f.get("name")]


def _variant_field_descriptors(data: dict[str, Any], scope: str) -> list[dict[str, Any]]:
    """当前作用域的有效字段描述符（副本）。乙方案：增删改移都基于这份副本，
    改完整体写回变体 fields，不回写背景、不影响其他类别。"""
    from .template_pack import resolve_effective_template
    eff = resolve_effective_template(data, scope)
    return [copy.deepcopy(f) for f in eff.get("fields") or []
            if isinstance(f, dict) and f.get("name")]


def bg_add_field(data: dict[str, Any], scope: str, field_id: Any,
                 title: Any, question: Any = "") -> dict[str, Any]:
    """新建字段：背景追加描述符一次，当前 variant 勾选启用并写入写作要求。"""
    from .template_pack import set_template_pack
    fid = str(field_id or "").strip()
    if not fid:
        _reject("字段名不能为空")
    bg = ((data.get("freeform_template") or {}).get("fields") or [])
    if any(isinstance(f, dict) and str(f.get("name")) == fid for f in bg):
        _reject(f"字段重复：{fid}")
    out = set_template_pack(data, None, descriptor={"name": fid, "type": "text"})
    descs = _variant_field_descriptors(out, scope)
    if not any(str(f.get("name")) == fid for f in descs):
        source = next((f for f in (out.get("freeform_template") or {}).get("fields") or []
                       if isinstance(f, dict) and str(f.get("name")) == fid), None)
        descs.append(copy.deepcopy(source) if source
                     else {"name": fid, "type": "text"})
    out = set_template_pack(out, scope, fields=descs)
    return set_template_pack(out, scope, sections={fid: _section_text(title, question)})


def bg_delete_field(data: dict[str, Any], scope: str,
                    field_id: Any) -> dict[str, Any]:
    """删除字段：从当前变体副本列表移除；背景公共池描述符保留。"""
    from .template_pack import set_template_pack
    fid = str(field_id or "").strip()
    descs = _variant_field_descriptors(data, scope)
    if not any(str(f.get("name")) == fid for f in descs):
        _reject(f"字段不存在：{fid}")
    if len(descs) <= 1:
        return copy.deepcopy(data)
    out = set_template_pack(data, scope,
                            fields=[f for f in descs if str(f.get("name")) != fid])
    tpl = out["freeform_template"]
    variant = tpl["variants"].setdefault(scope, {})
    (variant.get("sections") or {}).pop(fid, None)
    return out


def bg_move_field(data: dict[str, Any], scope: str,
                  field_id: Any, delta: int) -> dict[str, Any]:
    """字段排序：只重排当前变体的描述符副本列表。"""
    from .template_pack import set_template_pack
    fid = str(field_id or "").strip()
    descs = _variant_field_descriptors(data, scope)
    index = next((i for i, f in enumerate(descs)
                  if str(f.get("name")) == fid), -1)
    if index < 0:
        _reject(f"字段不存在：{fid}")
    target = index + int(delta)
    if 0 <= target < len(descs):
        descs.insert(target, descs.pop(index))
    return set_template_pack(data, scope, fields=descs)


def bg_insert_field(data: dict[str, Any], scope: str, field_id: Any, *,
                    parent: str | None = None,
                    index: int | None = None) -> dict[str, Any]:
    """位置任意（乙方案）：把背景里的字段副本插到本类别的顶层或 object 子树。

    parent=None 插到顶层字段表；parent='detail' 或点分路径 'a.b' 插到该
    object 字段的 children 内。index=None 追加到末尾。改的是当前变体副本，
    背景公共池与其他类别不受影响。
    """
    from .template_pack import set_template_pack
    fid = str(field_id or "").strip()
    if not fid:
        _reject("字段名不能为空")
    bg = ((data.get("freeform_template") or {}).get("fields") or [])
    source = next((f for f in bg
                   if isinstance(f, dict) and str(f.get("name")) == fid), None)
    if source is None:
        _reject(f"字段不在背景定义中：{fid}")
    descs = _variant_field_descriptors(data, scope)

    def _find_container(fields: list[dict], path: list[str]):
        if not path:
            return fields
        head = path[0]
        node = next((f for f in fields if str(f.get("name")) == head), None)
        if node is None or str(node.get("type")) != "object":
            _reject(f"父字段不存在或不是 object：{head}")
        kids = node.get("children")
        if not isinstance(kids, list):
            kids = node["children"] = []
        return _find_container(kids, path[1:])

    parts = [p for p in str(parent or "").split(".") if p]
    container = _find_container(descs, parts)
    if any(str(f.get("name")) == fid for f in container):
        return copy.deepcopy(data)  # 已存在于该容器，幂等
    pos = len(container) if index is None else max(0, min(int(index), len(container)))
    container.insert(pos, copy.deepcopy(source))
    return set_template_pack(data, scope, fields=descs)


def bg_edit_field(data: dict[str, Any], scope: str, field_id: Any,
                  title: Any, question: Any = "") -> dict[str, Any]:
    """改标题/读者问：只写当前 variant 的写作要求，背景结构不动。

    字段只要在背景定义即可写覆盖（不强制当前 scope 已启用）——是否启用由
    Task 8 的 UI 层决定；这里仅保证写作要求落到正确的 variant 层。
    """
    from .template_pack import set_template_pack
    fid = str(field_id or "").strip()
    bg = ((data.get("freeform_template") or {}).get("fields") or [])
    if not any(isinstance(f, dict) and str(f.get("name")) == fid for f in bg):
        _reject(f"字段不存在：{fid}")
    return set_template_pack(data, scope, sections={fid: _section_text(title, question)})


def bg_edit_field_structure(data: dict[str, Any], scope: str, field_id: Any,
                            field_type: Any, children: Any = None) -> dict[str, Any]:
    """改结构（type/children）：只写当前变体里的那份副本（乙方案）。

    背景公共池不动；其他类别的同名字段不受影响。
    """
    from .field_descriptor import (FIELD_TYPES, field_descriptor_definition,
                                   normalize_fields, validate_field_descriptors)
    from .template_pack import set_template_pack
    kind = str(field_type or "").strip()
    if kind not in FIELD_TYPES:
        _reject(f"字段类型非法：{kind}")
    fid = str(field_id or "").strip()
    descs = _variant_field_descriptors(data, scope)
    index = next((i for i, f in enumerate(descs)
                  if str(f.get("name")) == fid), -1)
    if index < 0:
        _reject(f"字段不存在：{fid}")
    out_children: list[dict[str, Any]] = []
    if kind == "object":
        for child in (children or ()):
            if isinstance(child, str):
                child = {"name": child, "type": "text"}
            if not isinstance(child, dict):
                _reject("子字段必须是对象")
            name = str(child.get("name") or "").strip()
            if not name:
                _reject("子字段缺 name")
            ctype = str(child.get("type") or "text").strip()
            if ctype not in FIELD_TYPES:
                _reject(f"子字段类型非法：{ctype}")
            item = normalize_fields([child])[0]
            item["name"] = name
            item["type"] = ctype
            out_children.append(item)
        if not out_children:
            _reject("object 字段至少要有一个子字段")
        errors = validate_field_descriptors(
            out_children, field_descriptor_definition(), "children")
        if errors:
            _reject("子字段结构非法：" + "；".join(errors))
    desc = copy.deepcopy(descs[index])
    desc["type"] = kind
    if kind == "object":
        desc["children"] = out_children
    else:
        desc.pop("children", None)
    descs[index] = desc
    return set_template_pack(data, scope, fields=descs)


def bg_enable_field(data: dict[str, Any], scope: str,
                    field_id: Any) -> dict[str, Any]:
    """使用现有字段：从背景复制一份完整描述符到当前变体 fields（乙方案）。

    改这份副本的结构只影响本类别；背景公共池不变，其他类别不受影响。
    """
    from .template_pack import set_template_pack
    fid = str(field_id or "").strip()
    bg = ((data.get("freeform_template") or {}).get("fields") or [])
    source = next((f for f in bg
                   if isinstance(f, dict) and str(f.get("name")) == fid), None)
    if source is None:
        _reject(f"字段不在背景定义中：{fid}")
    descs = _variant_field_descriptors(data, scope)
    if any(str(f.get("name")) == fid for f in descs):
        return copy.deepcopy(data)
    descs.append(copy.deepcopy(source))
    return set_template_pack(data, scope, fields=descs)


def bg_apply_field_descriptor(data: dict[str, Any], scope: str,
                              descriptor: Any) -> dict[str, Any]:
    """一份完整 FieldDescriptor 一次写入背景（唯一结构入口）并在当前作用域启用。

    enum / required / minLength / items / render_html / 任意深度 children
    全部随描述符原样落地，校验由 set_template_pack 统一负责。
    """
    from .template_pack import set_template_pack
    if not isinstance(descriptor, dict):
        _reject("字段描述符必须是对象")
    fid = str(descriptor.get("name") or "").strip()
    if not fid:
        _reject("字段名不能为空")
    out = set_template_pack(data, None, descriptor=descriptor)
    descs = _variant_field_descriptors(out, scope)
    if not any(str(f.get("name")) == fid for f in descs):
        source = next((f for f in (out.get("freeform_template") or {}).get("fields") or []
                       if isinstance(f, dict) and str(f.get("name")) == fid), None)
        descs.append(copy.deepcopy(source) if source else copy.deepcopy(descriptor))
        out = set_template_pack(out, scope, fields=descs)
    return out


def edit_field_structure(data: dict[str, Any], category_id: Any, field_id: Any,
                         field_type: Any, children: Any = None) -> dict[str, Any]:
    """票47 阶段B：改一个字段的 type（及 object 的 children），单一事实源。

    type 必须是 field_descriptor.FIELD_TYPES 之一；object 必须带非空 children，
    且每个 child 有 name；非 object 一律去掉 children，防止留悬空子字段。
    fields/sections 同行序仍由 _rewrite 保证。
    """
    from .field_descriptor import (FIELD_TYPES, field_descriptor_definition,
                                   normalize_fields, validate_field_descriptors)
    kind = str(field_type or "").strip()
    if kind not in FIELD_TYPES:
        _reject(f"字段类型非法：{kind}")
    cid, pack = _require_route(data, category_id)
    index = _field_index(pack, field_id)
    out_children: list[dict[str, Any]] = []
    if kind == "object":
        for child in (children or ()):
            if isinstance(child, str):
                child = {"name": child, "type": "text"}
            if not isinstance(child, dict):
                _reject("子字段必须是对象")
            name = str(child.get("name") or "").strip()
            if not name:
                _reject("子字段缺 name")
            ctype = str(child.get("type") or "text").strip()
            if ctype not in FIELD_TYPES:
                _reject(f"子字段类型非法：{ctype}")
            # 递归保真：子字段自己也可能带 children / items / render_html，
            # 只保留 name/type/display_instruction 会把孙层结构直接丢掉。
            item = normalize_fields([child])[0]
            item["name"] = name
            item["type"] = ctype
            out_children.append(item)
        if not out_children:
            _reject("object 字段至少要有一个子字段")
        errors = validate_field_descriptors(
            out_children, field_descriptor_definition(), "children")
        if errors:
            _reject("子字段结构非法：" + "；".join(errors))
    out = copy.deepcopy(data)
    fields = list(out["routes"][cid]["fields"])
    item = dict(fields[index]) if isinstance(fields[index], dict) else {
        "name": field_names(fields)[index]}
    item["type"] = kind
    if kind == "object":
        item["children"] = out_children
    else:
        item.pop("children", None)
    fields[index] = item
    sections = dict(out["routes"][cid].get("sections") or {})
    _rewrite(out, cid, fields, sections)
    return out
