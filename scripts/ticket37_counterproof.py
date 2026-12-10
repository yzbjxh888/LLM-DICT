#!/usr/bin/env python3
"""票 37 关键断言反证：改坏 → 具名失败 → 字节还原 → sha256 一致 → marker 0。

沿用 scripts/ticket36_counterproof.py 的结构；每个 break 只改一处锚点，
finally 里按原字节写回，并清 __pycache__ 防止同秒同大小 .pyc 复用。
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PY = ROOT / ".venv/bin/python"
MARKER = "TICKET37_" + "CP_MARKER"

APP = "src/clipllm02/studio/app.py"
HOST = "src/clipllm02/studio/web/host.py"
CHAIN = "src/clipllm02/studio/web/chain.py"
MAIN = "src/clipllm02/studio/main_window.py"
GUARD = "tests/test_json_boxes_collapse.py"
SETTINGS = "tests/test_ticket37_settings_entries.py"
ESC = "tests/test_ticket37_esc_focus.py"
ASYNC = "tests/test_ticket37_async_request.py"
LEDGER = "tests/test_ticket37_ledger.py"

BREAKS = [
    {
        "name": "CP1 F3 entry back to native open_settings",
        "file": APP,
        "old": "self.window.settings_requested.connect(self.open_html_settings)",
        "new": f"self.window.settings_requested.connect(self.open_settings)  # {MARKER}",
        "gate": SETTINGS,
        "expect": "test_f3_signal_opens_html_settings_page",
    },
    {
        "name": "CP2 tray entry back to native open_settings",
        "file": APP,
        "old": 'menu.addAction("⚙ 设置 (F3)", self.open_html_settings)',
        "new": f'menu.addAction("⚙ 设置 (F3)", self.open_settings)  # {MARKER}',
        "gate": SETTINGS,
        "expect": "test_tray_action_opens_html_settings_page",
    },
    {
        "name": "CP3 tab entry back to native open_settings",
        "file": APP,
        "old": "tab.settings_requested.connect(self.open_html_settings)",
        "new": f"tab.settings_requested.connect(self.open_settings)  # {MARKER}",
        "gate": SETTINGS,
        "expect": "test_tab_signal_opens_html_settings_page",
    },
    {
        "name": "CP4 dismiss shortcut downgraded to WindowShortcut",
        "file": HOST,
        "old": "self._dismiss_shortcut.setContext(Qt.ApplicationShortcut)",
        "new": f"self._dismiss_shortcut.setContext(Qt.WindowShortcut)  # {MARKER}",
        "gate": ESC,
        "expect": "test_dismiss_shortcut_is_application_global",
    },
    {
        "name": "CP5 WebView Esc forwarding removed",
        "file": HOST,
        "old": "QCoreApplication.sendEvent(self.window(), event)",
        "new": f"pass  # {MARKER}",
        "gate": ESC,
        "expect": "test_direct_view_event_is_forwarded_to_shell",
    },
    {
        "name": "CP6 request made synchronous again",
        "file": CHAIN,
        "old": "threading.Thread(target=work, daemon=True).start()",
        "new": f"work()  # {MARKER}",
        "gate": ASYNC,
        "expect": "test_submit_returns_immediately_while_request_blocks",
    },
    {
        "name": "CP7 dispatcher delivery disconnected",
        "file": CHAIN,
        "old": "self.finished.connect(self._on_finished)",
        "new": f"pass  # {MARKER}",
        "gate": ASYNC,
        "expect": "test_result_is_delivered_on_gui_thread",
    },
    {
        "name": "CP8 four-layer state machine disabled (green-at-RED guard)",
        "file": MAIN,
        "old": "    def _on_dismiss(self) -> None:\n",
        "new": f"    def _on_dismiss(self) -> None:\n        return  # {MARKER}\n",
        "gate": ESC,
        "expect": "test_four_layers_from_focused_webview",
    },
    {
        "name": "CP9 ticket=37 after hash broken",
        "file": GUARD,
        "old": ('"after":  # 票 37 改后实测\n'
                '                "5f1e6670774ee0ef43bdd9d65330e354dd7415a04df5938ae438a10f9ff53a07"'),
        "new": ('"after":  # 票 37 改后实测\n'
                '                "5f1e6670774ee0ef43bdd9d65330e354dd7415a04df5938ae438a10f9ff53a08"'),
        "gate": LEDGER,
        "expect": "test_ticket37_after_matches_actual_file_hash",
    },
    {
        "name": "CP10 trunk expected hash broken (must still SUBFAIL)",
        "file": GUARD,
        "old": '"3ba3790af1ae6f06b91780e44739acfec6179a984b8c60cf995c435a4cdce59e"',
        "new": '"3ba3790af1ae6f06b91780e44739acfec6179a984b8c60cf995c435a4cdce59f"',
        "gate": GUARD,
        "expect": "test_frozen_file_hashes_match_baseline",
    },
    {
        "name": "CP11 native open_settings reintroduced (green-at-RED guard)",
        "file": APP,
        "old": "    def open_html_settings(self) -> None:\n",
        "new": f"    def open_settings(self) -> None:  # {MARKER}\n        pass\n\n    def open_html_settings(self) -> None:\n",
        "gate": SETTINGS,
        "expect": "test_native_open_settings_is_retired",
    },
]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def clear_pyc(rel):
    cache = (ROOT / rel).parent / "__pycache__"
    if cache.is_dir():
        shutil.rmtree(cache, ignore_errors=True)


def run(rel):
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
    proc = subprocess.run([str(PY), "-m", "pytest", "-q", rel], cwd=ROOT,
                          env=env, capture_output=True, text=True, timeout=240)
    return proc.stdout + "\n" + proc.stderr


results = []
for case in BREAKS:
    target = ROOT / case["file"]
    original = target.read_bytes()
    before = sha(target)
    marker = MARKER if MARKER in case["new"] else case["new"].split('"')[-2]
    count = original.decode("utf-8").count(case["old"])
    if count != 1:
        results.append({"name": case["name"], "status": "SKIP",
                        "reason": f"anchor count={count}"})
        print(json.dumps(results[-1], ensure_ascii=False), flush=True)
        continue
    clear_pyc(case["file"])
    try:
        target.write_bytes(original.decode("utf-8").replace(
            case["old"], case["new"], 1).encode("utf-8"))
        out = run(case["gate"])
    finally:
        target.write_bytes(original)
        clear_pyc(case["file"])
    after = sha(target)
    residue = target.read_text(encoding="utf-8").count(marker)
    named = case["expect"] in out
    failed = "failed" in out.lower()
    ok = before == after and residue == 0 and named and failed
    summary = [ln.strip() for ln in out.splitlines()
               if "failed" in ln or "passed" in ln]
    rec = {"name": case["name"], "status": "OK" if ok else "BAD",
           "before": before, "after": after, "sha_equal": before == after,
           "marker_hits": residue, "named_failure": named,
           "summary": summary[-1] if summary else ""}
    results.append(rec)
    print(json.dumps(rec, ensure_ascii=False), flush=True)

print("COUNTERPROOF_SUMMARY=" + json.dumps(
    {"total": len(results),
     "ok": sum(1 for r in results if r.get("status") == "OK"),
     "bad": [r["name"] for r in results if r.get("status") != "OK"]},
    ensure_ascii=False))
sys.exit(0 if all(r.get("status") == "OK" for r in results) else 1)
