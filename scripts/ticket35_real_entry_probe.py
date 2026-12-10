#!/usr/bin/env python3
"""票 35 验收①：真入口 clipllm02-desktop 启动后看到 HTML 三页（offscreen DOM）。

走的必须是 __main__.main() 真入口：用 Recording 子类捕获 main() 自己构造的
StudioApp，不用探针自己 new 的 WebChain/WebShell。0 网络护栏在导入前装好。
"""
import json
import os
import socket
import sys
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS",
                      "--no-sandbox --enable-unsafe-swiftshader")


def _blocked(*_args, **_kwargs):
    raise RuntimeError("NETWORK BLOCKED — ticket35 probe is offline")


import urllib.request  # noqa: E402
urllib.request.urlopen = _blocked
socket.create_connection = _blocked

from PySide6.QtCore import Qt, QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts, True)
_APP = QApplication.instance() or QApplication([])
from clipllm02 import load_defaults  # noqa: E402
import clipllm02.studio.__main__ as entry  # noqa: E402
import clipllm02.studio.app as app_mod  # noqa: E402
import clipllm02.studio.config as config_mod  # noqa: E402
from clipllm02.studio.web.host import DOM_MARKERS  # noqa: E402

CREATED = []
STATUS = {"ok": False}

_REAL = app_mod.StudioApp


class _Recording(_REAL):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        CREATED.append(self)


# __main__.main() 在函数体内 from .app import StudioApp / from .config import
# load_config，所以必须在调用 main() 前替换模块属性，真入口才会用到它们。
app_mod.StudioApp = _Recording
config_mod.load_config = lambda: load_defaults()      # 不读真实用户配置
entry.check_single_instance = lambda: None            # 不碰用户单实例锁

RAW = "票35 真入口原文：薛定谔方程与量子退相干"


def dump():
    try:
        assert len(CREATED) == 1, "main() 没有构造恰好一个 StudioApp"
        studio = CREATED[0]
        shell = studio.web_shell
        chain = studio.web_chain
        assert shell is not None and chain.shell is shell
        print(f"ENTRY=clipllm02.studio.__main__.main CREATED={len(CREATED)} "
              f"SHELL={shell.objectName()} VISIBLE={bool(shell.isVisible())} "
              f"CHAIN_IS_APP_CREATED={chain is studio.web_chain}")

        # 通过 app.py:131 的真实剪贴板信号喂入用户原文，再读真实 DOM。
        studio.clip_monitor.text_found.emit(RAW)
        js = ("JSON.stringify({raw:document.querySelector('#raw-text').textContent,"
              " fed:document.body.dataset.fed,kind:document.body.dataset.input_kind,"
              " zones:[...document.querySelectorAll('[data-zone]')].map(e=>e.dataset.zone)})")
        got = json.loads(shell.js(js))
        assert got["raw"] == RAW, "HTML 初判页没显示真复制的原文"
        assert got["fed"] == "1"
        assert got["kind"] == "text"
        assert got["zones"] == ["query_methods", "other_angles", "custom_input"]
        print(f"DETECT raw='{got['raw']}' kind={got['kind']} fed={got['fed']} "
              f"zones={got['zones']}")

        for name in ("detect", "result", "settings"):
            shell.set_page(name)
            marker = DOM_MARKERS[name]
            marker_value = marker.split('"')[1]
            dom = json.loads(shell.js(
                "JSON.stringify({marker:document.body.getAttribute('data-marker')"
                "==='" + marker_value + "',ready:document.body.dataset.ready,"
                "page:document.body.dataset.page})"))
            assert dom["marker"] and dom["ready"] == "1", f"{name} 页未就绪"
            print(f"PAGE name={name} marker={dom['marker']} "
                  f"ready={dom['ready']} data-page={dom['page']}")
        print("NETWORK=0")
        STATUS["ok"] = True
        print("ENTRY_HTML_PROBE=PASS")
    except Exception:
        traceback.print_exc()
        print("ENTRY_HTML_PROBE=FAIL")
    finally:
        app = QApplication.instance()
        if app is not None:
            app.quit()


def _force_quit():
    if not STATUS["ok"]:
        print("ENTRY_HTML_PROBE=TIMEOUT")
    app = QApplication.instance()
    if app is not None:
        app.quit()


QTimer.singleShot(1500, dump)
QTimer.singleShot(12000, _force_quit)
rc = entry.main(["--offscreen"])
print(f"MAIN_RETURN={rc}")
sys.exit(0 if STATUS["ok"] else 1)
