"""设置页动态条目的增删改与落盘（非冻结层）。

HTML 侧只传 kind / item_id / payload_json；真正的配置结构变更在这里做，
经 config.save_config 落盘，再由 WebChain 重新 build_settings_payload 回填。
不联网、不读 Key 明文、不改任何出厂 spec 文件。
"""
from __future__ import annotations

import copy
import json
from pathlib import Path

from ..config import save_config, settings_from_data

ROOT = Path(__file__).resolve().parents[4]
KINDS = ("category", "rule", "intent", "route", "view", "provider",
         "field", "existing_field", "new_field")


def _reject(message: str) -> None:
    """字段动作必须显式失败；空作用域写入会造出永远读不到的 variant。"""
    raise ValueError(message)
PROTECTED = {
    "category": ("通用解析",),
    "intent": ("image.ocr",),
}


def parse_payload(text: str) -> dict:
    try:
        data = json.loads(text or "{}")
    except (TypeError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _slug(label: str, fallback: str) -> str:
    text = str(label or "").strip()
    return text or fallback


def _unique(base: str, existing) -> str:
    if base not in existing:
        return base
    index = 2
    while f"{base}{index}" in existing:
        index += 1
    return f"{base}{index}"


def _seed_scope_fields(data: dict, scope: str, rid: str) -> dict:
    """首次编辑某作用域时播种一份 variant.fields 内存视图。

    12-08 定案：routes[rid].fields 是只读投影，不再写入目标。乙方案下：
    - 老 route 带投影字段 → 从背景按名取描述符，复制成副本播种（保证看到的=能编辑的）；
    - 新类别空壳 route（fields 为空）→ 播种空表 []，界面显示背景公共池供勾选，
      绝不回落到 default_fields 那套通用八字段。
    只在 scope 尚无 fields 时播种一次。
    """
    from ...template_pack import set_template_pack
    tpl = data.get("freeform_template") or {}
    variants = tpl.get("variants") or {}
    var = variants.get(scope) if isinstance(variants, dict) else None
    if isinstance(var, dict) and "fields" in var:
        return data
    pack = (data.get("routes") or {}).get(rid) or {}
    from ...field_descriptor import field_names
    names = [str(n) for n in field_names(pack.get("fields") or [])]
    bg_by_name = {str(f.get("name")): f for f in (tpl.get("fields") or [])
                  if isinstance(f, dict) and f.get("name")}
    # 空壳 route 也播种空表，挡住 resolve 的 default_fields 回落。
    descs = [copy.deepcopy(bg_by_name[n]) for n in names if n in bg_by_name]
    return set_template_pack(data, scope, fields=descs)


def _default_route(data: dict) -> dict:
    routes = data.get("routes") or {}
    template = routes.get("通用解析") or routes.get("general") or {}
    if not isinstance(template, dict):
        template = {}
    return copy.deepcopy(template)


def add_item(data: dict, kind: str, payload: dict, selected_id: str | None = None) -> dict:
    data = copy.deepcopy(data)
    label = str(payload.get("label") or "").strip()
    if kind == "category":
        cats = data.setdefault("decision_model_categories", {})
        if not isinstance(cats, dict):
            cats = {}
            data["decision_model_categories"] = cats
        ident = _unique(_slug(label, "新类别"), cats)
        cats[ident] = str(payload.get("description") or f"{ident}，自定义类别")
        routes = data.setdefault("routes", {})
        if ident not in routes:
            # 唯一模板生成机制 = 复用背景（2026-12-09 A 决策）：新增类别只写
            # 空路由元数据，正文/字段/写作要求由 template_pack 从背景解析。
            # 不再整份复制「通用解析」（旧 _default_route），不再调大模型。
            routes[ident] = {
                "id": ident, "label": ident, "enabled": True,
                "query_type": "free", "kind": "route", "prompt": "",
                "sections": {}, "fields": [],
                "derived_template_source": "decision_model",
                "source_from_decision_model": True,
            }
            # 约束链第 3 环（与 settings.sync_decision_model_templates 一致）：
            # B 新类别 = 路由 label = 查询方式 id/label 三处中文同名。Web 新增
            # 类别原先只建 route，查询方式页看不到子项，这里补齐派生；custom
            # 标记让配置合并保留，derived 标记让删类别时只连带删这一条。
            from ...settings import _derived_query_method
            intents = data.setdefault("intents", [])
            if not isinstance(intents, list):
                intents = []
                data["intents"] = intents
            if not any(isinstance(i, dict) and i.get("id") == ident
                       for i in intents):
                intents.append(_derived_query_method(ident))
    elif kind == "rule":
        rules = (data.setdefault("policy", {}).setdefault("rules", {}))
        if not isinstance(rules, dict):
            rules = {}
            data["policy"]["rules"] = rules
        ident = _unique(_slug(label, "新规则"), rules)
        template = next((v for v in rules.values() if isinstance(v, dict)), {})
        rule = copy.deepcopy(template) if isinstance(template, dict) else {}
        rule.update({"label": label or ident, "enabled": True, "builtin": False})
        rules[ident] = rule
    elif kind == "intent":
        items = data.setdefault("intents", [])
        if not isinstance(items, list):
            items = []
            data["intents"] = items
        existing = {str(i.get("id")) for i in items if isinstance(i, dict)}
        ident = _unique("custom." + _slug(label, "查询").replace(" ", "_"), existing)
        order = max([int(i.get("order") or 0) for i in items
                     if isinstance(i, dict)] or [0]) + 10
        group = str(payload.get("group") or "").strip()
        routes_now = data.get("routes") or {}
        cats_now = data.get("decision_model_categories") or {}
        if group not in routes_now and group not in cats_now:
            group = "通用解析"
        items.append({
            "id": ident, "label": label or ident,
            "hint": str(payload.get("hint") or ""),
            "modalities": ["text", "image", "mixed"],
            "applicable": None,
            "primary_route": group,
            "prompt_override": "", "includes": [],
            "template_route": str(payload.get("template_route") or ""),
            "render_route": str(payload.get("render_route") or ""),
            "default_format": "static", "supported_formats": ["static"],
            "order": order, "enabled": True, "custom": True,
            "conflict_policy": "primary_wins", "token_budget": 1400,
            "prompt_version": "3.0.0", "schema_version": "1.0.0",
            "use_legacy_template": False,
        })
    elif kind == "route":
        routes = data.setdefault("routes", {})
        if not isinstance(routes, dict):
            routes = {}
            data["routes"] = routes
        ident = _unique(_slug(label, "新模板"), routes)
        # 唯一模板生成机制 = 复用背景（2026-12-09 A 决策）：与决策模型新建
        # 类别完全同构——只写空壳路由元数据，正文/字段/写作要求由 template_pack
        # 从背景解析。不再整份复制「通用解析」（旧 _default_route）。
        routes[ident] = {
            "id": ident, "label": label or ident, "enabled": True,
            "query_type": "free", "kind": "route", "prompt": "",
            "sections": {}, "fields": [],
            "derived_template_source": "user",
        }
    elif kind == "view":
        holder = data.setdefault("other_views", {})
        items = holder.setdefault("items", [])
        if not isinstance(items, list):
            items = []
            holder["items"] = items
        existing = {str(i.get("id")) for i in items if isinstance(i, dict)}
        ident = _unique("view." + _slug(label, "视角").replace(" ", "_"), existing)
        items.append({"id": ident, "label": label or ident,
                      "hint": str(payload.get("hint") or ""),
                      "prompt": str(payload.get("prompt") or ""),
                      "enabled": True, "order": len(items) + 1})
    elif kind == "provider":
        items = data.setdefault("search_providers", [])
        if not isinstance(items, list):
            items = []
            data["search_providers"] = items
        existing = {str(i.get("id")) for i in items if isinstance(i, dict)}
        ident = _unique("provider." + _slug(label, "搜索").replace(" ", "_"), existing)
        # SearchProvider.from_dict 要求 url_template 而非 url；前端只传 label，
        # 给带 %s 占位符的安全默认，避免新增后 load_settings 抛 KeyError。
        url_tpl = str(payload.get("url_template") or payload.get("url") or
                      "https://www.google.com/search?q=%s")
        if "%s" not in url_tpl and "{q}" not in url_tpl:
            url_tpl = url_tpl + ("&q=%s" if "?" in url_tpl else "?q=%s")
        items.append({"id": ident, "label": label or ident,
                      "url_template": url_tpl, "enabled": True})
    elif kind in ("field", "existing_field", "new_field"):
        # Task 8：两个入口分开——existing_field 只写 variant.fields（不复制描述符）；
        # new_field 把完整 FieldDescriptor 写进背景（唯一结构入口）并在当前作用域启用。
        # 旧 kind='field' 保留给历史调用方。空 rid 必须拒绝，否则会造出
        # 永远不会被提示词读到的 query_method: 空作用域。
        rid = str(payload.get("route_id") or selected_id or "").strip()
        if not rid:
            _reject("请先选中要编辑的模板，再操作字段")
        fid = str(payload.get("field_id") or label or "new_field").strip()
        title = str(payload.get("title") or label or "").strip()
        question = str(payload.get("question") or "").strip()
        from ...cards import (bg_add_field, bg_enable_field,
                              bg_apply_field_descriptor, _pack_scope)
        scope = _pack_scope(payload.get("scope"), rid)
        data = _seed_scope_fields(data, scope, rid)
        if kind == "existing_field":
            # 乙方案：从背景复制描述符副本到本类别；可带 parent/index 指定位置。
            parent = str(payload.get("parent") or "").strip() or None
            raw_index = payload.get("index")
            index = int(raw_index) if raw_index not in (None, "") else None
            if parent is not None or index is not None:
                from ...cards import bg_insert_field
                return bg_insert_field(data, scope, fid,
                                       parent=parent, index=index)
            return bg_enable_field(data, scope, fid)
        if kind == "new_field":
            descriptor = payload.get("descriptor")
            if isinstance(descriptor, str):
                try:
                    descriptor = json.loads(descriptor or "{}")
                except (ValueError, TypeError):
                    _reject("字段描述符不是合法 JSON")
            if not isinstance(descriptor, dict):
                descriptor = {"name": fid, "type": "text"}
            descriptor.setdefault("name", fid)
            if not descriptor.get("display_instruction") and (title or question):
                descriptor["display_instruction"] = question or title
            out = bg_apply_field_descriptor(data, scope, descriptor)
            if title:
                from ...cards import _section_text
                from ...template_pack import set_template_pack
                out = set_template_pack(out, scope,
                                        sections={fid: _section_text(title, question)})
            return out
        return bg_add_field(data, scope, fid, title, question)
    return data


def remove_item(data: dict, kind: str, item_id: str) -> dict:
    data = copy.deepcopy(data)
    ident = str(item_id or "")
    if kind == "category":
        if ident in PROTECTED["category"]:
            return data
        (data.get("decision_model_categories") or {}).pop(ident, None)
        (data.get("routes") or {}).pop(ident, None)
        removed = data.setdefault("removed_decision_categories", [])
        if isinstance(removed, list) and ident not in removed:
            removed.append(ident)
    elif kind == "rule":
        (data.get("policy") or {}).get("rules", {}).pop(ident, None)
    elif kind == "intent":
        items = data.get("intents") or []
        found = next((i for i in items if isinstance(i, dict)
                      and str(i.get("id")) == ident), None)
        data["intents"] = [i for i in items
                           if not (isinstance(i, dict) and str(i.get("id")) == ident)]
        if found is not None and not found.get("custom"):
            removed = data.setdefault("removed_intents", [])
            if isinstance(removed, list) and ident not in removed:
                removed.append(ident)
    elif kind == "route":
        (data.get("routes") or {}).pop(ident, None)
    elif kind == "view":
        holder = data.get("other_views") or {}
        holder["items"] = [i for i in (holder.get("items") or [])
                           if not (isinstance(i, dict) and str(i.get("id")) == ident)]
    elif kind == "provider":
        data["search_providers"] = [i for i in (data.get("search_providers") or [])
                                    if not (isinstance(i, dict)
                                            and str(i.get("id")) == ident)]
    elif kind == "field":
        # Task 7：改走背景版，从当前 variant 取消启用；背景描述符保留。
        # item_id 用「route_id:字段名」组合 id。
        rid, fid = ident, ""
        if ":" in ident:
            rid, fid = ident.split(":", 1)
        if not rid:
            _reject("请先选中要编辑的模板，再操作字段")
        from ...cards import bg_delete_field, _pack_scope
        scope = _pack_scope(None, rid)
        data = _seed_scope_fields(data, scope, rid)
        return bg_delete_field(data, scope, fid or ident)
    return data


def move_item(data: dict, kind: str, item_id: str, delta: int) -> dict:
    """字段卡上下移：Task 7 起只重排当前 variant 的启用字段表。

    item_id 用「route_id:字段名」组合 id，与字段删除一致；越界移动原样返回。
    """
    data = copy.deepcopy(data)
    if kind != "field":
        return data
    ident = str(item_id or "")
    rid, fid = ident, ""
    if ":" in ident:
        rid, fid = ident.split(":", 1)
    if not rid:
        _reject("请先选中要编辑的模板，再操作字段")
    from ...cards import bg_move_field, _pack_scope
    scope = _pack_scope(None, rid)
    data = _seed_scope_fields(data, scope, rid)
    return bg_move_field(data, scope, fid or ident, int(delta))


def update_item(data: dict, kind: str, item_id: str, payload: dict) -> dict:
    """结构化编辑：字段就改字段；只有 label 时保留原「改名」行为。"""
    data = copy.deepcopy(data)
    ident = str(item_id or "")
    label = str(payload.get("label") or "").strip()
    if kind == "field":
        # Task 8：payload 带完整 descriptor 时一次写背景（B 档全约束）；
        # 否则保留 Task 7 的 type/children 与写作要求两条路径。
        # ident 用「route_id:字段名」；空 rid 必须拒绝。
        rid, fid = ident, ""
        if ":" in ident:
            rid, fid = ident.split(":", 1)
        if not rid:
            _reject("请先选中要编辑的模板，再操作字段")
        from ...cards import (bg_edit_field, bg_edit_field_structure,
                              bg_apply_field_descriptor, _pack_scope)
        scope = _pack_scope(payload.get("scope"), rid)
        data = _seed_scope_fields(data, scope, rid)
        descriptor = payload.get("descriptor")
        if isinstance(descriptor, str):
            try:
                descriptor = json.loads(descriptor or "{}")
            except (ValueError, TypeError):
                _reject("字段描述符不是合法 JSON")
        if isinstance(descriptor, dict):
            descriptor.setdefault("name", fid or ident)
            return bg_apply_field_descriptor(data, scope, descriptor)
        kind_type = str(payload.get("type") or "").strip()
        children = payload.get("children")
        if isinstance(children, str):
            try:
                children = json.loads(children or "[]")
            except (ValueError, TypeError):
                children = []
        if kind_type:
            return bg_edit_field_structure(data, scope, fid or ident,
                                           kind_type, children)
        title = str(payload.get("label") or payload.get("title") or "").strip()
        question = str(payload.get("question") or "").strip()
        return bg_edit_field(data, scope, fid or ident, title, question)
    if kind == "category":
        # 类别名 + 判别描述两个字段：原生 cards.edit_category 会同步所有引用。
        name = str(payload.get("name") or label or "").strip()
        description = str(payload.get("description") or "").strip()
        if not name or ident in PROTECTED["category"]:
            return data
        if not description:
            description = str((data.get("decision_model_categories") or {}).get(ident) or "")
        try:
            from ...cards import edit_category
            return edit_category(data, ident, name, description)
        except ValueError:
            # edit_category 的校验失败是 CardValidationError（ValueError 子类）：
            # 沿用「不改数据」的既有行为。真正的配置损坏（KeyError/TypeError 等）
            # 不再被吞，交给 chain.py 的具名错误处理显示原因，排查不再零线索。
            return data
    if not label and kind != "rule":
        return data
    if kind == "rule":
        rule = (data.get("policy") or {}).get("rules", {}).get(ident)
        if isinstance(rule, dict):
            if label:
                rule["label"] = label
            for key in ("detector", "pattern", "feature", "description"):
                if key in payload:
                    rule[key] = str(payload.get(key) or "").strip() or (
                        None if key == "feature" else "")
    elif kind == "intent":
        for item in data.get("intents") or []:
            if isinstance(item, dict) and str(item.get("id")) == ident:
                if label:
                    item["label"] = label
                for key in ("hint", "primary_route", "template_route",
                            "render_route", "prompt_override", "followup_route",
                            "default_format"):
                    if key in payload:
                        item[key] = str(payload.get(key) or "")
                if "enabled" in payload:
                    item["enabled"] = bool(payload.get("enabled"))
                if "order" in payload:
                    try:
                        item["order"] = int(payload.get("order"))
                    except (TypeError, ValueError):
                        pass
                if "includes" in payload:
                    from .settings_io import _parse_includes
                    item["includes"] = _parse_includes(payload.get("includes"))
                break
    elif kind == "route":
        route = (data.get("routes") or {}).get(ident)
        if isinstance(route, dict):
            if label:
                route["label"] = label
    elif kind == "view":
        for item in ((data.get("other_views") or {}).get("items") or []):
            if isinstance(item, dict) and str(item.get("id")) == ident:
                item["label"] = label
                break
    elif kind == "provider":
        for item in data.get("search_providers") or []:
            if isinstance(item, dict) and str(item.get("id")) == ident:
                item["label"] = label
                break
    return data


def commit(settings, data: dict):
    save_config(data)
    return settings_from_data(data)
