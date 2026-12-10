"""票30 验收②：三页 HTML 在 QWebEngine 显示 + 沙箱参数打印 + 双向通道自检。

用法：
  .venv/bin/python scripts/ticket30_shell_probe.py --shots .factory/verify/ticket30/shell
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEventLoop, QTimer, QUrl, Qt
from PySide6.QtWidgets import QApplication

# QWebEngine 截图需要：在 QApplication 创建前开 OpenGL 上下文共享。
QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts, True)

from clipllm02.studio.web.bridge import PageBridge
from clipllm02.studio.web.host import DOM_MARKERS, PAGE_URLS, WebShell
from clipllm02.studio.web.sandbox import describe


def _js(view, expr: str, timeout_ms: int = 15000):
    box: dict = {}
    loop = QEventLoop()

    def done(value):
        box["value"] = value
        loop.quit()

    view.page().runJavaScript(expr, done)
    QTimer.singleShot(timeout_ms, loop.quit)
    loop.exec()
    return box.get("value")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--shots", default=".factory/verify/ticket30/shell")
    args = parser.parse_args()
    shots = Path(args.shots).resolve()
    shots.mkdir(parents=True, exist_ok=True)

    app = QApplication.instance() or QApplication([])
    bridge = PageBridge()
    fed: list = []
    intents: list = []
    configs: list = []
    followups: list = []
    bridge.dataFed.connect(lambda x: fed.append(x))
    bridge.intentSubmitted.connect(lambda x: intents.append(x))
    bridge.configChanged.connect(lambda k, v: configs.append((k, v)))
    bridge.followupSubmitted.connect(lambda x: followups.append(x))
    bridge.customSubmitted.connect(lambda x: followups.append(x))

    shell = WebShell(bridge=bridge)
    shell.resize(900, 600)
    shell.show()
    app.processEvents()
    print("SANDBOX=" + json.dumps(describe(), ensure_ascii=False, sort_keys=True),
          flush=True)

    for name in ("detect", "result", "settings"):
        shell.set_page(name)
        _js(shell.view, "window.__probeReady = document.body.dataset.ready || '0'")
        ready = _js(shell.view, "window.__probeReady")
        marker = DOM_MARKERS[name]
        found = _js(shell.view,
                    "document.querySelector('[data-marker=\\\"%s\\\"]') !== null"
                    % marker.split('"')[1])
        payload = {"page": name, "fields": {"probe": name}}
        shell.feed(payload)
        fed_text = _js(shell.view, "document.getElementById('qt-data').textContent")
        # 等 Chromium 合成器画新帧，否则 grab() 拿到旧/空帧。
        import time

        app.processEvents()
        time.sleep(0.6)
        app.processEvents()
        shot = shots / f"{name}.png"
        shell.view.grab().save(str(shot))
        print(f"PAGE name={name} url={PAGE_URLS[name]} ready={ready} "
              f"marker={marker} found={found} fed={fed_text!r} "
              f"shot={shot}", flush=True)
        assert ready == "1", name
        assert found is True, name
        assert name in str(fed_text), name
        assert shot.is_file(), name

    # web → Qt：页面按钮 onclick 调 bridge，Qt 侧收到具名信号
    shell.set_page("detect")
    _js(shell.view, "document.getElementById('submit-intent').click()")
    _js(shell.view, "document.getElementById('send-config').click()")
    _js(shell.view, "var i=document.getElementById('custom-input');"
                    "i.value='继续问';"
                    "document.getElementById('send-custom').click()")
    print("QT_SIGNALS intents=%s configs=%s followups=%s fed_count=%d"
          % (intents, configs, followups, len(fed)), flush=True)
    assert intents == ["demo-intent"], intents
    assert configs == [("theme", "dark")], configs
    assert followups == ["继续问"], followups
    print("SHELL_PROBE=PASS", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
