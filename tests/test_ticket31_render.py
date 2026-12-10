"""票31 Gate 3：真 WebEngine 渲染证据（可拖可转 / DOM 截图 / 失败不交库）。"""
from __future__ import annotations

import json
import os
from pathlib import Path

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts, True)

from clipllm02.studio.fixed_render import (  # noqa: E402
    ENTRY_IMAGE_FOLLOWUP, ENTRY_TEXT, build_render_plan,
    get_fixed_template, render_fixed, resolve_template,
)

INTERACTIVE_CODE = """
<div id="plotly-div" style="width:600px;height:400px"></div>
<script>
  Plotly.newPlot('plotly-div',
    [{x:[1,2,3,4], y:[2,4,3,5], z:[3,1,4,2], type:'scatter3d',
      mode:'markers+lines'}],
    {title:'票31 交互图（可拖动旋转）'},
    {responsive:true});
</script>
"""

STATIC_CODE = """
<div id="echarts-div" style="width:600px;height:400px"></div>
<script>
  var chart = echarts.init(document.getElementById('echarts-div'), null,
                           {renderer:'svg'});
  chart.setOption({animation:false, title:{text:'票31 静态图'},
    xAxis:{type:'category', data:['一','二','三','四']},
    yAxis:{type:'value'},
    series:[{type:'bar', data:[5,12,9,17]}]});
</script>
"""


def _raw(template, code: str) -> str:
    return json.dumps({"query_type": template.query_type, "code": code},
                      ensure_ascii=False)


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


def _container(qapp):
    from clipllm02.studio.web.host import RenderContainer
    container = RenderContainer()
    container.resize(900, 600)
    container.show()
    qapp.processEvents()
    return container


def test_text_entry_renders_draggable_3d_plotly(qapp, tmp_path):
    template = resolve_template(ENTRY_TEXT, template_id="render.interactive")
    container = _container(qapp)
    shot = tmp_path / "interactive.png"
    result = render_fixed(container, template, _raw(template, INTERACTIVE_CODE),
                          shot)
    assert result["ok"] is True, result
    assert result["plan"].libraries == ("plotly.js",)
    assert Path(result["shot"]).is_file()
    assert Path(result["shot"]).stat().st_size > 0
    # 不靠 .scene 类判断（Plotly 2.35 的 scatter3d 没有那个 class）。
    meta = json.loads(container.js(
        "(function(){var g=document.getElementById('plotly-div');"
        "return JSON.stringify({type:g.data[0].type,"
        "drag:g._fullLayout.scene.dragmode,"
        "svg:document.querySelectorAll('#plotly-div .main-svg').length});})()"))
    assert meta["type"] == "scatter3d", meta
    assert meta["drag"] in ("turntable", "orbit"), meta
    assert meta["svg"] >= 1, meta
    assert result["dragmode"] in ("turntable", "orbit"), result


def test_image_direct_entry_renders_echarts_dom_shot(qapp, tmp_path):
    template = resolve_template(ENTRY_TEXT, template_id="render.static")
    container = _container(qapp)
    shot = tmp_path / "static.png"
    result = render_fixed(container, template, _raw(template, STATIC_CODE), shot)
    assert result["ok"] is True, result
    assert result["plan"].libraries == ("ECharts",)
    assert Path(result["shot"]).is_file()
    assert Path(result["shot"]).stat().st_size > 0
    assert container.js(
        "document.querySelectorAll('#echarts-div svg path').length >= 1") is True


def test_image_followup_entry_uses_the_same_render_entry(qapp):
    by_followup = resolve_template(ENTRY_IMAGE_FOLLOWUP,
                                   followup_route="render.interactive")
    by_text = resolve_template(ENTRY_TEXT, template_id="render.interactive")
    assert build_render_plan(by_followup, INTERACTIVE_CODE) == \
        build_render_plan(by_text, INTERACTIVE_CODE)


def test_bad_format_never_reaches_the_library_and_shows_reason():
    class NeverRender:
        def render(self, *args, **kwargs):
            raise AssertionError("坏格式不得交本地库渲染")

    template = get_fixed_template("render.interactive")
    bad = json.dumps({"query_type": template.query_type,
                      "code": "<div id='plotly-div'>无 Plotly.newPlot</div>"})
    result = render_fixed(NeverRender(), template, bad, None)
    assert result["ok"] is False
    assert result["stage"] == "validate"
    assert "固定出图模板渲染失败" in result["html"]
    assert "Plotly.newPlot" in result["html"]
