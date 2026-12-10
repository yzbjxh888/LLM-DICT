"""票32 Gate：字段描述对象（FieldDescriptor）的请求侧契约。

只验提示词组装文本、字段声明与 schema 校验；不调模型、不渲染返回内容。
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = json.loads((ROOT / "tests/fixtures/schema.json").read_text(
    encoding="utf-8"))
FIELD_DEF = SCHEMA["$defs"]["FieldDescriptor"]
EXPECTED_FIELDS = [
    "title", "what_is_it", "core_meaning", "structure", "examples",
    "background", "perspectives", "caveats",
]


def _validate_descriptor(item, definition, path: str) -> list[str]:
    """按 schema.json 的 FieldDescriptor 子集（required/type/enum/items）校验。"""
    errors: list[str] = []
    if not isinstance(item, dict):
        return [f"{path}: 字段必须是对象，实际 {type(item).__name__}"]
    for key in definition.get("required", ()):
        if key not in item:
            errors.append(f"{path}: 缺必填 {key}")
    for key, value in item.items():
        spec = definition.get("properties", {}).get(key)
        if spec is None:
            continue
        expected = spec.get("type")
        if expected == "string" and not isinstance(value, str):
            errors.append(f"{path}.{key}: 应为 string")
        elif expected == "array" and not isinstance(value, list):
            errors.append(f"{path}.{key}: 应为 array")
        elif expected == "object" and not isinstance(value, dict):
            errors.append(f"{path}.{key}: 应为 object")
        if "enum" in spec and value not in spec["enum"]:
            errors.append(f"{path}.{key}: {value!r} 不在枚举 {spec['enum']}")
        if key == "children" and isinstance(value, list):
            child_def = spec["items"]
            for i, child in enumerate(value):
                errors.extend(_validate_descriptor(
                    child, child_def, f"{path}.children[{i}]"))
    return errors


def _settings_with_descriptors():
    from clipllm02 import load_defaults
    from clipllm02.template_pack import set_template_pack
    settings = load_defaults()
    fields = [
        {"name": "title", "type": "text", "display_instruction": "简短标题"},
        {"name": "structure", "type": "object",
         "display_instruction": "对象，按子字段返回",
         "children": [{"name": "kind", "type": "text"},
                      {"name": "parts", "type": "list"}]},
        {"name": "code", "type": "code", "display_instruction": "源码原样"},
    ]
    intent = settings.intent("general.explain")
    assert intent is not None
    # 12-08 定案：字段编辑写权威层（背景描述符 + 查询方式变体），
    # routes 投影不再参与组装。
    out = settings.data
    for field in fields:
        out = set_template_pack(out, None, descriptor=field)
    out = set_template_pack(out, f"query_method:通用解析",
                            fields=[f["name"] for f in fields], sections={})
    settings.data["freeform_template"] = out["freeform_template"]
    return settings, intent


def test_contract_expands_descriptors_by_type_and_children():
    from clipllm02.prompts import compose_prompt
    settings, intent = _settings_with_descriptors()
    prompt = compose_prompt(intent, settings).prompt
    assert "字段范围：" not in prompt, prompt          # 旧句式必须消失
    assert "按 type 返回" in prompt, prompt            # 新契约明示形态约束
    assert "title(text)" in prompt, prompt
    assert "structure(object)" in prompt, prompt
    assert "code(code)" in prompt, prompt
    assert "\n  kind(text)" in prompt or "  kind(text)" in prompt, prompt
    assert "parts(list)" in prompt, prompt
    assert "字符串" in prompt and "数组" in prompt, prompt


def test_generic_template_fields_are_descriptors_without_string_form():
    from clipllm02 import prompts as prompts_mod
    fields = prompts_mod.GENERIC_TEMPLATE["fields"]
    assert isinstance(fields, list) and len(fields) == 8
    assert not any(isinstance(f, str) for f in fields), fields
    assert [f["name"] for f in fields] == EXPECTED_FIELDS
    assert all(f["type"] in ("text", "list", "object", "code", "html")
               for f in fields)
    assert all("display_instruction" in f for f in fields)
    # sections 只从字段描述派生，不再双份维护；settings.py 仍可读它。
    sections = prompts_mod.GENERIC_TEMPLATE["sections"]
    for field in fields:
        if field["name"] in sections:
            assert field["display_instruction"] in sections[field["name"]]


def test_factory_routes_fields_validate_against_field_descriptor_schema():
    from clipllm02 import load_defaults
    settings = load_defaults()
    errors: list[str] = []
    count = 0
    for route_id, pack in settings.routes.items():
        for i, field in enumerate(pack.get("fields") or ()):
            count += 1
            errors.extend(_validate_descriptor(
                field, FIELD_DEF, f"{route_id}[{i}]"))
    assert count >= 50, count
    assert errors == [], errors[:8]


def test_legacy_string_field_array_is_read_as_text_without_crashing():
    from clipllm02.prompts import compose_prompt
    from tests._prompt_authority import project_route_fields_to_variant
    settings, intent = _settings_with_descriptors()
    settings.routes["通用解析"]["fields"] = ["title", "legacy_answer"]
    project_route_fields_to_variant(settings.data, "通用解析", intent.id)
    composed = compose_prompt(intent, settings)
    assert "title(text)" in composed.prompt
    assert "legacy_answer(text)" in composed.prompt
    assert composed.fields == ("title", "legacy_answer")
