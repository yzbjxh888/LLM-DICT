"""票34 渲染探针：真 HTML 页面里出图 + newPlot 计数 + 0 网络 + 截图。

用法（逐条可复制）：
  QT_QPA_PLATFORM=xcb QTWEBENGINE_CHROMIUM_FLAGS="--no-sandbox --enable-unsafe-swiftshader --ignore-gpu-blocklist --enable-webgl" \\
    xvfb-run -a -s '-screen 0 1280x800x24' \\
    .venv/bin/python scripts/ticket34_render_probe.py structured
  ... same prefix ... .venv/bin/python scripts/ticket34_render_probe.py text-interactive --shots .factory/verify/ticket34/shots
  ... same prefix ... .venv/bin/python scripts/ticket34_render_probe.py image-static --shots .factory/verify/ticket34/shots
  ... same prefix ... .venv/bin/python scripts/ticket34_render_probe.py image-followup --shots .factory/verify/ticket34/shots
  .venv/bin/python scripts/ticket34_render_probe.py bad-format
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

# 0 网络：任何 urllib/socket 真实调用立即失败并记数。
NETWORK: list[str] = []
def _blocked(*args, **kwargs):
    NETWORK.append(str(args)[:200])
    raise RuntimeError("offline probe: network call blocked")
import socket
import urllib.request
urllib.request.urlopen = _blocked
socket.create_connection = _blocked

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts, True)

from clipllm02.studio.fixed_render import (  # noqa: E402
    ENTRY_IMAGE_DIRECT, ENTRY_IMAGE_FOLLOWUP, ENTRY_TEXT,
    build_render_plan, get_fixed_template, mark_selection,
    render_error_html, render_fixed, validate_fixed_response,
)
from clipllm02.studio.json_render import render_json_result  # noqa: E402
from clipllm02.studio.web.chain import (  # noqa: E402
    FAKE_RETURNS, render_structured_fields,
)
from clipllm02.studio.web.sandbox import QrcOnlyInterceptor  # noqa: E402

# 包装 Plotly.newPlot 计数：不碰生产代码、不碰假返回正文；页面加载库时由 setter 挂上。
PLOTLY_WRAP = """
window.__ddPlotlyCalls = 0;
(function () {
  var _p;
  Object.defineProperty(window, 'Plotly', {
    configurable: true,
    get: function () { return _p; },
    set: function (v) {
      _p = v;
      if (v && v.newPlot && !v.__ddWrapped) {
        var orig = v.newPlot;
        v.newPlot = function () {
          window.__ddPlotlyCalls = (window.__ddPlotlyCalls || 0) + 1;
          return orig.apply(this, arguments);
        };
        v.__ddWrapped = true;
      }
    }
  });
})();
"""


class CountingInterceptor(QrcOnlyInterceptor):
    def __init__(self, policy, parent=None):
        super().__init__(policy, parent)
        self.records: list[dict] = []

    def interceptRequest(self, info):
        from PySide6.QtCore import QUrl
        url = QUrl(info.requestUrl())
        self.records.append({"scheme": url.scheme(), "url": url.toString()[:200]})
        super().interceptRequest(info)


def _app():
    return QApplication.instance() or QApplication([])


def js(view, expr, timeout_ms=20000):
    from PySide6.QtCore import QEventLoop, QTimer
    box: dict = {}
    loop = QEventLoop()
    def done(value):
        box["value"] = value
        loop.quit()
    view.page().runJavaScript(expr, done)
    QTimer.singleShot(timeout_ms, loop.quit)
    loop.exec()
    return box.get("value")


def _container(app):
    from clipllm02.studio.web.host import RenderContainer
    from clipllm02.studio.web.sandbox import DEFAULT_POLICY
    c = RenderContainer(policy=DEFAULT_POLICY)
    counter = CountingInterceptor(DEFAULT_POLICY, c)
    c.page().setUrlRequestInterceptor(counter)
    c._counter = counter
    c.resize(900, 620)
    c.show()
    app.processEvents()
    time.sleep(0.5)
    app.processEvents()
    js(c, PLOTLY_WRAP)
    return c


def do_structured(shots: Path) -> int:
    app = _app()
    from clipllm02.studio.web.host import WebShell
    from clipllm02.studio.web.chain import build_detect_payload
    shell = WebShell()
    shell.show()
    shell.resize(900, 620)
    app.processEvents()
    time.sleep(0.5)
    app.processEvents()
    descriptors = [
        {"name": "title", "type": "text", "display_instruction": "标题"},
        {"name": "structure", "type": "object", "display_instruction": "结构",
         "children": [{"name": "kind", "type": "text"},
                      {"name": "parts", "type": "list"}]},
        {"name": "formula", "type": "code", "display_instruction": "代码"},
        {"name": "note_html", "type": "html", "display_instruction": "注释"},
        {"name": "render_html", "type": "html", "display_instruction": "自带片段"},
    ]
    fields_html = render_structured_fields(FAKE_RETURNS["structured"], descriptors)
    shell.set_page("result")
    shell.feed({"fields_html": fields_html, "fields_kind": "structured"})
    app.processEvents()
    time.sleep(0.3)
    app.processEvents()
    text = js(shell.view, "document.getElementById('result-fields').textContent")
    html_src = js(shell.view, "document.getElementById('result-fields').innerHTML")
    print("FIELDS text=%r" % text[:120], flush=True)
    for token in ("示例：快速排序", "分治", "选主元", "def quick_sort",
                  "提示：", "字段自带片段"):
        assert token in text or token in html_src, token
    shot = shots / "structured-fields.png"
    shell.view.grab().save(str(shot))
    print("FIELDS shots=%s" % shot, flush=True)
    assert "NETWORK=%d" % len(NETWORK)
    assert not NETWORK, NETWORK
    print("STRUCTURED_PROBE=PASS", flush=True)
    return 0


def do_fixed(case: str, shots: Path) -> int:
    app = _app()
    entry = {"text-interactive": ENTRY_TEXT,
             "image-static": ENTRY_IMAGE_DIRECT,
             "image-followup": ENTRY_IMAGE_FOLLOWUP}[case]
    tid = "render.static" if case == "image-static" else "render.interactive"
    kw = {"followup_route": tid} if case == "image-followup" else {"template_id": tid}
    tab = type("Tab", (), {})()
    template = mark_selection(tab, entry, **kw)
    raw = json.dumps(FAKE_RETURNS[tid], ensure_ascii=False)
    validation = validate_fixed_response(template, raw)
    print("VALIDATED ok=%s error=%r" % (validation.ok, validation.error), flush=True)
    assert validation.ok, validation.error

    container = _container(app)
    shot = shots / ("%s.png" % case)
    result = render_fixed(container, template, raw, shot)
    print("ENTRY=%s template=%s lib=%s ok=%s shot=%s png=%s" % (
        entry, template.template_id, template.library, result["ok"], shot,
        shot.stat().st_size if shot.exists() else 0), flush=True)
    assert result["ok"], result["error"]
    assert shot.exists() and shot.stat().st_size > 0

    if tid == "render.interactive":
        meta = js(container, """(function(){var g=document.getElementById('plotly-div');
          return JSON.stringify({type:g && g.data && g.data[0] && g.data[0].type || '',
                  drag:g && g._fullLayout && g._fullLayout.scene &&
                        g._fullLayout.scene.dragmode || '',
                  svg:document.querySelectorAll('#plotly-div .main-svg').length,
                  calls:window.__ddPlotlyCalls || 0});})()""")
        meta = json.loads(meta)
        print("PLOTLY type=%s dragmode=%s svg=%s newPlot_calls=%s" % (
            meta["type"], meta["drag"], meta["svg"], meta["calls"]), flush=True)
        assert meta["type"] == "scatter3d"
        assert meta["drag"] in ("turntable", "orbit")
        assert meta["svg"] >= 1
        assert meta["calls"] > 0
    else:
        nodes = js(container,
                   "document.querySelectorAll('#echarts-div svg path').length")
        print("ECharts svg_path_nodes=%s" % nodes, flush=True)
        assert nodes and nodes >= 1
    if case == "image-followup":
        plan_a = build_render_plan(template, validation.code)
        plan_b = build_render_plan(
            get_fixed_template("render.interactive"), validation.code)
        print("SAME_ENTRY=1 plan_identical=%s followup_route=%s" % (
            plan_a == plan_b, template.followup_route), flush=True)
        assert plan_a == plan_b

    requests = container._counter.records
    remote = [r for r in requests if r["scheme"] != "qrc"]
    print("REQUESTS total=%s remote=%s NETWORK=%s" % (
        len(requests), remote, len(NETWORK)), flush=True)
    assert not remote, remote
    assert not NETWORK, NETWORK
    print("RENDER_PROBE=PASS", flush=True)
    return 0


def do_bad_format() -> int:
    app = _app()
    template = get_fixed_template("render.interactive")
    raw = json.dumps({"query_type": "render.interactive",
                      "code": "<div id='plotly-div'>这里没有库调用</div>"},
                     ensure_ascii=False)
    class Tab:
        def show_result(self, html_text, **kw):
            self.shown = (html_text, kw)
    tab = Tab()
    class NeverRender:
        def render(self, *a, **k):
            raise AssertionError("坏格式不得交库渲染")
    result = render_fixed(NeverRender(), template, raw)
    err = result["error"]
    print("FIXED_ERROR stage=%s reason=%r" % (result["stage"], err), flush=True)
    assert not result["ok"] and result["stage"] == "validate"
    assert "Plotly.newPlot(" in err
    html_fixed = render_error_html(err)
    print("ON_SCREEN html_has_reason=%s title=%s" % (
        err in html_fixed, "固定出图模板渲染失败" in html_fixed), flush=True)
    assert err in html_fixed and "固定出图模板渲染失败" in html_fixed

    normal = render_json_result(json.dumps({"title": "普通结果", "answer": "静默回退"},
                                           ensure_ascii=False))
    print("NORMAL_RESULT silent=%s has_fixed_title=%s" % (
        "普通结果" in str(normal), "固定出图模板" in str(normal)), flush=True)
    assert "普通结果" in str(normal)
    assert "固定出图模板" not in str(normal)
    assert not NETWORK, NETWORK
    print("BADFORMAT_PROBE=PASS", flush=True)
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("case", choices=("structured", "text-interactive", "image-static",
                                     "image-followup", "bad-format"))
    ap.add_argument("--shots", default=".factory/verify/ticket34/shots")
    args = ap.parse_args()
    shots = Path(args.shots)
    shots.mkdir(parents=True, exist_ok=True)
    if args.case == "structured":
        return do_structured(shots)
    if args.case == "bad-format":
        return do_bad_format()
    return do_fixed(args.case, shots)


if __name__ == "__main__":
    raise SystemExit(main())
