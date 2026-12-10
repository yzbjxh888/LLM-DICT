"""票34 接入探针：复制事件 -> HTML 初判页 DOM（原文 + 两套路由内容 + 无 probe）。

用法（可复制）：
  QT_QPA_PLATFORM=xcb QTWEBENGINE_CHROMIUM_FLAGS="--no-sandbox --enable-unsafe-swiftshader" \\
    xvfb-run -a -s '-screen 0 1280x800x24' \\
    .venv/bin/python scripts/ticket34_wiring_probe.py --shots .factory/verify/ticket34/shots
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

# 0 网络：任何真实网络调用立即失败并记数。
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

from clipllm02.studio.web.chain import WebChain  # noqa: E402

RAW = "票34 用户复制的原文：量子退相干与薛定谔方程的对应关系"
IMAGE_HINT = "粘贴或输入内容后回车查询..."


def js(view, expr, timeout_ms=15000):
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


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--shots", default=".factory/verify/ticket34/shots")
    args = ap.parse_args()
    shots = Path(args.shots)
    shots.mkdir(parents=True, exist_ok=True)

    app = QApplication.instance() or QApplication([])
    chain = WebChain(with_shell=True)
    shell = chain.shell
    shell.show()
    shell.resize(900, 620)
    app.processEvents()
    time.sleep(0.4)
    app.processEvents()

    texts = {}
    for kind, raw in (("text", RAW), ("image_screenshot", IMAGE_HINT)):
        payload = chain.feed_clipboard(raw, input_kind=kind)
        app.processEvents()
        time.sleep(0.3)
        app.processEvents()
        texts[kind] = js(shell.view, """(function(){
          var z = {};
          z.raw = document.getElementById('raw-text') &&
                  document.getElementById('raw-text').textContent || '';
          z.kind = document.body.dataset.input_kind || '';
          z.title = document.title;
          z.recs = [].map.call(document.querySelectorAll('#recommended .tile'),
                    function(e){return e.textContent;});
          z.others = [].map.call(document.querySelectorAll('#others .tile'),
                    function(e){return e.textContent;});
          z.zones = [].map.call(document.querySelectorAll('[data-zone]'),
                    function(e){return e.dataset.zone;});
          z.fed = document.body.dataset.fed || '';
          return JSON.stringify(z);})()""")
        # PySide6 6.8.3 把 JS 对象/数组回调成 ''，必须 JS 里 stringify 再 Python 解析。
        texts[kind] = json.loads(texts[kind])
        if not isinstance(texts[kind], dict):
            print("JS_ERROR kind=%s value=%r" % (kind, texts[kind]), flush=True)
            raise AssertionError("detect DOM 读取失败：%r" % (texts[kind],))
        shot = shots / ("detect-%s.png" % kind)
        shell.view.grab().save(str(shot))
        app.processEvents()
        print("DETECT kind=%s raw=%r recs=%s others=%s zones=%s fed=%s shot=%s" % (
            kind, texts[kind]["raw"], texts[kind]["recs"],
            texts[kind]["others"][:2], texts[kind]["zones"],
            texts[kind]["fed"], shot), flush=True)

    assert texts["text"]["raw"] == RAW, texts["text"]["raw"]
    assert texts["image_screenshot"]["raw"] == IMAGE_HINT
    assert texts["text"]["kind"] == "text"
    assert texts["image_screenshot"]["kind"] == "image_screenshot"
    assert texts["text"]["recs"] != texts["image_screenshot"]["recs"]
    assert texts["text"]["title"] != texts["image_screenshot"]["title"]
    assert "probe" not in json.dumps(texts, ensure_ascii=False)
    assert texts["text"]["fed"] == "1"

    # 三区可点：真调用 bridge.submitIntent / selectFixedTemplate 回到 Python。
    intent_events = len([e for e in chain.events if e["type"] == "intent"])
    fixed_events = len([e for e in chain.events if e["type"] == "fixed"])
    chain.bridge.submitIntent("zh.legacy")
    chain.bridge.selectFixedTemplate("render.interactive")
    app.processEvents()
    after_intent = len([e for e in chain.events if e["type"] == "intent"])
    after_fixed = len([e for e in chain.events if e["type"] == "fixed"])
    print("BRIDGE intents=%d->%d fixed=%d->%d" % (
        intent_events, after_intent, fixed_events, after_fixed), flush=True)
    assert after_intent == intent_events + 1
    assert after_fixed == fixed_events + 1

    print("NETWORK=%s" % len(NETWORK), flush=True)
    assert not NETWORK, NETWORK
    print("WIRING_PROBE=PASS", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
