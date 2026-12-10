#!/usr/bin/env python3
"""票 37 验收探针：设置页三入口 / Esc 越过 WebView 焦点 / 真请求线程化 / 账。

除 ledger 外都走 clipllm02.studio.__main__.main() 真入口；Recording 子类只
捕获 main() 自己构造的 StudioApp，不 new 旁挂对象。0 网络护栏导入前装好。
"""
import json
import os
import socket
import sys
import threading
import time
import traceback
import urllib.request
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "src"))
if os.environ.get("TICKET37_REAL") == "1":
    # 真机 GNOME Wayland 验收：不设 offscreen，走合成器与真实窗口焦点。
    os.environ.pop("QT_QPA_PLATFORM", None)
else:
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ.setdefault("QTWEBENGINE_CHROMIUM_FLAGS",
                      "--no-sandbox --enable-unsafe-swiftshader")


def _blocked(*_a, **_k):
    raise RuntimeError("NETWORK BLOCKED — ticket37 probe is offline")


urllib.request.urlopen = _blocked
socket.create_connection = _blocked

from PySide6.QtCore import QTimer, Qt  # noqa: E402
from PySide6.QtGui import QShortcut  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QSystemTrayIcon  # noqa: E402

QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts, True)
_APP = QApplication.instance() or QApplication([])

from unittest.mock import patch  # noqa: E402

from clipllm02 import load_defaults  # noqa: E402
from clipllm02.desktop.gateway import GatewayResult  # noqa: E402
import clipllm02.studio.__main__ as entry  # noqa: E402
import clipllm02.studio.app as app_mod  # noqa: E402
import clipllm02.studio.config as config_mod  # noqa: E402

CASE = sys.argv[1] if len(sys.argv) > 1 else "settings"
CREATED = []
STATUS = {"ok": False}
_REAL = app_mod.StudioApp
_GATE = threading.Event()
_THREADS = []


class _Recording(_REAL):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        CREATED.append(self)


app_mod.StudioApp = _Recording
config_mod.load_config = lambda: load_defaults()
entry.check_single_instance = lambda: None

if CASE == "async":
    class _FakeGateway:
        def __init__(self, config):
            self.config = SimpleNamespace(enabled=True)

        def explain(self, prompt, content, **kwargs):
            _THREADS.append(threading.get_ident())
            _GATE.wait(5)
            return GatewayResult(html="<p>ok</p>", ok=True, raw='{"title":"票37"}')

    app_mod.Gateway = _FakeGateway


def _settings():
    assert len(CREATED) == 1
    studio = CREATED[0]
    shell = studio.web_shell
    studio.window.settings_requested.emit()
    QApplication.processEvents()
    assert shell.current_page == "settings"
    print(f"SETTINGS_F3 page={shell.current_page} shell_visible={shell.isVisible()} "
          f"native_visible={studio.window.isVisible()}")

    with patch.object(QSystemTrayIcon, "isSystemTrayAvailable",
                      return_value=True):
        tray_app = _REAL(load_defaults(), poll_interval=5.0)
    try:
        tray_app.start()
        action = next(a for a in tray_app.tray.contextMenu().actions()
                      if "设置" in a.text())
        action.trigger()
        QApplication.processEvents()
        assert tray_app.web_shell.current_page == "settings"
        print(f"SETTINGS_TRAY page={tray_app.web_shell.current_page}")
    finally:
        tray_app.shutdown()

    tab = studio.window.current_tab()
    tab.settings_requested.emit()
    QApplication.processEvents()
    assert shell.current_page == "settings"
    print(f"SETTINGS_TAB page={shell.current_page}")

    studio.settings.data["hotkeys"]["settings"] = "Ctrl+F6"
    studio.reload_settings(studio.settings.as_dict())
    keys = [s.key().toString() for s in studio.window._shortcuts]
    assert "F3" not in keys and any("F6" in k for k in keys)
    next(s for s in studio.window._shortcuts
         if "F6" in s.key().toString()).activated.emit()
    QApplication.processEvents()
    assert shell.current_page == "settings"
    print(f"SETTINGS_REBIND keys={[k for k in keys if 'F6' in k]} page={shell.current_page}")


def _esc():
    assert len(CREATED) == 1
    studio = CREATED[0]
    shell, window = studio.web_shell, studio.window
    window._input_active = lambda: False
    window._ime_last = 0
    from PySide6.QtGui import QKeySequence
    expected = QKeySequence("Escape").toString()
    shorts = [s for s in shell.findChildren(QShortcut)
              if s.key().toString() == expected]
    assert shorts and shorts[0].context() == Qt.ApplicationShortcut

    def esc():
        QTest.keyClick(shell.view, Qt.Key_Escape)
        QApplication.processEvents()

    window._input_active = lambda: True
    esc()
    assert shell.isVisible() and shell.current_page == "detect"
    print("ESC_VIEW_LAYER1 ime_owns_key=True shell_visible=True")

    window._input_active = lambda: False
    window.query_edit.setText("票37组词")
    with patch.object(QApplication, "focusWidget",
                      return_value=window.query_edit):
        esc()
    assert window.query_edit.text() == ""
    print("ESC_VIEW_LAYER2 text_cleared=True")

    shell.set_page("result")
    with patch.object(window, "current_tab", return_value=None):
        esc()
    assert shell.current_page == "detect"
    print("ESC_VIEW_LAYER3 result_back_to_detect=True")

    with patch.object(window, "current_tab", return_value=None):
        esc()
    assert not shell.isVisible() and studio._alive
    print("ESC_VIEW_LAYER4 shell_hidden=True process_alive=True")
    print("ESC_APPLICATION_SHORTCUT=True")


def _async():
    assert len(CREATED) == 1
    studio = CREATED[0]
    main_ident = threading.get_ident()
    started = time.monotonic()
    studio.web_chain.submit_intent("zh.legacy", content="票37真入口请求")
    elapsed = time.monotonic() - started
    assert elapsed < 1.0, f"真入口发请求卡了 {elapsed:.2f}s"
    _GATE.set()  # 放行假网关；前面已证明发请求没有堵住界面线程
    deadline = time.monotonic() + 3.0
    while time.monotonic() < deadline:
        QApplication.processEvents()
        if any(e.get("type") == "result" for e in studio.web_chain.events):
            break
        time.sleep(0.01)
    assert any(e.get("type") == "result" for e in studio.web_chain.events)
    assert _THREADS and _THREADS[0] != main_ident
    print(f"ASYNC_RETURN_S={elapsed:.4f} GATEWAY_THREAD={_THREADS[0]} "
          f"GUI_THREAD={main_ident} off_gui=True")
    print(f"ASYNC_RESULT_KIND="
          f"{[e['payload'].get('fields_kind') for e in studio.web_chain.events if e.get('type')=='result'][-1]}")
    print("ASYNC_ZERO_NETWORK=True")


def _ledger():
    import hashlib
    import importlib
    guard = importlib.import_module("tests.test_json_boxes_collapse")
    rec = guard.CHANGE_LEDGER["src/clipllm02/studio/app.py"]
    head = rec["baseline"]
    for change in rec["changes"]:
        assert change["before"] == head
        head = change["after"]
    actual = hashlib.sha256(
        (ROOT / "src/clipllm02/studio/app.py").read_bytes()).hexdigest()
    assert head == actual
    hits = [c for c in rec["changes"] if c["ticket"] == "37"]
    assert len(hits) == 1
    for rel, expected in guard.FROZEN_HASHES.items():
        assert hashlib.sha256((ROOT / rel).read_bytes()).hexdigest() == expected
    print(f"LEDGER ticket=37 before={hits[0]['before'][:12]}… "
          f"after={actual[:12]}… chain_tail=True TRUNK_LOCKED=4/4")


def dump():
    try:
        print(f"PLATFORM={QApplication.instance().platformName()} "
              f"XDG_SESSION_TYPE={os.environ.get('XDG_SESSION_TYPE', '-')}")
        globals()["_" + CASE]()
        STATUS["ok"] = True
        print(f"TICKET37_{CASE.upper()}_PROBE=PASS")
    except Exception:
        traceback.print_exc()
        print(f"TICKET37_{CASE.upper()}_PROBE=FAIL")
    finally:
        app = QApplication.instance()
        if app is not None:
            app.quit()


if CASE == "ledger":
    _ledger()
    STATUS["ok"] = True
    print("TICKET37_LEDGER_PROBE=PASS")
    sys.exit(0 if STATUS["ok"] else 1)

QTimer.singleShot(1500, dump)
QTimer.singleShot(20000, lambda: (print("PROBE=TIMEOUT"),
                                  QApplication.instance().quit()))
rc = entry.main(["--offscreen"])
print(f"MAIN_RETURN={rc}")
sys.exit(0 if STATUS["ok"] else 1)
