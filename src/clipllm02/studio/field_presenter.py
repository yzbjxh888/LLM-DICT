"""票47 阶段C：按字段描述符的 type 呈现模型返回内容。

json_render.py 是冻结主干（QTextBrowser HTML4 渲染器，票 E 待剥离），本模块
不修改它，只在 WebEngine 结果页这条链上提供"按字段 type 渲染"的新呈现层：
- text   → <p><b>标签</b>：转义值</p>
- list   → 标量 <ul><li>；元素为 dict 时按子键出 <table>
- object → 带 children 时按子字段出表格；无 children 递归成小节
- code   → <pre> + 转义，绝不做公式转换
- html   → 保守按转义后的 <pre> 输出（模型返回一律先转义，防 XSS）

设计约束（票35 真回归）：
- 渲染 data 的**全部**字段，不只契约里声明的。契约内按 type，契约外按值形状
  智能推断。真实返回常有契约外补充字段（code/note_html…），丢字段=能力倒退。
- 结构化值（dict / list[dict]）无论 spec 写什么 type 都展开成表格/小节，绝不
  渲染成 Python 字面量。
- 整体包一层 ``<div class='card'>``，与冻结渲染器排版兼容。
- 所有值 html.escape；无描述符或值不是 dict 时返回 ""，让调用方回退到冻结的
  render_json_result（签名不动）。
"""
from __future__ import annotations

import html
from typing import Any

from .json_render import _label  # 冻结主干纯函数，仅复用标签映射

# 键名命中这些即按代码呈现（即便字段未在契约里声明 type=code）。
_CODE_FIELD_KEYS = frozenset({
    "code", "statement", "expression", "snippet", "input", "expected",
    "source", "command", "formula",
})
# 键名命中这些即按不可信 HTML 片段转义呈现。
_HTML_FIELD_KEYS = frozenset({"note_html", "html", "fragment"})


def _esc(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "是" if value else "否"
    return html.escape(str(value), quote=True)


def _cell_text(value: Any, key: str) -> str:
    """表格单元格取值：code 键名按原文，其余文本补裸公式定界符。

    与 _render_one 的文本出口同一套规则：含反斜杠命令的裸 LaTeX 补 $...$ /
    $$...$$，交给 Web 结果页的 KaTeX 渲染；code/input/formula 等键名是代码，
    绝不做公式转换（否则 quick_sort 会被改成 quick_(s)ort）。
    """
    if value is None:
        return ""
    if isinstance(value, str) and key in _CODE_FIELD_KEYS:
        return _esc(value)
    if isinstance(value, str):
        from .bare_latex import wrap_bare_latex
        return _esc(wrap_bare_latex(value))
    return _esc(value)


def _table(rows: list[dict[str, Any]], columns: list[str],
           labels: dict[str, str]) -> str:
    if not rows or not columns:
        return ""
    head = "".join(f"<th>{_esc(labels.get(c, _label(c)))}</th>" for c in columns)
    body = []
    for row in rows:
        cells = "".join(f"<td>{_cell_text(row.get(c), str(c))}</td>" for c in columns)
        body.append(f"<tr>{cells}</tr>")
    return f"<table><thead><tr>{head}</tr></thead><tbody>{''.join(body)}</tbody></table>"


def _render_dict(value: dict[str, Any], labels: dict[str, str]) -> str:
    """dict → 逐子键一段；嵌套 list[dict] 展开成表格，不落字面量。"""
    parts: list[str] = []
    for key, val in value.items():
        label = _esc(labels.get(str(key), _label(str(key))))
        if isinstance(val, dict):
            parts.append(f"<p><b>{label}</b></p>" + _render_dict(val, labels))
        elif isinstance(val, list) and val and all(isinstance(x, dict) for x in val):
            cols = list(dict.fromkeys(k for r in val for k in r))
            parts.append(f"<p><b>{label}</b></p>" + _table(val, cols, labels))
        elif isinstance(val, list):
            items = "".join(f"<li>{_cell_text(x, str(key))}</li>" for x in val)
            parts.append(f"<p><b>{label}</b></p><ul>{items}</ul>")
        else:
            parts.append(f"<p><b>{label}</b>：{_cell_text(val, str(key))}</p>")
    return "".join(parts)


def _render_one(value: Any, spec: dict[str, Any], labels: dict[str, str]) -> str:
    kind = str(spec.get("type") or "text")
    name = str(spec.get("name") or "")
    label = _esc(labels.get(name, _label(name)))

    # 结构化值优先：spec 写 text 但值是 dict/list，也要展开，绝不留字面量。
    if isinstance(value, dict):
        return f"<p><b>{label}</b></p>" + _render_dict(value, labels)
    if isinstance(value, list):
        rows = [x for x in value if isinstance(x, dict)]
        if rows and len(rows) == len(value):
            children = [c for c in (spec.get("children") or ())
                        if isinstance(c, dict) and c.get("name")]
            cols = [str(c["name"]) for c in children] or list(
                dict.fromkeys(k for r in rows for k in r))
            child_labels = {str(c["name"]): _label(str(c["name"]))
                            for c in children}
            return _table(rows, cols, child_labels)
        return (f"<p><b>{label}</b></p><ul>"
                + "".join(f"<li>{_cell_text(x, name)}</li>" for x in value) + "</ul>")

    if kind == "code" or name in _CODE_FIELD_KEYS:
        return f"<p><b>{label}</b></p><pre>{_esc(value)}</pre>"

    if kind == "html" or name in _HTML_FIELD_KEYS:
        # 保守：模型返回一律不可信，按转义后的 pre 输出，标注需确认信任。
        return f"<p><b>{label}</b>（HTML 片段，已转义）</p><pre>{_esc(value)}</pre>"

    # 票 49：文本值里的裸 LaTeX 补上 $...$ / $$...$，交给 Web 结果页现成的
    # renderMath（KaTeX）渲染。code/html 分支在上面已提前 return，不受影响；
    # 桌面弹窗走冻结 json_render，不经过本模块，Unicode 近似保持原样。
    from .bare_latex import wrap_bare_latex
    text = wrap_bare_latex(str(value)) if value is not None else ""
    return f"<p><b>{label}</b>：{_esc(text)}</p>"


def _render_inferred(name: str, value: Any, labels: dict[str, str]) -> str:
    """契约外字段：按值形状 + 键名推断呈现方式。"""
    return _render_one(value, {"name": name, "type": "text"}, labels)


def render_fields(data: Any, descriptors: Any, *,
                  labels: dict[str, str] | None = None) -> str:
    """按描述符把 data 渲染成 HTML4 兼容片段；无描述符/非 dict 返回 ''。

    descriptors 用 field_descriptor.normalize_fields 兼容旧字符串数组；
    labels 是 section_label_map 提取的自定义标题映射（字段名 → 显示名）。
    契约内字段按 type 呈现；契约外字段按值形状智能呈现，不丢字段。
    """
    # 票 50：合法 dict 即使没有描述符也要渲染——图片识别空壳 route 的
    # fields 为空，旧守卫会 return "" 让调用方回退冻结 json_render，把带 $$
    # 的公式转成 Unicode 近似。无描述符时按值形状全字段推断，公式原样保留
    # 给 Web 结果页的 KaTeX。非 dict 仍返回空，签名语义不变。
    if not isinstance(data, dict):
        return ""
    from ..field_descriptor import normalize_fields
    specs = normalize_fields(descriptors) if descriptors else []
    label_map = dict(labels or {})
    spec_by = {str(s.get("name")): s for s in specs if s.get("name")}
    parts: list[str] = []
    # 契约内字段按声明顺序优先，随后是契约外补充字段（保持模型返回顺序）。
    ordered: list[tuple[str, Any]] = []
    for spec in specs:
        name = str(spec.get("name") or "")
        if name and name in data and name != "query_type":
            ordered.append((name, data[name]))
    seen = {n for n, _ in ordered}
    for name, value in data.items():
        if name == "query_type" or name in seen:
            continue
        ordered.append((name, value))
    for name, value in ordered:
        spec = spec_by.get(name)
        parts.append(_render_one(value, spec, label_map) if spec
                     else _render_inferred(name, value, label_map))
    if not parts:
        return ""
    return "<div class='card'>" + "".join(parts) + "</div>"
