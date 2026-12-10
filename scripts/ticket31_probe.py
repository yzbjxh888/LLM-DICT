"""票31 验收探针：三入口固定模板出图 + 坏格式显示原因 + 普通结果静默回退。

用法（逐条可复制）：
  xvfb-run -a -s '-screen 0 1280x800x24' .venv/bin/python scripts/ticket31_probe.py text-interactive --shots .factory/verify/ticket31/shots
  xvfb-run -a -s '-screen 0 1280x800x24' .venv/bin/python scripts/ticket31_probe.py image-static --shots .factory/verify/ticket31/shots
  xvfb-run -a -s '-screen 0 1280x800x24' .venv/bin/python scripts/ticket31_probe.py image-followup --shots .factory/verify/ticket31/shots
  xvfb-run -a -s '-screen 0 1280x800x24' .venv/bin/python scripts/ticket31_probe.py bad-format
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

INTERACTIVE_CODE = """
<div id="plotly-div" style="width:640px;height:420px"></div>
<script>
  Plotly.newPlot('plotly-div',
    [{x:[1,2,3,4], y:[2,4,3,5], z:[3,1,4,2], type:'scatter3d',
      mode:'markers+lines', name:'票31 可拖可转'}],
    {title:'票31 交互图（拖动旋转）'}, {responsive:true});
</script>
"""

STATIC_CODE = """
<div id="echarts-div" style="width:640px;height:420px"></div>
<script>
  var chart = echarts.init(document.getElementById('echarts-div'), null,
                           {renderer:'svg'});
  chart.setOption({animation:false, title:{text:'票31 静态图'},
    xAxis:{type:'category', data:['一','二','三','四']},
    yAxis:{type:'value'},
    series:[{type:'bar', data:[5,12,9,17]}]});
</script>
"""

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts, True)

from clipllm02.studio.fixed_render import (  # noqa: E402
    ENTRY_IMAGE_DIRECT, ENTRY_IMAGE_FOLLOWUP, ENTRY_TEXT,
    build_render_plan, get_fixed_template, handle_fixed_result,
    mark_selection, render_error_html, render_fixed, resolve_template,
    validate_fixed_response,
)
from clipllm02.studio.json_render import render_json_result  # noqa: E402


def _app():
    return QApplication.instance() or QApplication([])


def _container(app):
    from clipllm02.studio.web.host import RenderContainer
    container = RenderContainer()
    container.resize(900, 620)
    container.show()
    app.processEvents()
    time.sleep(0.5)
    app.processEvents()
    return container


def _raw(template, code: str) -> str:
    return json.dumps({"query_type": template.query_type, "code": code},
                      ensure_ascii=False)


def _validate_or_die(template, raw):
    validation = validate_fixed_response(template, raw)
    print("VALIDATED ok=%s error=%r" % (validation.ok, validation.error),
          flush=True)
    assert validation.ok, validation.error
    return validation


def do_text_interactive(shots: Path) -> int:
    app = _app()
    template = mark_selection(type("Tab", (), {})(), ENTRY_TEXT,
                              template_id="render.interactive")
    raw = _raw(template, INTERACTIVE_CODE)
    _validate_or_die(template, raw)
    container = _container(app)
    result = render_fixed(container, template, raw,
                          shots / "text-interactive.png")
    assert result["ok"], result
    meta = json.loads(container.js(
        "(function(){var g=document.getElementById('plotly-div');"
        "return JSON.stringify({type:g.data[0].type,"
        "drag:g._fullLayout.scene.dragmode,"
        "svg:document.querySelectorAll('#plotly-div .main-svg').length});})()"))
    shot = Path(result["shot"])
    print("ENTRY=text template=%s presentation=%s library=%s nodes=%s "
          "chart_type=%s dragmode=%s shot=%s png_bytes=%d"
          % (template.template_id, template.presentation,
             result["plan"].library, meta["svg"] >= 1, meta["type"],
             meta["drag"], shot, shot.stat().st_size), flush=True)
    assert meta["type"] == "scatter3d"
    assert meta["drag"] in ("turntable", "orbit")
    assert shot.stat().st_size > 0
    print("PROBE=PASS", flush=True)
    return 0


def do_image_static(shots: Path) -> int:
    app = _app()
    tab = type("Tab", (), {})()
    template = mark_selection(tab, ENTRY_IMAGE_DIRECT,
                              template_id="render.static")
    raw = _raw(template, STATIC_CODE)
    _validate_or_die(template, raw)
    container = _container(app)
    result = render_fixed(container, template, raw, shots / "image-static.png")
    assert result["ok"], result
    assert container.js(
        "document.querySelectorAll('#echarts-div svg path').length >= 1")
    shot = Path(result["shot"])
    print("ENTRY=image_direct template=%s presentation=%s library=%s "
          "dom_nodes=%s shot=%s png_bytes=%d"
          % (template.template_id, template.presentation,
             result["plan"].library, True, shot, shot.stat().st_size),
          flush=True)
    assert shot.stat().st_size > 0
    print("PROBE=PASS", flush=True)
    return 0


def do_image_followup(shots: Path) -> int:
    app = _app()
    tab = type("Tab", (), {})()
    # 图片识别后由 followup_route 指定 -> 三入口里唯一走这个字段的入口。
    template = mark_selection(tab, ENTRY_IMAGE_FOLLOWUP,
                              followup_route="render.interactive")
    same = build_render_plan(template, INTERACTIVE_CODE) == \
        build_render_plan(resolve_template(ENTRY_TEXT,
                                           template_id="render.interactive"),
                          INTERACTIVE_CODE)
    print("SAME_ENTRY=1 plan_identical=%s followup_route=%s"
          % (same, template.followup_route), flush=True)
    assert same
    raw = _raw(template, INTERACTIVE_CODE)
    _validate_or_die(template, raw)
    container = _container(app)
    result = render_fixed(container, template, raw,
                          shots / "image-followup.png")
    assert result["ok"], result
    shot = Path(result["shot"])
    print("ENTRY=image_followup template=%s library=%s shot=%s png_bytes=%d"
          % (template.template_id, result["plan"].library, shot,
             shot.stat().st_size), flush=True)
    print("PROBE=PASS", flush=True)
    return 0


def do_bad_format(shots: Path) -> int:
    class Tab:
        def __init__(self):
            self.shown = []

        def show_result(self, html_text, *, title="", error=""):
            self.shown.append((html_text, title, error))

    class NeverRender:
        def render(self, *a, **k):
            raise AssertionError("坏格式不得交库渲染")

    tab = Tab()
    template = get_fixed_template("render.interactive")
    bad = json.dumps({"query_type": template.query_type,
                      "code": "<div id='plotly-div'>这里没有库调用</div>"},
                     ensure_ascii=False)
    result = handle_fixed_result(tab, "render.interactive", bad,
                                 viewer=NeverRender())
    assert result["ok"] is False and result["stage"] == "validate"
    shown_html, shown_title, shown_error = tab.shown[0]
    reason = result["error"]
    print("FIXED_ERROR stage=%s title=%r reason=%r" %
          (result["stage"], shown_title, reason), flush=True)
    print("ON_SCREEN=1 html_has_reason=%s html_has_fixed_title=%s"
          % (reason in shown_html, "固定出图模板" in shown_html), flush=True)
    assert reason in shown_html and "固定出图模板" in shown_html

    normal = render_json_result("这是一段普通文本，不是图模板的返回。")
    silent = "固定出图模板" not in normal and "普通文本" in normal
    print("NORMAL_RESULT silent_fallback=%s fallback_has_text=%s"
          % (silent, "普通文本" in normal), flush=True)
    assert silent
    print("PROBE=PASS", flush=True)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("case", choices=("text-interactive", "image-static",
                                         "image-followup", "bad-format"))
    parser.add_argument("--shots", default=".factory/verify/ticket31/shots")
    args = parser.parse_args()
    shots = Path(args.shots).resolve()
    shots.mkdir(parents=True, exist_ok=True)
    return {
        "text-interactive": do_text_interactive,
        "image-static": do_image_static,
        "image-followup": do_image_followup,
        "bad-format": do_bad_format,
    }[args.case](shots)


if __name__ == "__main__":
    sys.exit(main())
