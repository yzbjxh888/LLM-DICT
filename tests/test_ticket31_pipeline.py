"""票31 Gate 2：三入口 → 同一渲染计划 → 固定格式校验 → 失败显示原因。

普通结构化结果仍走既有静默回退；固定出图模板失败不回退、不重试。
"""
from __future__ import annotations

import dataclasses
import json
from pathlib import Path

import pytest

from clipllm02.studio.fixed_render import (
    ENTRY_IMAGE_DIRECT, ENTRY_IMAGE_FOLLOWUP, ENTRY_TEXT,
    build_render_plan, get_fixed_template, load_fixed_templates,
    render_error_html, resolve_template, validate_fixed_response,
)

ROOT = Path(__file__).resolve().parents[1]
STATIC_CODE = (
    "<div id='echarts-div' style='width:400px;height:240px'></div>"
    "<script>echarts.init(document.getElementById('echarts-div'))"
    ".setOption({series:[{type:'bar',data:[1,2]}]});</script>"
)
INTERACTIVE_CODE = (
    "<div id='plotly-div' style='width:400px;height:240px'></div>"
    "<script>Plotly.newPlot('plotly-div',"
    "[{x:[1,2],y:[3,4],type:'scatter3d'}],{title:'t'});</script>"
)


def _response(template_id: str, code: str) -> str:
    return json.dumps({"query_type": template_id, "code": code},
                      ensure_ascii=False)


def test_three_entries_resolve_to_one_identical_render_plan():
    a = resolve_template(ENTRY_TEXT, template_id="render.interactive")
    b = resolve_template(ENTRY_IMAGE_DIRECT, template_id="render.interactive")
    c = resolve_template(ENTRY_IMAGE_FOLLOWUP,
                         followup_route="render.interactive")
    assert (a.template_id, b.template_id, c.template_id) == (
        "render.interactive",) * 3
    plans = [build_render_plan(t, INTERACTIVE_CODE) for t in (a, b, c)]
    assert plans[0] == plans[1] == plans[2]
    assert plans[0].libraries == ("plotly.js",)
    assert plans[0].presentation == "interactive"
    assert plans[0].selector == "#plotly-div .main-svg"


def test_valid_fixed_format_is_accepted():
    template = get_fixed_template("render.static")
    result = validate_fixed_response(
        template, _response("render.static", STATIC_CODE))
    assert result.ok is True, result.error
    assert result.error == ""
    assert STATIC_CODE in result.code


def test_bad_fixed_format_reports_a_named_reason():
    template = get_fixed_template("render.interactive")
    cases = [
        ("这不是 JSON", "JSON"),
        ("{}", "query_type"),
        (json.dumps({"query_type": "render.static",
                     "code": INTERACTIVE_CODE}), "query_type"),
        (json.dumps({"query_type": "render.interactive"}), "code"),
        (json.dumps({"query_type": "render.interactive",
                     "code": "<div id='plotly-div'>无库调用</div>"}),
         "Plotly.newPlot"),
        (json.dumps({"query_type": "render.interactive",
                     "code": INTERACTIVE_CODE + "<img src='http://x/y'>"}),
         "http://"),
    ]
    for raw, reason in cases:
        result = validate_fixed_response(template, raw)
        assert result.ok is False, raw
        assert reason in result.error, (raw, result.error)


def test_library_binding_is_hardcoded_not_chosen_by_model():
    template = get_fixed_template("render.static")
    plan = build_render_plan(template, STATIC_CODE)
    assert plan.library == "ECharts"
    assert plan.libraries == ("ECharts",)
    assert "plotly" not in repr(plan.libraries)
    # 模型返回里即使带 libraries 也不参与绑定。
    raw = json.dumps({"query_type": "render.static", "code": STATIC_CODE,
                      "libraries": ["plotly.js"]})
    result = validate_fixed_response(template, raw)
    assert result.ok is False
    assert "libraries" in result.error


def test_fixed_templates_are_immutable_factory_data():
    template = get_fixed_template("render.static")
    with pytest.raises(dataclasses.FrozenInstanceError):
        template.library = "plotly.js"
    assert len(load_fixed_templates()) == 2


def test_failure_shows_reason_but_normal_result_still_falls_back_silently():
    reason = "固定格式校验失败：缺少 Plotly.newPlot"
    shown = render_error_html(reason)
    assert reason in shown, shown
    assert "固定出图模板" in shown, shown
    # 普通结构化结果仍走原来的静默回退，不弹错、不显示固定模板错误。
    from clipllm02.studio.json_render import render_json_result
    normal = render_json_result("这只是一段普通文本，不是 JSON。")
    assert "普通文本" in normal
    assert "固定出图模板" not in normal


def test_settings_page_shows_fixed_templates_readonly():
    import re
    text = (ROOT / "src/clipllm02/studio/web/pages/settings.html").read_text(
        encoding="utf-8")
    match = re.search(
        r'<section id="fixed-render-templates".*?</section>', text, re.S)
    assert match is not None, "设置页缺固定模板只读区"
    section = match.group(0)
    for template_id in ("render.static", "render.interactive"):
        assert f'data-fixed-template="{template_id}"' in section
    assert section.count('data-editable="0"') == 2
    assert "<input" not in section and "<select" not in section
