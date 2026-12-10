"""Factory field library for the field-card UI.

Pure data, no Qt widgets and no user config: the field ids are the union of
``spec/builtin_settings.json`` routes' ``fields`` (54 in the shipped spec),
Chinese names come from ``json_render.FIELD_LABELS``, and source categories
are derived from the same spec. Nothing is hard-coded here.
"""
from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

from ..field_descriptor import field_names
from ..settings import DEFAULT_SPEC_DIR
from .json_render import FIELD_LABELS


def factory_field_library(spec_dir: str | Path | None = None) -> list[dict[str, Any]]:
    """Return [{id, label, sources}] sorted by field id, one row per field."""
    root = Path(spec_dir) if spec_dir else Path(DEFAULT_SPEC_DIR)
    spec = json.loads((root / "builtin_settings.json").read_text(encoding="utf-8"))
    sources: dict[str, list[str]] = {}
    for category, pack in (spec.get("routes") or {}).items():
        for fid in field_names(pack.get("fields") or []):
            if fid not in sources:
                sources[fid] = []
            sources[fid].append(str(category))
    return [
        {
            "id": fid,
            "label": str(FIELD_LABELS.get(fid, fid)),
            "sources": sorted(set(sources[fid])),
        }
        for fid in sorted(sources)
    ]


def factory_field_library_descriptors(settings) -> dict[str, dict[str, Any]]:
    """Task 6：从 freeform_template.fields 取完整字段描述符，按 name 索引。

    背景是唯一事实源；这里只读不改。返回 {} 表示配置没有背景（老配置），
    由调用方决定是否回落。独立于 factory_field_library，避免动那条 CRITICAL 调用链。
    """
    data = getattr(settings, "data", None)
    if not isinstance(data, dict):
        data = settings if isinstance(settings, dict) else {}
    tpl = data.get("freeform_template") or {}
    fields = tpl.get("fields") if isinstance(tpl, dict) else None
    out: dict[str, dict[str, Any]] = {}
    for f in fields or ():
        if isinstance(f, dict) and f.get("name"):
            out[str(f["name"])] = copy.deepcopy(f)
    return out

