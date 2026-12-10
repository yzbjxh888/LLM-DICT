"""字段描述对象（FieldDescriptor）的唯一运行时所有者。

权威定义：spec/field-schema.json。三类信息在这里分开登记、共用一份定义：
- 结构：type / children（本地 $ref 递归） / items（标准 JSON Schema 片段）
- 写作语义：display_instruction
- 呈现声明：render_html

规范化、提示词展开、递归校验、输出契约投影全部在本模块实现，其它模块
不得再各自写一套字段递归。项目 dependencies=[]，这里只实现用到的 schema
子集并正确解析本地 $ref，不引入第三方依赖。
"""
from __future__ import annotations

import copy
import json
import os
from pathlib import Path
from typing import Any

FIELD_TYPES = ("text", "list", "object", "code", "html")

TYPE_SHAPES = {
    "text": "字符串",
    "list": "数组",
    "object": "对象，按下列子字段返回",
    "code": "字符串，源码原样，不做公式转换",
    "html": "字符串，HTML 片段",
}

_SCHEMA_FILE = "field-schema.json"
_SCHEMA_CACHE: dict[str, dict[str, Any]] = {}
_MAX_DEPTH = 32


def _spec_root(spec_dir: str | Path | None = None) -> Path:
    if spec_dir:
        return Path(spec_dir)
    return Path(os.environ.get(
        "CLIPLLM02_SPEC_DIR", str(Path(__file__).resolve().parents[2] / "spec")))


def load_field_schema(spec_dir: str | Path | None = None) -> dict[str, Any]:
    """读唯一权威 schema；按 spec 目录缓存，避免每次组装提示词都读盘。"""
    root = _spec_root(spec_dir)
    key = str(root)
    if key not in _SCHEMA_CACHE:
        path = root / _SCHEMA_FILE
        _SCHEMA_CACHE[key] = json.loads(path.read_text(encoding="utf-8"))
    return _SCHEMA_CACHE[key]


def field_descriptor_definition(
        spec_dir: str | Path | None = None,
        root: dict[str, Any] | None = None) -> dict[str, Any]:
    """取权威 FieldDescriptor 定义（调用方也可传入自己的定义做兼容校验）。"""
    schema = root if root is not None else load_field_schema(spec_dir)
    return schema["$defs"]["FieldDescriptor"]


def _resolve_ref(root: dict[str, Any], node: Any) -> Any:
    """解析本地 $ref（#/$defs/...）；遇到循环或非本地引用直接报错。"""
    seen: set[str] = set()
    while isinstance(node, dict) and "$ref" in node:
        ref = node["$ref"]
        if ref in seen:
            raise ValueError(f"循环 $ref：{ref}")
        seen.add(ref)
        if not isinstance(ref, str) or not ref.startswith("#/"):
            raise ValueError(f"只支持本地 $ref：{ref}")
        current: Any = root
        for token in ref[2:].split("/"):
            token = token.replace("~1", "/").replace("~0", "~")
            if not isinstance(current, dict) or token not in current:
                raise ValueError(f"$ref 指向不存在的定义：{ref}")
            current = current[token]
        node = current
    return node


def _validate_value(value: Any, spec: Any, root: dict[str, Any], path: str,
                    errors: list[str]) -> None:
    """校验 schema 的 type/required/properties/items/enum/minLength 子集。"""
    spec = _resolve_ref(root, spec)
    if not isinstance(spec, dict):
        return
    expected = spec.get("type")
    if expected == "object":
        if not isinstance(value, dict):
            errors.append(f"{path}: 应为 object")
            return
        for key in spec.get("required", ()):
            if key not in value:
                errors.append(f"{path}: 缺必填 {key}")
        for key, sub_spec in (spec.get("properties") or {}).items():
            if key in value:
                _validate_value(value[key], sub_spec, root,
                                f"{path}.{key}", errors)
    elif expected == "array":
        if not isinstance(value, list):
            errors.append(f"{path}: 应为 array")
            return
        item_spec = spec.get("items")
        if item_spec is not None:
            for index, item in enumerate(value):
                _validate_value(item, item_spec, root,
                                f"{path}[{index}]", errors)
    elif expected == "string":
        if not isinstance(value, str):
            errors.append(f"{path}: 应为 string")
        elif "minLength" in spec and len(value) < spec["minLength"]:
            errors.append(f"{path}: 长度不足 {spec['minLength']}")
    elif expected == "boolean" and not isinstance(value, bool):
        errors.append(f"{path}: 应为 boolean")
    elif expected in ("integer", "number"):
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            errors.append(f"{path}: 应为 {expected}")
    if "enum" in spec and value not in spec["enum"]:
        errors.append(f"{path}: {value!r} 不在枚举 {spec['enum']}")


def validate_field_descriptors(fields: Any,
                               definition: dict[str, Any] | None = None,
                               path: str = "fields",
                               spec_dir: str | Path | None = None) -> list[str]:
    """按权威 FieldDescriptor 递归校验字段数组。

    definition 可传入调用方自己的定义（旧版测试/探针仍传 tests/fixtures 的
    FieldDescriptor）；不传时用 spec/field-schema.json。$ref 从权威 schema
    解析，因此深层子字段的非法 type/结构不会再被静默放过。
    """
    root = load_field_schema(spec_dir)
    definition = definition or field_descriptor_definition(root=root)
    errors: list[str] = []
    _validate_value(fields, {"type": "array", "items": definition},
                    root, path, errors)
    return errors


def validate_value_against_schema(value: Any, schema: dict[str, Any],
                                  path: str = "output",
                                  spec_dir: str | Path | None = None) -> list[str]:
    """按标准 JSON Schema 子集校验一次模型输出（复用字段校验的同一套规则）。"""
    root = load_field_schema(spec_dir)
    errors: list[str] = []
    _validate_value(value, schema, root, path, errors)
    return errors


def _normalize(fields: Any, depth: int) -> list[dict[str, Any]]:
    if depth > _MAX_DEPTH:
        return []
    result: list[dict[str, Any]] = []
    seen: set[str] = set()
    for field in fields or ():
        if isinstance(field, str):
            item: dict[str, Any] = {"name": field, "type": "text"}
        elif isinstance(field, dict):
            item = copy.deepcopy(field)
            item.setdefault("type", "text")
        else:
            continue
        name = str(item.get("name") or "").strip()
        if name:
            if name in seen:
                continue  # 重名字段保留第一份，不让下游拿到两个同名槽
            seen.add(name)
        children = item.get("children")
        if isinstance(children, list):
            item["children"] = _normalize(children, depth + 1)
        result.append(item)
    return result


def normalize_fields(fields: Any) -> list[dict[str, Any]]:
    """老字符串数组按 text 读成描述对象；递归保留任意深度子字段并按名去重。"""
    return _normalize(fields, 0)


def field_names(fields: Any) -> tuple[str, ...]:
    """ComposedPrompt.fields 仍是字段名字符串，下游缓存/预览语义不变。"""
    return tuple(str(f.get("name") or "") for f in normalize_fields(fields)
                 if f.get("name"))


def _walk(fields: Any, depth: int, lines: list[str]) -> None:
    if depth > _MAX_DEPTH:
        return
    for field in normalize_fields(fields):
        name = str(field.get("name") or "")
        kind = str(field.get("type") or "text")
        instruction = str(field.get("display_instruction") or "").strip()
        lines.append(f"{'  ' * depth}{name}({kind})："
                     f"{instruction or TYPE_SHAPES.get(kind, kind)}")
        children = field.get("children")
        if isinstance(children, list) and children:
            _walk(children, depth + 1, lines)


def render_field_descriptors(fields: Any) -> str:
    """每个字段一行 name(type)：写作要求；子字段递归缩进展开。"""
    lines: list[str] = []
    _walk(fields, 0, lines)
    return "\n".join(lines)


def field_guidance(fields: Any,
                   section_map: dict[str, Any] | None = None
                   ) -> list[tuple[int, str, str]]:
    """提示词写作要求的递归数据源：(缩进深度, 字段名, 原始要求)。

    section_map 里用户改过的文案优先，任意深度按字段名覆盖；没有该键才用
    descriptor 自带的 display_instruction。文案清洗仍由 prompts 负责。
    """
    out: list[tuple[int, str, str]] = []

    def walk(items: Any, depth: int) -> None:
        if depth > _MAX_DEPTH:
            return
        for field in normalize_fields(items):
            name = str(field.get("name") or "")
            if name in (section_map or {}):
                raw = str((section_map or {})[name] or "")
            else:
                raw = str(field.get("display_instruction") or "")
            out.append((depth, name, raw))
            children = field.get("children")
            if isinstance(children, list) and children:
                walk(children, depth + 1)

    walk(fields, 0)
    return out


def _json_schema_for(field: dict[str, Any], depth: int) -> dict[str, Any]:
    """把兼容别名投影成标准 JSON Schema；递归处理 children/items。"""
    kind = str(field.get("type") or "text")
    instruction = str(field.get("display_instruction") or "").strip()
    result: dict[str, Any] = {}
    if instruction:
        result["description"] = instruction
    if field.get("render_html"):
        result["x-ui"] = {"render_html": str(field["render_html"])}

    # Task 2：把权威 FieldDescriptor 登记的约束关键词投影到输出契约，
    # 让同一份 schema 同时当模板、返回校验规则与 response_format。
    enum = field.get("enum")
    if isinstance(enum, list) and enum:
        result["enum"] = copy.deepcopy(enum)
    if "minLength" in field:
        try:
            result["minLength"] = int(field["minLength"])
        except (TypeError, ValueError):
            pass

    children = field.get("children")
    if isinstance(children, list) and children:
        props = {str(child.get("name")): _json_schema_for(child, depth + 1)
                 for child in normalize_fields(children)
                 if child.get("name")}
        own_required = field.get("required")
        required = (list(own_required) if isinstance(own_required, list)
                    else list(props))
        child_schema: dict[str, Any] = {
            "type": "object", "properties": props, "required": required}
    else:
        child_schema = {}

    if kind == "object":
        result.update(child_schema or {"type": "object", "properties": {}})
    elif kind == "list":
        explicit = field.get("items")
        result["type"] = "array"
        if isinstance(explicit, dict):
            result["items"] = copy.deepcopy(explicit)
        elif child_schema:
            result["items"] = child_schema
        else:
            result["items"] = {"type": "string"}
    else:
        result["type"] = "string"  # text / code / html 都是字符串
    return result


def descriptors_to_json_schema(fields: Any) -> dict[str, Any]:
    """输出契约：标准 JSON Schema 对象，供 API 结构化输出与结果校验共用。"""
    props: dict[str, Any] = {}
    for field in normalize_fields(fields):
        name = str(field.get("name") or "")
        if name:
            props[name] = _json_schema_for(field, 0)
    return {"type": "object", "properties": props,
            "required": list(props), "additionalProperties": True}
