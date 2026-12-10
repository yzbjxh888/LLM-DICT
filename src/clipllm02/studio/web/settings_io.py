"""票 38：设置页九页控件回填、草稿落盘、校验（非冻结层）。

结构来自票 12 定稿盘点（settings_controls.py），样式与提示词正文不在此。
真实用户配置只经 config.save_config 写入；本模块不联网、不读 Key 明文。
"""
from __future__ import annotations

import copy
import json
from pathlib import Path

from ..config import save_config, settings_from_data
from .settings_controls import (
    COMBO_OPTIONS,
    CONTROL_SPEC,
    CONTROL_VALUE_SPEC,
    PAGE_NAMES,
    RADIO_VALUES,
    SELECTION_NAMES,
)

ROOT = Path(__file__).resolve().parents[4]


# --- 票 45：高级设置 JSON 回填（与原生 settings_dialog 同口径，不复制提示词正文） ---
def flat_decision_json(data: dict) -> dict:
    """平铺 {_instructions: 判别指令, 类别: 判别描述}；缺省指令回退内置。"""
    from ...desktop.gateway import SYSTEMONE_INSTRUCTIONS
    instructions = str(data.get("decision_model_instructions") or "")
    flat = {"_instructions": instructions if instructions.strip()
            else SYSTEMONE_INSTRUCTIONS}
    flat.update(data.get("decision_model_categories") or {})
    return flat


def route_json_for(data: dict, route_id: str) -> str:
    """一条路由的完整 JSON 文本（编辑区回填），走 settings 的单一事实源。

    方案 B：两条通用生图路由是按需下发的可编辑条目，未保存过时在
    ``data['routes']`` 里还不存在；此时用只读固定模板逐字复制出初始包，
    让提示词页能选中、回填、编辑并保存，而不是给出空白 JSON。
    """
    from ...settings import route_template_json
    routes = data.get("routes") or {}
    if not isinstance(routes, dict):
        routes = {}
    if str(route_id) not in routes:
        from .render_routes import default_route_pack
        seed = default_route_pack(str(route_id))
        if seed is not None:
            data = {**data, "routes": {**routes, str(route_id): seed}}
    return route_template_json(data, route_id)


# 控件名 -> 配置路径（点分；`@` 段 = 当前选中条目 id，由草稿里的
# __selected_item_id 解析）。没有实际配置键的按钮/说明/容器一律不进表，
# 由 HTML 侧走 triggerSettingAction / addSettingItem 等桥接槽。
CONTROL_TO_CONFIG = {
    # 外观
    "font_spin": "desktop_font_size",
    "dark_check": "desktop_dark_theme",
    # 知识库
    "library_check": "desktop_library_enabled",
    "library_dir_edit": "desktop_library_dir",
    # 模型与图片（v14 起模型三段在子对象里）
    "main_model_api_url": "main_model_config.main_model_api_url",
    "main_model_key": "main_model_config.main_model_key",
    "main_model_name": "main_model_config.main_model_name",
    "decision_model_api_url": "decision_model_config.main_model_api_url",
    "decision_model_key": "decision_model_config.main_model_key",
    "decision_model_name": "decision_model_config.main_model_name",
    "short_source_local": "short_classifier_source",
    "short_source_decision": "short_classifier_source",
    "vision_enabled_check": "image.vision_enabled",
    "image_default_combo": "desktop_vision_intent",
    "popup_max_mb_spin": "image.clipboard_popup_max_mb",
    "max_tokens_spin": "desktop_max_tokens",
    # 兼容旧控件名（配置键真实存在，但当前 100 项清单里已无此控件）
    "vision_prompt": "desktop_vision_prompt",
    "vision_intent": "desktop_vision_intent",
    # 其他视角
    "other_max_spin": "other_views.max_items",
    # 行为：快捷键 + 窗口行为
    "hotkey_edits['dismiss']": "hotkeys.dismiss",
    "hotkey_edits['back_to_detect']": "hotkeys.back_to_detect",
    "hotkey_edits['new_tab']": "hotkeys.new_tab",
    "hotkey_edits['close_tab']": "hotkeys.close_tab",
    "hotkey_edits['switch_tab']": "hotkeys.switch_tab",
    "hotkey_edits['open_input']": "hotkeys.open_input",
    "hotkey_edits['settings']": "hotkeys.settings",
    "hotkey_edits['vision']": "hotkeys.vision",
    "hotkey_edits['requery']": "hotkeys.requery",
    "hotkey_edits['search']": "hotkeys.search",
    "persistent_check": "desktop_persistent_window",
    "new_tab_check": "desktop_new_query_in_new_tab",
    "auto_hide_check": "desktop_auto_hide",
    "dup_spin": "desktop_dup_ttl",
    # 条目编辑：选中哪一条由 __selected_item_id 决定
    "route_label_edit": "routes.@.label",
    "intent_enabled": "intents.@.enabled",
    "intent_label_edit": "intents.@.label",
    "intent_hint_edit": "intents.@.hint",
    "intent_route_combo": "intents.@.primary_route",
    "intent_template_combo": "intents.@.template_route",
    "intent_render_combo": "intents.@.render_route",
    "intent_order_spin": "intents.@.order",
    "intent_includes_edit": "intents.@.includes",
    "intent_format_combo": "intents.@.default_format",
    "intent_prompt": "intents.@.prompt_override",
    "intent_followup_combo": "intents.@.followup_route",
    "other_label_edit": "other_views.items.@.label",
    "other_hint_edit": "other_views.items.@.hint",
    "other_prompt_edit": "other_views.items.@.prompt",
}

CONFIG_TO_PAGE = {
    "desktop_font_size": "外观", "desktop_dark_theme": "外观",
    "desktop_library_enabled": "知识库", "desktop_library_dir": "知识库",
    "desktop_max_tokens": "模型与图片", "desktop_vision_prompt": "模型与图片",
    "desktop_vision_intent": "模型与图片", "main_model_config": "模型与图片",
    "decision_model_config": "模型与图片", "short_classifier_source": "模型与图片",
    "image": "模型与图片", "hotkeys": "行为",
    "desktop_persistent_window": "行为", "desktop_new_query_in_new_tab": "行为",
    "desktop_auto_hide": "行为", "desktop_dup_ttl": "行为",
    "other_views": "其他视角", "routes": "提示词模板", "intents": "查询方式",
}


def _get_path(data, path: str, selected_id: str | None = None):
    node = data
    for part in path.split("."):
        if part == "@":
            if isinstance(node, list):
                node = next((i for i in node if isinstance(i, dict)
                             and str(i.get("id")) == str(selected_id)), None)
            elif isinstance(node, dict):
                node = node.get(str(selected_id))
            else:
                return None
            if node is None:
                return None
        elif isinstance(node, dict):
            node = node.get(part)
        else:
            return None
    return node


def _set_path(data: dict, path: str, value, selected_id: str | None = None) -> bool:
    parts = path.split(".")
    node = data
    for index, part in enumerate(parts):
        last = index == len(parts) - 1
        if part == "@":
            if isinstance(node, list):
                found = next((i for i in node if isinstance(i, dict)
                              and str(i.get("id")) == str(selected_id)), None)
                if found is None:
                    return False
                node = found
            elif isinstance(node, dict):
                key = str(selected_id)
                if key not in node:
                    return False
                node = node[key]
            else:
                return False
            continue
        if last:
            node[part] = value
            return True
        child = node.get(part) if isinstance(node, dict) else None
        if not isinstance(child, (dict, list)):
            child = {}
            node[part] = child
        node = child
    return False


def _parse_includes(text) -> list[dict]:
    """`route:s|a, route2:b` -> includes 对象数组（与设置对话框同口径）。"""
    out = []
    for chunk in str(text or "").split(","):
        chunk = chunk.strip()
        if ":" not in chunk:
            continue
        route_id, sections = chunk.split(":", 1)
        parts = [s.strip() for s in sections.split("|") if s.strip()]
        if route_id.strip() and parts:
            out.append({"route_id": route_id.strip(), "sections": parts,
                        "as": "补充片段"})
    return out


def _is_true(value) -> bool:
    return str(value).strip().lower() in ("1", "true", "on", "yes")


def _value(settings, name: str, kind: str, label: str) -> str:
    if kind == "QLabel":
        return str(label)
    key = CONTROL_TO_CONFIG.get(name)
    if key is None:
        return ""
    if name in RADIO_VALUES:
        source = (getattr(settings, "data", {}) or {}).get(
            "short_classifier_source", "decision_model")
        return "true" if str(source) == RADIO_VALUES[name] else "false"
    if "@" in key:                       # 条目编辑：选中前留空，选中后由 HTML 回填
        return ""
    data = getattr(settings, "data", {}) or {}
    try:
        value = _get_path(data, key)
    except Exception:
        value = None
    if value is None:
        value = data.get(key, "")
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)
    return str(value)


def _combo_options(settings, name: str) -> list[dict]:
    raw = COMBO_OPTIONS.get(name)
    if not raw:
        return []
    data = getattr(settings, "data", {}) or {}
    routes = data.get("routes") or {}
    intents = data.get("intents") or []
    if not isinstance(routes, dict):
        routes = {}
    if not isinstance(intents, list):
        intents = []
    from .render_routes import is_render_route, render_options
    route_options = [
        {"value": str(rid), "label": str((routes[rid] or {}).get("label") or rid)}
        for rid in sorted(routes)]
    # 可编辑生图路由未落盘时也要在提示词模板库下拉里可选。
    for option in render_options():
        if option["value"] not in routes:
            route_options.append(option)
    out: list[dict] = []
    for entry in raw:
        if isinstance(entry, dict):
            out.append(dict(entry))
        elif entry == "@placeholder":
            out.append({"value": "", "label": "请选择模板"})
        elif entry == "@placeholder_none":
            out.append({"value": "", "label": "（不指定）"})
        elif entry == "@routes":
            out.extend(route_options)
        elif entry == "@vision_intents":
            for item in intents:
                if not isinstance(item, dict):
                    continue
                rid = str(item.get("primary_route") or "")
                vision = bool((routes.get(rid) or {}).get("vision"))
                if vision or str(item.get("id") or "").startswith("image."):
                    if item.get("enabled", True):
                        out.append({"value": str(item.get("id") or ""),
                                    "label": str(item.get("label") or item.get("id") or "")})
        elif entry == "@text_routes":
            for rid in sorted(routes):
                if (routes[rid] or {}).get("vision") or is_render_route(rid):
                    continue
                out.append({"value": str(rid),
                            "label": "指定模板：" + str(
                                (routes[rid] or {}).get("label") or rid)})
        elif entry == "@render_templates":
            out.extend(render_options())
    return out


def _containers(settings) -> dict:
    data = getattr(settings, "data", {}) or {}
    cats = [{"id": str(k), "label": str(k),
             "description": str((data.get("decision_model_categories") or {}).get(k) or ""),
             "locked": str(k) == "通用解析"}
            for k in (data.get("decision_model_categories") or {})]
    rules = []
    for rid, rule in ((data.get("policy") or {}).get("rules") or {}).items():
        if isinstance(rule, dict):
            rules.append({"id": str(rid),
                          "label": str(rule.get("label") or rid),
                          "locked": bool(rule.get("locked")),
                          "description": str(rule.get("description") or ""),
                          "detector": str(rule.get("detector") or "regex"),
                          "pattern": str(rule.get("pattern") or ""),
                          "feature": str(rule.get("feature") or "")})
    tree = []
    groups: dict[str, dict] = {}
    for name in cats:
        groups[name["id"]] = {"id": name["id"], "label": name["label"],
                              "items": []}
    for item in data.get("intents") or []:
        if isinstance(item, dict):
            entry = {"id": str(item.get("id") or ""),
                     "label": str(item.get("label") or item.get("id") or ""),
                     "group": str(item.get("primary_route") or ""),
                     "locked": str(item.get("id")) == "image.ocr",
                     "custom": bool(item.get("custom")),
                     "hint": str(item.get("hint") or ""),
                     "template_route": str(item.get("template_route") or ""),
                     "render_route": str(item.get("render_route") or ""),
                     "order": item.get("order", 100),
                     "includes": str(item.get("includes") or ""),
                     "default_format": str(item.get("default_format") or "static"),
                     "prompt_override": str(item.get("prompt_override") or ""),
                     "followup_route": str(item.get("followup_route") or ""),
                     "enabled": bool(item.get("enabled", True))}
            tree.append(entry)
            rid = entry["group"]
            if rid not in groups:
                groups[rid] = {
                    "id": rid,
                    "label": rid or "未分组（自由输入）",
                    "items": [],
                }
            groups[rid]["items"].append(entry)
    views = []
    for item in ((data.get("other_views") or {}).get("items") or []):
        if isinstance(item, dict):
            views.append({"id": str(item.get("id") or ""),
                          "label": str(item.get("label") or item.get("id") or ""),
                          "enabled": bool(item.get("enabled", True))})
    providers = []
    for item in (data.get("search_providers") or []):
        if isinstance(item, dict):
            providers.append({"id": str(item.get("id") or ""),
                              "label": str(item.get("label") or item.get("id") or ""),
                              "enabled": bool(item.get("enabled", True))})
    return {"category_cards": cats, "rule_cards": rules, "query_methods": tree,
            "query_groups": [groups[k] for k in groups],
            "other_views": views, "search_providers": providers}


def _fixed_templates() -> list[dict]:
    path = ROOT / "spec" / "builtin_render_templates.json"
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raw = {}
    items = raw.get("templates") or raw.get("items") or []
    if isinstance(items, dict):
        items = [{"id": k, **v} if isinstance(v, dict) else {"id": k}
                 for k, v in items.items()]
    out = [{"id": str(i.get("id") or ""),
            "label": str(i.get("label") or i.get("id") or ""),
            "editable": False} for i in items]
    return out or [
        {"id": "render.static", "label": "静态图", "editable": False},
        {"id": "render.interactive", "label": "交互图", "editable": False}]


def build_settings_payload(settings, selected_route: str = "") -> dict:
    """构造设置页下发数据。

    selected_route：当前选中的模板 id。route_combo 不在 CONTROL_TO_CONFIG
    里，_value 恒返回空，导致每次 feed 重绘都把下拉框冲回「请选择模板」，
    selectedItem.route 跟着变空、字段按钮被守卫挡回。显式传入时覆盖
    route_combo 的 value，让选中态跨刷新保持（新建后自动选中即靠此）。
    """
    pages = []
    for page in PAGE_NAMES:
        controls = []
        for pg, name, kind, label in CONTROL_SPEC:
            if pg != page:
                continue
            value = _value(settings, name, kind, label)
            if name == "route_combo" and selected_route:
                value = str(selected_route)
            control = {"name": name, "kind": kind, "label": label,
                       "value": value}
            spec = CONTROL_VALUE_SPEC.get(name, {})
            for field in ("type", "min", "max"):
                if field in spec:
                    control[field] = spec[field]
            if name in RADIO_VALUES:
                control["radio_value"] = RADIO_VALUES[name]
            if kind == "QComboBox":
                control["options"] = _combo_options(settings, name)
            controls.append(control)
        pages.append({"name": page, "controls": controls})
    data = getattr(settings, "data", {}) or {}
    # 票 45：提示词页字段卡/字段库/高级 JSON 需要的数据一并下发。
    field_library = []
    try:
        from ..field_library import factory_field_library
        field_library = factory_field_library()
    except Exception:
        pass
    routes_brief = []
    # Task 7：字段卡读有效模板（背景+variant），与字段动作写入同一事实源；
    # routes[rid].fields/sections 只是出厂种子，编辑后不再反映最新状态。
    from ...template_pack import resolve_effective_template
    for rid, pack in (data.get("routes") or {}).items():
        if not isinstance(pack, dict):
            continue
        from ...field_descriptor import field_names
        scope = f"query_method:{rid}"
        # 未编辑过的 route：用自身投影字段播种一份临时视图（不写盘），
        # 保证各模板页仍显示自己的出厂字段，而非全局 default_fields。
        from .settings_actions import _seed_scope_fields
        view = _seed_scope_fields(data, scope, rid)
        effective = resolve_effective_template(view, scope)
        eff_fields = effective.get("fields") or []
        routes_brief.append({
            "id": str(rid), "label": str(pack.get("label") or rid),
            "fields": [str(f.get("name")) for f in eff_fields
                       if isinstance(f, dict) and f.get("name")],
            "field_specs": eff_fields,  # 完整描述符，来自有效视图
            "sections": effective.get("sections") or {},
            "prompt": str(effective.get("prompt") or pack.get("prompt") or ""),
            "editable": True,
        })
    # 方案 B：两条通用生图模板作为普通可编辑路由出现在提示词模板库里；
    # 出厂没有写进 builtin_settings.json，这里按需合成，保存后才落盘。
    from .render_routes import GENERIC_RENDER_ROUTES, effective_prompt
    from ...field_descriptor import field_names
    for rid in GENERIC_RENDER_ROUTES:
        pack = (data.get("routes") or {}).get(rid)
        if isinstance(pack, dict):
            fields = [str(f) for f in field_names(pack.get("fields") or [])]
            specs = pack.get("fields") or []
            label = str(pack.get("label") or rid)
        else:
            from .render_routes import default_route_pack
            seed = default_route_pack(rid) or {}
            fields = [str(f) for f in field_names(seed.get("fields") or [])]
            specs = seed.get("fields") or []
            label = str(seed.get("label") or rid)
        routes_brief.append({
            "id": rid, "label": label, "fields": fields,
            "field_specs": specs,  # 票47 阶段B
            "sections": (pack or {}).get("sections") or {},
            "prompt": str(effective_prompt(data, rid) or ""),
            "editable": True,
        })
    # Task 6：母模板背景 / 变体 / 有效模板一并下发，供 Web 字段编辑器使用。
    from ..field_library import factory_field_library_descriptors
    from ...template_pack import resolve_effective_template
    mother_fields = factory_field_library_descriptors(data)
    tpl = data.get("freeform_template") or {}
    variants = tpl.get("variants") if isinstance(tpl, dict) else None
    effective = resolve_effective_template(data, None)
    return {"page": "settings", "pages": pages,
            "containers": _containers(settings),
            "fixed_templates": _fixed_templates(),
            "field_library": field_library, "routes": routes_brief,
            "mother_fields": mother_fields,
            "variants": copy.deepcopy(variants) if isinstance(variants, dict) else {},
            "effective_template": effective,
            "decision_json": flat_decision_json(data)}


def effective_template_for_scope(data: dict, scope: str) -> str:
    """只读：给定作用域的解析后有效模板（排错视图 / JS 按需取用）。

    有 query_method id 时沿用首编播种做内存视图，保证与字段卡显示一致；
    绝不写盘、绝不改背景本体。
    """
    from ...template_pack import resolve_effective_template
    try:
        from .settings_actions import _seed_scope_fields
        text = str(scope or "").strip()
        rid = text.split("/", 1)[0].removeprefix("query_method:") if text else ""
        view = _seed_scope_fields(data, text, rid) if rid else data
        return json.dumps(resolve_effective_template(view, text or None),
                          ensure_ascii=False)
    except Exception:
        return "{}"


def validate_draft(base_data: dict, draft: dict) -> list[dict]:
    """校验数字范围与快捷键冲突；返回带 page 的错误列表，不写盘。"""
    errors = []
    hotkeys: dict[str, str] = {}
    for (page, name), value in draft.items():
        if name in SELECTION_NAMES.values():
            continue
        spec = CONTROL_VALUE_SPEC.get(name, {})
        if spec.get("type") == "int":
            try:
                number = int(str(value))
            except (TypeError, ValueError):
                errors.append({"page": page, "name": name,
                               "message": f"{name} 必须是整数"})
                continue
            low, high = spec.get("min"), spec.get("max")
            if low is not None and high is not None and not low <= number <= high:
                errors.append({"page": page, "name": name,
                               "message": f"{name} 范围 {low}-{high}"})
        elif spec.get("type") == "keyseq":
            text = str(value or "")
            if text:
                if text in hotkeys:
                    errors.append({"page": page, "name": name,
                                   "message": f"快捷键 {text} 重复占用"})
                hotkeys[text] = name
    return errors


def _convert(name: str, value, value_type: str):
    if value_type == "bool":
        return _is_true(value)
    if value_type == "int":
        return int(str(value))
    if value_type == "includes":
        return _parse_includes(value)
    if value_type == "radio":
        return _is_true(value)
    if value_type == "json":
        if isinstance(value, (dict, list)):
            return value
        return json.loads(str(value))
    return str(value)


def apply_draft(base_data: dict, draft: dict) -> dict:
    """类型感知地把草稿写进配置深拷贝；不修改入参、不写盘。"""
    data = copy.deepcopy(base_data)
    selections = {page: str(value) for (page, name), value in draft.items()
                  if name in SELECTION_NAMES.values()}
    source_changed = ""
    for (page, name), value in draft.items():
        if name in SELECTION_NAMES.values():
            continue
        key = CONTROL_TO_CONFIG.get(name)
        if key is None:
            continue                      # 只读说明 / 按钮 / 容器：无配置键
        selected_id = selections.get(page)
        if name in RADIO_VALUES:
            if _is_true(value):
                source_changed = RADIO_VALUES[name]
            continue
        value_type = CONTROL_VALUE_SPEC.get(name, {}).get("type", "str")
        try:
            converted = _convert(name, value, value_type)
        except (TypeError, ValueError):
            continue                      # 校验阶段已拦下数字越界，这里只兜底
        if not _set_path(data, key, converted, selected_id=selected_id):
            continue
        if name == "intent_format_combo":
            item = _get_path(data, "intents.@", selected_id=selected_id)
            if isinstance(item, dict):
                formats = list(item.get("supported_formats") or [])
                if converted not in formats:
                    formats.insert(0, converted)
                item["supported_formats"] = formats or [converted]
    if source_changed:
        data["short_classifier_source"] = source_changed
        data["local_classifier_enabled"] = source_changed == "local_classifier"
        data["decision_model_enabled"] = source_changed == "decision_model"
    return data


def save_draft(settings, draft: dict):
    """返回 (新 Settings, 错误列表)；校验失败不写盘。"""
    base = copy.deepcopy(getattr(settings, "data", {}) or {})
    errors = validate_draft(base, draft)
    if errors:
        return None, errors
    data = apply_draft(base, draft)
    save_config(data)
    return settings_from_data(data), []
