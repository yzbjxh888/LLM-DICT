"""票32 验收探针：字段描述对象的组装文本、出厂 schema 校验、老格式兼容。

用法：
  .venv/bin/python scripts/ticket32_probe.py assemble
  .venv/bin/python scripts/ticket32_probe.py schema
  .venv/bin/python scripts/ticket32_probe.py legacy
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from clipllm02 import load_defaults  # noqa: E402
from clipllm02.field_descriptor import (  # noqa: E402
    field_names, normalize_fields, validate_field_descriptors,
)
from clipllm02.prompts import compose_prompt  # noqa: E402

SCHEMA = json.loads((ROOT / ".factory/01-spec/schema.json").read_text(
    encoding="utf-8"))
FIELD_DEF = SCHEMA["$defs"]["FieldDescriptor"]


def _settings_with_descriptors():
    settings = load_defaults()
    route = settings.routes["通用解析"]
    route["fields"] = [
        {"name": "title", "type": "text",
         "display_instruction": "输入的简短标题"},
        {"name": "structure", "type": "object",
         "display_instruction": "对象，按子字段返回",
         "children": [{"name": "kind", "type": "text"},
                      {"name": "parts", "type": "list"}]},
        {"name": "formula", "type": "code",
         "display_instruction": "源码原样，不做公式转换"},
    ]
    route["sections"] = {}
    return settings, settings.intent("general.explain")


def do_assemble() -> int:
    settings, intent = _settings_with_descriptors()
    prompt = compose_prompt(intent, settings).prompt
    print("=== SYSTEM PROMPT (full) ===", flush=True)
    print(prompt, flush=True)
    print("=== ASSERTIONS ===", flush=True)
    checks = {
        "has_title_text": "title(text)" in prompt,
        "has_object": "structure(object)" in prompt,
        "children_indented": "  kind(text)" in prompt
        and "  parts(list)" in prompt,
        "code_constraint": "code 为字符串" in prompt
        and "formula(code)" in prompt,
        "type_shape_text": "text 为字符串" in prompt
        and "list 为数组" in prompt,
        "old_phrase_absent": "字段范围：" not in prompt,
    }
    for key, value in checks.items():
        print(f"ASSERT {key}={value}", flush=True)
    assert all(checks.values()), checks
    print("PROBE=PASS", flush=True)
    return 0


def do_schema() -> int:
    settings = load_defaults()
    count = 0
    errors: list[str] = []
    for route_id, pack in settings.routes.items():
        fields = pack.get("fields") or []
        count += len(fields)
        errors.extend(validate_field_descriptors(
            fields, FIELD_DEF, path=route_id))
    print(f"SCHEMA route_count={len(settings.routes)} field_count={count} "
          f"errors={len(errors)}", flush=True)
    if errors:
        print("SCHEMA_ERRORS=" + json.dumps(errors[:8], ensure_ascii=False),
              flush=True)
    assert count > 0 and not errors, errors[:8]
    print("PROBE=PASS", flush=True)
    return 0


def do_legacy() -> int:
    settings, intent = _settings_with_descriptors()
    settings.routes["通用解析"]["fields"] = ["title", "legacy_answer"]
    composed = compose_prompt(intent, settings)
    normalized = normalize_fields(settings.routes["通用解析"]["fields"])
    print("LEGACY fields_in=['title', 'legacy_answer'] "
          f"normalized={json.dumps(normalized, ensure_ascii=False)} "
          f"composed_fields={composed.fields}", flush=True)
    print(f"LEGACY title_as_text={'title(text)' in composed.prompt} "
          f"answer_as_text={'legacy_answer(text)' in composed.prompt}", flush=True)
    assert composed.fields == ("title", "legacy_answer")
    assert "title(text)" in composed.prompt
    assert "legacy_answer(text)" in composed.prompt
    print("PROBE=PASS", flush=True)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("case", choices=("assemble", "schema", "legacy"))
    args = parser.parse_args()
    return {"assemble": do_assemble, "schema": do_schema,
            "legacy": do_legacy}[args.case]()


if __name__ == "__main__":
    sys.exit(main())
