"""测试侧迁移助手：把旧字段卡测试写的 routes 投影折算成 template_pack 权威写法。

12-08 定案后 compose_prompt 不再读 routes[rid].fields/sections。老测试模拟
"用户在字段卡上编辑"时仍直接改 routes，这里在断言前把同一份编辑按新权威
路径写回背景描述符 + 当前查询方式的 variant，保持测试意图不变。
"""
from __future__ import annotations

from typing import Any

from clipllm02.template_pack import set_template_pack


def project_route_fields_to_variant(data: dict[str, Any], route_id: str,
                                    intent_id: str) -> dict[str, Any]:
    """原地更新 data：routes 投影里的字段编辑 → 背景描述符 + 查询方式 variant。"""
    pack = (data.get("routes") or {}).get(route_id) or {}
    fields = pack.get("fields") or []
    out = data
    names: list[str] = []
    background_names = {str(f.get("name")) for f in
                        ((out.get("freeform_template") or {}).get("fields") or [])
                        if isinstance(f, dict)}
    for field in fields:
        if isinstance(field, dict) and field.get("name"):
            out = set_template_pack(out, None, descriptor=field)
            names.append(str(field["name"]))
        else:
            name = str(field)
            if name not in background_names:
                # 旧字符串形态字段按 text 补进背景（票32 兼容语义）
                out = set_template_pack(out, None,
                                        descriptor={"name": name, "type": "text"})
                background_names.add(name)
            names.append(name)
    # 12-09：真实 UI（settings.html fieldScope）按模板页选中的 route id 写变体，
    # 出厂变体也挂在 query_method:<route_id> 上。投影必须写同一作用域，否则
    # 用户编辑会被优先级更高的出厂变体盖掉。
    out = set_template_pack(out, f"query_method:{route_id}", fields=names,
                            sections=dict(pack.get("sections") or {}))
    # Settings 构造时是浅拷贝：必须原地更新同一个 freeform_template 对象，
    # 否则先构造 Settings 再投影的老测试看不到 variant。
    target = data.setdefault("freeform_template", {})
    if isinstance(target, dict) and isinstance(out.get("freeform_template"), dict):
        target.clear()
        target.update(out["freeform_template"])
    return data
