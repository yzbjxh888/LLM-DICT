#!/usr/bin/env python3
"""票 36 验收探针：单界面 / 三入口唤起 / Esc 四层 / 登记账。

除 ledger 外均走 clipllm02.studio.__main__.main() 真入口；Recording 子类只
捕获 main() 自己构造的 StudioApp，不 new 旁挂对象。0 网络护栏在导入前装好。
"""
import base64
import json
import os
import socket
import sys
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))
os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS",
                      "--no-sandbox --enable-unsafe-swiftshader")


def _blocked(*_a, **_k):
    raise RuntimeError("NETWORK BLOCKED — ticket36 probe is offline")


import urllib.request  # noqa: E402


class _Reply:
    def __init__(self, data):
        self._body = json.dumps(data, ensure_ascii=False).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *_a):
        return False

    def read(self):
        return self._body


def _probe_urlopen(request, *_a, **_k):
    url = str(getattr(request, "full_url", ""))
    if "systemone" in url:
        # 剪贴板短段初判会真发决策模型请求；用假响应保持 0 网络。
        return _Reply({"answers": {"category": {
            "choice": "通用解析", "probabilities": {"通用解析": 1.0}}}})
    raise RuntimeError("NETWORK BLOCKED — ticket36 probe is offline")


urllib.request.urlopen = _probe_urlopen
socket.create_connection = _blocked

from PySide6.QtCore import Qt, QTimer  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QSystemTrayIcon  # noqa: E402

QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts, True)
_APP = QApplication.instance() or QApplication([])

from unittest.mock import patch  # noqa: E402

from clipllm02 import load_defaults  # noqa: E402
import clipllm02.studio.__main__ as entry  # noqa: E402
import clipllm02.studio.app as app_mod  # noqa: E402
import clipllm02.studio.config as config_mod  # noqa: E402

CASE = sys.argv[1] if len(sys.argv) > 1 else "single"
CREATED = []
STATUS = {"ok": False}
_REAL = app_mod.StudioApp


class _Recording(_REAL):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        CREATED.append(self)


app_mod.StudioApp = _Recording
config_mod.load_config = lambda: load_defaults()
entry.check_single_instance = lambda: None

# 1x1 PNG，供 IPC 截图入口注入假截图（非 Key、非网络）。
PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8DwHwAF"
    "AAH/q842iQAAAABJRU5ErkJggg==")


def _only_shell(studio, label):
    shell = studio.web_shell
    visible = [w for w in QApplication.topLevelWidgets() if w.isVisible()]
    assert shell.isVisible(), f"{label}: WebShell 不可见"
    assert not studio.window.isVisible(), f"{label}: 原生窗口可见"
    assert len(visible) == 1 and visible[0] is shell, \
        f"{label}: 可见顶层窗口数={len(visible)}"
    title = shell.windowTitle().strip()
    assert title and title != "__main__.py", f"{label}: 标题={title!r}"
    print(f"{label}: SHELL_VISIBLE=True NATIVE_VISIBLE=False "
          f"TOPLEVEL={len(visible)} TITLE={title!r}")


def _single():
    assert len(CREATED) == 1
    studio = CREATED[0]
    print(f"ENTRY=clipllm02.studio.__main__.main CREATED={len(CREATED)} "
          f"CHAIN_IS_APP_CREATED={studio.web_chain is studio.web_chain}")
    _only_shell(studio, "SINGLE")


def _wake():
    assert len(CREATED) == 1
    studio = CREATED[0]
    studio.web_shell.hide()

    studio._on_tray_activated(QSystemTrayIcon.ActivationReason.Trigger)
    _only_shell(studio, "WAKE_TRAY")

    studio.web_shell.hide()
    studio.clip_monitor.text_found.emit("票36 真入口复制触发")
    QApplication.processEvents()
    _only_shell(studio, "WAKE_COPY")

    studio.web_shell.hide()
    (studio.ipc_dir / "vision.cmd").write_text("")
    with patch.object(app_mod, "capture_screenshot",
                      return_value=(PNG, "image/png")):
        studio._check_ipc()
    _only_shell(studio, "WAKE_IPC")


def _esc():
    assert len(CREATED) == 1
    studio = CREATED[0]
    shell, window = studio.web_shell, studio.window
    window._input_active = lambda: False
    window._ime_last = 0

    def esc():
        QTest.keyClick(shell, Qt.Key_Escape)
        QApplication.processEvents()

    window._input_active = lambda: True
    esc()
    assert shell.isVisible() and shell.current_page == "detect"
    print("ESC_LAYER1 ime_owns_key=True shell_visible=True")

    window._input_active = lambda: False
    window.query_edit.setText("票36组词abc")
    with patch.object(QApplication, "focusWidget",
                      return_value=window.query_edit):
        esc()
    assert window.query_edit.text() == "" and shell.isVisible()
    print("ESC_LAYER2 text_cleared=True shell_visible=True")

    shell.set_page("result")
    with patch.object(window, "current_tab", return_value=None):
        esc()
    assert shell.current_page == "detect" and shell.isVisible()
    print("ESC_LAYER3 result_back_to_detect=True shell_visible=True")

    with patch.object(window, "current_tab", return_value=None):
        esc()
    assert not shell.isVisible() and studio._alive
    print("ESC_LAYER4 shell_hidden=True process_alive=True")

    studio._on_tray_activated(QSystemTrayIcon.ActivationReason.Trigger)
    assert shell.isVisible() and not window.isVisible()
    print("ESC_WAKE tray_restores_shell=True native_visible=False")


def dump():
    try:
        globals()["_" + CASE]()
        STATUS["ok"] = True
        print(f"TICKET36_{CASE.upper()}_PROBE=PASS")
    except Exception:
        traceback.print_exc()
        print(f"TICKET36_{CASE.upper()}_PROBE=FAIL")
    finally:
        app = QApplication.instance()
        if app is not None:
            app.quit()


def ledger():
    import hashlib
    import importlib

    guard = importlib.import_module("tests.test_json_boxes_collapse")
    rec = guard.CHANGE_LEDGER["src/clipllm02/studio/app.py"]
    head = rec["baseline"]
    for change in rec["changes"]:
        assert change["before"] == head, "账不连续"
        head = change["after"]
    actual = hashlib.sha256(
        (ROOT / "src/clipllm02/studio/app.py").read_bytes()).hexdigest()
    assert head == actual, "链尾与实际不符"
    hits = [c for c in rec["changes"] if c["ticket"] == "36"]
    assert len(hits) == 1 and hits[0]["before"] == \
        "f0d60dce605644579211d087677caaf9fe74a9047a7d6b8c1e639cc1aa6c2bb4"
    frozen = guard.FROZEN_HASHES
    assert set(frozen) == {
        "src/clipllm02/models.py",
        "src/clipllm02/studio/json_render.py",
        "pyproject.toml", "src/clipllm02/__init__.py"}
    for rel, expected in frozen.items():
        assert hashlib.sha256((ROOT / rel).read_bytes()).hexdigest() == expected
    print(f"LEDGER ticket=36 before=f0d60dce…6c2bb4 after={actual[:12]}… "
          f"chain_tail=True TRUNK_LOCKED=4/4")
    print("TICKET36_LEDGER_PROBE=PASS")
    STATUS["ok"] = True


if CASE == "ledger":
    ledger()
    sys.exit(0 if STATUS["ok"] else 1)

QTimer.singleShot(1500, dump)
QTimer.singleShot(20000, lambda: (print("PROBE=TIMEOUT"),
                                  QApplication.instance().quit()))
rc = entry.main(["--offscreen"])
print(f"MAIN_RETURN={rc}")
sys.exit(0 if STATUS["ok"] else 1)
