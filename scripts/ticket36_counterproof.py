#!/usr/bin/env python3
"""票 36 关键断言反证：改坏 → 具名失败 → 字节还原 → sha256 一致 → marker 0。"""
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
MARKER = "TICKET36_" + "CP_MARKER"

APP = "src/clipllm02/studio/app.py"
HOST = "src/clipllm02/studio/web/host.py"
GUARD = "tests/test_json_boxes_collapse.py"

BREAKS = [
    {
        "name": "CP1 native window shown at start",
        "file": APP,
        "old": "        self.ipc_timer.start()\n        # 票 36：原生窗口仍构造",
        "new": f"        self.ipc_timer.start()\n        self.window.show_without_focus()  # {MARKER}\n        # 票 36：原生窗口仍构造",
        "gate": "tests/test_ticket36_single_window.py",
        "expect": "test_start_shows_only_html_webshell",
    },
    {
        "name": "CP2 tray wakes native window",
        "file": APP,
        "old": ("    def _on_tray_activated(self, reason) -> None:\n"
                "        if reason == QSystemTrayIcon.ActivationReason.Trigger:\n"
                "            self._raise_webshell()"),
        "new": ("    def _on_tray_activated(self, reason) -> None:\n"
                "        if reason == QSystemTrayIcon.ActivationReason.Trigger:\n"
                f"            self.window.show_without_focus(bring_to_front=True)  # {MARKER}"),
        "gate": "tests/test_ticket36_wake_entries.py",
        "expect": "test_tray_activation_wakes_webshell_only",
    },
    {
        "name": "CP3 clipboard wakes native window",
        "file": APP,
        "old": ("            # 票 36：带到前面的是 HTML WebShell，原生窗口保持隐藏。\n"
                "            self._raise_webshell()"),
        "new": ("            # 票 36：带到前面的是 HTML WebShell，原生窗口保持隐藏。\n"
                f"            self.window.show_without_focus(bring_to_front=True)  # {MARKER}"),
        "gate": "tests/test_ticket36_wake_entries.py",
        "expect": "test_clipboard_text_wakes_webshell_only",
    },
    {
        "name": "CP4 WebShell title removed",
        "file": HOST,
        "old": '        self.setWindowTitle("clip-llm 释")',
        "new": f'        self.setWindowTitle("")  # {MARKER}',
        "gate": "tests/test_ticket36_single_window.py",
        "expect": "test_webshell_has_real_title_not_main_py",
    },
    {
        "name": "CP5 Escape keyPressEvent disabled",
        "file": HOST,
        "old": "        if event.key() == Qt.Key_Escape and callable(self.on_escape):",
        "new": f"        if False and callable(self.on_escape):  # {MARKER}",
        "gate": "tests/test_ticket36_esc_layers.py",
        "expect": "test_layer4_detect_page_hides_but_process_stays",
    },
    {
        "name": "CP6 window_hidden adapter disconnected",
        "file": APP,
        "old": "        self.window.window_hidden.connect(self._on_window_hidden)",
        "new": f"        pass  # {MARKER}",
        "gate": "tests/test_ticket36_esc_layers.py",
        "expect": "test_layer4_detect_page_hides_but_process_stays",
    },
    {
        "name": "CP7 app.py ticket=36 after-hash broken",
        "file": GUARD,
        "old": '"6ffd8cb16b11ef46fcf6df8dbd667e8a315144f3b4c5a2042551b9ec93494407"',
        "new": '"6ffd8cb16b11ef46fcf6df8dbd667e8a315144f3b4c5a2042551b9ec93494408"',
        "gate": "tests/test_ticket36_ledger.py",
        "expect": "test_app_py_has_ticket36_registration_and_continuous_chain",
    },
    {
        "name": "CP8 trunk expected hash broken (must still SUBFAIL)",
        "file": GUARD,
        "old": '"3ba3790af1ae6f06b91780e44739acfec6179a984b8c60cf995c435a4cdce59e"',
        "new": '"3ba3790af1ae6f06b91780e44739acfec6179a984b8c60cf995c435a4cdce59f"',
        "gate": "tests/test_json_boxes_collapse.py",
        "expect": "test_frozen_file_hashes_match_baseline",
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
