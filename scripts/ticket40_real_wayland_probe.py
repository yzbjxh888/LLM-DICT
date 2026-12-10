#!/usr/bin/env python3
"""票 40 真机 Wayland 证据探针：握手时序 + 启动两区 + 设置页回填 + 点击有反应。

不加 QT_QPA_PLATFORM=offscreen。打印证据并内联断言；截图落盘供人工对照。
真机窗口的 AT-SPI 树另由 cua capture(mode='ax') 取，见票 40 verification。
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

assert "QT_QPA_PLATFORM" not in os.environ, "真机探针禁止 offscreen"

from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
from PySide6.QtGui import QGuiApplication  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

APP = QApplication.instance() or QApplication([])
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from clipllm02 import load_defaults  # noqa: E402
from clipllm02.studio.app import StudioApp  # noqa: E402
SHOTS = ROOT / ".factory/verify/ticket40/shots"
SHOTS.mkdir(parents=True, exist_ok=True)


def pump(ms=200):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def dom(shell, expr):
    script = "JSON.stringify((function(){%s})())" % expr
    for _ in range(10):
        raw = shell.js(script)
        if isinstance(raw, str) and raw:
            return json.loads(raw)
        pump(100)
    raise AssertionError("QWebChannel DOM 读取超时")


def main():
    screen = QGuiApplication.primaryScreen()
    print("PLATFORM=", APP.platformName(), "SCREEN=", screen.geometry().getRect(),
          flush=True)
    assert APP.platformName() == "wayland"

    studio = StudioApp(load_defaults())
    try:
        studio.start()
        shell = studio.web_shell
        # 握手前： freshly loaded page 的 fed 必须是 0（在自动 flush 前抓）。
        before = dom(shell, "return {fed:document.body.dataset.fed||'0',"
                            "hs:document.body.dataset.handshake||''};")
        print("HANDSHAKE_BEFORE=", json.dumps(before, ensure_ascii=False), flush=True)
        pump(400)
        after = dom(shell, "return {fed:document.body.dataset.fed||'0',"
                           "hs:document.body.dataset.handshake||'',"
                           "raw:document.getElementById('raw-text').textContent,"
                           "recommended:document.querySelectorAll('#recommended .tile').length,"
                           "others:document.querySelectorAll('#others .tile').length,"
                           "cards:document.querySelectorAll('#angle-cards .angle-card').length};")
        print("STARTUP_DOM=", json.dumps(after, ensure_ascii=False), flush=True)
        assert after["hs"] == "host-ready"
        assert after["fed"] == "1", "握手 flush 后必须为 1"
        assert after["recommended"] > 0 and after["others"] > 0, "两区必须有节点"
        shot = SHOTS / "detect-startup-real.png"
        assert shell.grab().save(str(shot))
        print("DETECT_SHOT=", shot, shot.stat().st_size, flush=True)

        # 真复制原文（走 feed_clipboard，等价于剪贴板事件投递后的链路）。
        studio.web_chain.feed_clipboard("T40 真复制原文：握手后可见")
        pump(300)
        copied = dom(shell, "return {raw:document.getElementById('raw-text').textContent,"
                            "fed:document.body.dataset.fed||'0',"
                            "hs:document.body.dataset.handshake||''};")
        print("CLIPBOARD_DOM=", json.dumps(copied, ensure_ascii=False), flush=True)
        assert "T40 真复制原文" in copied["raw"]
        assert copied["fed"] == "1" and copied["hs"] == "host-ready"

        # 点查询方式/其他角度/其他▾ 必须有反应（桥接信号 + DOM）。
        signals = []
        studio.web_chain.bridge.intentSubmitted.connect(signals.append)
        before_events = len(studio.web_chain.events)
        shell.js("document.getElementById('category-more').click()")
        pump(100)
        effect = dom(shell, "return {menuHidden:(document.getElementById('category-menu')||{}).hidden,"
                            "fed:document.body.dataset.fed||'0'};")
        print("MENU_EFFECT=", json.dumps(effect, ensure_ascii=False), flush=True)
        assert effect["menuHidden"] is False, "其他▾ 必须展开"
        # 点推荐查询方式（id 是真实 intent）验信号到 Python；其他角度项的
        # id=origin 等不是 intent，点击会进票 39 链路的 ValueError，本票不碰。
        shell.js("document.querySelector('#recommended .tile') && "
                 "document.querySelector('#recommended .tile').click()")
        pump(200)
        print("CLICK_SIGNALS=", signals, "events_delta=",
              len(studio.web_chain.events) - before_events, flush=True)
        assert signals, "点击必须把 intentSubmitted 送到 Python，不能被 && 吞掉"
        shell.set_page("detect")
        pump(200)

        # F3 信号入口：window.settings_requested -> open_html_settings -> set_page
        studio.window.settings_requested.emit()
        pump(400)
        settings = dom(shell, "return {page:document.body.dataset.page,"
                              "hs:document.body.dataset.handshake||'',"
                              "fed:document.body.dataset.fed||'0',"
                              "pages:document.querySelectorAll('.settings-page').length,"
                              "controls:document.querySelectorAll('[data-name]').length,"
                              "filled:Array.from(document.querySelectorAll('[data-name]'))"
                              ".filter(function(e){return e.dataset.filled==='1';}).length,"
                              "font:(document.querySelector('[data-name=font_spin]')||{}).value,"
                              "cats:document.querySelectorAll('#category-cards .card').length};")
        print("SETTINGS_DOM=", json.dumps(settings, ensure_ascii=False), flush=True)
        assert settings["page"] == "settings"
        assert settings["hs"] == "host-ready" and settings["fed"] == "1"
        assert settings["pages"] == 9 and settings["controls"] == 101
        assert settings["filled"] == 101 and settings["cats"] > 0
        assert settings["font"] not in (None, ""), "九页控件必须有真实配置值"
        shot2 = SHOTS / "settings-f3-real.png"
        assert shell.grab().save(str(shot2))
        print("SETTINGS_SHOT=", shot2, shot2.stat().st_size, flush=True)
        print("T40_REAL_WAYLAND=PASS", flush=True)
    finally:
        studio.shutdown()


if __name__ == "__main__":
    main()
