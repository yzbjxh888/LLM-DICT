"""方案 B：可编辑的「通用生图模板」与只读固定渲染器之间的桥。

设计约束（ADR-011 决定 3 / spec/builtin_render_templates.json C-003）：
- ``spec/builtin_render_templates.json`` 里的 render.static / render.interactive
  是只读渲染器，editable=False 永不变；本模块不改那个文件。
- 提示词模板库里下发的是两条**普通可编辑路由** gen.static / gen.interactive，
  初始 prompt 从固定模板逐字复制。用户在设置页改的是这两条路由的 prompt；
  固定渲染器只负责格式校验、库绑定与结果页渲染。
- 不在 settings.py / app.py 等冻结层动手：两条路由按需在 settings_io 的
  下发视图里合成，真要编辑保存时才写进 settings.data['routes']。
"""
from __future__ import annotations

from copy import deepcopy

# 可编辑路由 id -> 固定只读渲染器 id。用 gen.* 避免与固定模板 id 撞名。
GENERIC_RENDER_ROUTES: dict[str, str] = {
    "gen.static": "render.static",
    "gen.interactive": "render.interactive",
}


def fixed_id_for(route_id: str) -> str | None:
    """可编辑生图路由 id -> 固定模板 id；不是生图路由则 None。"""
    return GENERIC_RENDER_ROUTES.get(str(route_id or ""))


def is_render_route(route_id: str) -> bool:
    return fixed_id_for(route_id) is not None


def render_options() -> list[dict]:
    """供 @render_templates 动态池使用，标签取自只读模板的中文名。"""
    from .settings_io import _fixed_templates
    by_id = {item["id"]: item for item in _fixed_templates()}
    return [
        {"value": route_id,
         "label": "生图模板：" + str(by_id.get(fixed, {}).get("label") or fixed)}
        for route_id, fixed in GENERIC_RENDER_ROUTES.items()
    ]


def default_route_pack(route_id: str) -> dict | None:
    """一条可编辑生图路由的出厂内容；prompt 逐字复制自固定模板。"""
    fixed_id = fixed_id_for(route_id)
    if fixed_id is None:
        return None
    from ..fixed_render import get_fixed_template
    template = get_fixed_template(fixed_id)
    return {
        "id": route_id,
        "label": "生图模板·" + template.label,
        "enabled": True,
        "query_type": route_id,
        "kind": "render",
        "prompt": template.prompt,
        "fields": [
            {"name": "query_type", "type": "text"},
            {"name": "code", "type": "code"},
        ],
        "sections": {
            "query_type": "【输出格式】固定为 " + route_id,
            "code": "【图表代码】完整 HTML+JS 片段",
        },
        # 只标记来源，不复制 settings.editable=False 的只读语义。
        "derived_template_source": "generic_render",
        "fixed_template_id": fixed_id,
    }


def user_route_pack(data: dict, route_id: str) -> dict | None:
    """已落盘的可编辑路由（用户改过 prompt 后优先用这一份）。"""
    routes = (data or {}).get("routes") or {}
    pack = routes.get(route_id) if isinstance(routes, dict) else None
    return pack if isinstance(pack, dict) else None


def effective_prompt(data: dict, route_id: str) -> str | None:
    """用户编辑过的 prompt 优先；未编辑时用固定模板逐字复制的正文。"""
    pack = user_route_pack(data, route_id)
    if pack is not None and str(pack.get("prompt") or "").strip():
        return str(pack["prompt"])
    default = default_route_pack(route_id)
    return str(default["prompt"]) if default else None
