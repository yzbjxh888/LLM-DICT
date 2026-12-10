"""票30 验收③：四库各出一个图，DOM 真出节点 + 截图存文件。

用法：
  .venv/bin/python scripts/ticket30_render_probe.py --shots .factory/verify/ticket30/render
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEventLoop, QTimer, Qt
from PySide6.QtWidgets import QApplication

# QWebEngine 截图需要：在 QApplication 创建前开 OpenGL 上下文共享。
QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts, True)

from clipllm02.studio.web.host import RenderContainer
from clipllm02.studio.web.whitelist import LIBRARIES

CASES = [
    {
        "name": "plotly-交互图",
        "library": "plotly.js",
        "selector": "#plotly-div .plotly",
        "code": """
<div id="plotly-div" style="width:520px;height:320px"></div>
<script>
  Plotly.newPlot('plotly-div',
    [{x:[1,2,3,4], y:[10,15,13,17], type:'scatter', mode:'lines+markers',
      name:'票30'}],
    {title:'plotly 交互图', margin:{t:40,b:40,l:40,r:40}},
    {responsive:true});
  window.__caseReady = !!document.querySelector('#plotly-div .plotly');
</script>
""",
    },
    {
        "name": "ECharts-图表",
        "library": "ECharts",
        "selector": "#echarts-div svg path",
        "code": """
<div id="echarts-div" style="width:520px;height:320px"></div>
<script>
  var chart = echarts.init(document.getElementById('echarts-div'), null, {renderer: 'svg'});
  chart.setOption({animation:false, title:{text:'ECharts 图表'},
    xAxis:{type:'category', data:['一','二','三','四']},
    yAxis:{type:'value'},
    series:[{type:'bar', data:[5,12,9,17]}]});
  window.__caseReady = document.querySelectorAll('#echarts-div svg path').length > 0;
</script>
""",
    },
    {
        "name": "KaTeX-公式",
        "library": "KaTeX",
        "selector": "#katex-div .katex",
        "code": """
<div id="katex-div" style="padding:16px"></div>
<script>
  katex.render('E = mc^2, x^2 + y^2 = z^2',
    document.getElementById('katex-div'),
    {throwOnError:false, displayMode:true});
  window.__caseReady = !!document.querySelector('#katex-div .katex');
</script>
""",
    },
    {
        "name": "Mermaid-流程图",
        "library": "Mermaid",
        "selector": "#mermaid-div svg",
        "code": """
<div id="mermaid-div" style="padding:8px"></div>
<script>
  mermaid.initialize({startOnLoad:false, securityLevel:'loose'});
  mermaid.render('ticket30-mermaid',
    'graph TD; A[复制] --> B{长度分流}; B -->|<=150| C[决策模型]; '
    + 'B -->|150-2000| D[本地正则]; C --> E[初判页]; D --> E;')
    .then(function(result){
      document.getElementById('mermaid-div').innerHTML = result.svg;
      window.__caseReady = !!document.querySelector('#mermaid-div svg');
    })
    .catch(function(err){
      window.__caseError = String(err);
      window.__caseReady = false;
    });
</script>
""",
    },
]


def _wait(container, expr: str, timeout_ms: int = 30000):
    """轮询直到表达式为真（库脚本/图表渲染是异步的，不能只读一次）。"""
    import time

    deadline = time.monotonic() + timeout_ms / 1000.0
    last = None
    while time.monotonic() < deadline:
        box: dict = {}
        loop = QEventLoop()

        def done(value):
            box["value"] = value
            loop.quit()

        container.page().runJavaScript(expr, done)
        QTimer.singleShot(3000, loop.quit)
        loop.exec()
        last = box.get("value")
        if last:
            return last
        time.sleep(0.2)
    return last


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--shots", default=".factory/verify/ticket30/render")
    args = parser.parse_args()
    shots = Path(args.shots).resolve()
    shots.mkdir(parents=True, exist_ok=True)

    app = QApplication.instance() or QApplication([])
    container = RenderContainer()
    container.resize(900, 600)
    container.show()
    app.processEvents()
    print("LIBRARIES=" + json.dumps(
        [{"name": lib.name, "file": lib.file, "sha256": lib.sha256}
         for lib in LIBRARIES], ensure_ascii=False), flush=True)

    for case in CASES:
        container.render(case["code"], libraries=(case["library"],))
        nodes = _wait(container,
                      "document.querySelectorAll('%s').length >= 1"
                      % case["selector"])
        # 等 Chromium 合成器把新一帧画出来，否则 grab() 会拿到上一案的旧帧。
        import time

        app.processEvents()
        time.sleep(1.0)
        app.processEvents()
        error = container.js("window.__caseError || ''")
        shot = shots / (case["library"].split(".")[0].lower() + ".png")
        container.capture_dom_node(case["selector"], shot)
        print("CASE name=%s lib=%s nodes=%s selector=%s error=%r shot=%s"
              % (case["name"], case["library"], nodes,
                 case["selector"], error, shot), flush=True)
        assert nodes is True, case["name"]
        assert shot.is_file() and shot.stat().st_size > 0, case["name"]

    print("RENDER_PROBE=PASS", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
