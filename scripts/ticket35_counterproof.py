#!/usr/bin/env python3
"""票 35 关键断言反证：改坏 → 具名失败 → 字节还原 → sha256 一致 → marker 0 命中。"""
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
SCRATCH = Path("/home/zhang/.hermes/profiles/superpowers/cache/scratch/ticket35_cp")
SCRATCH.mkdir(parents=True, exist_ok=True)
# 运行期拼出标记，脚本自身不嵌入完整字面值，避免最终 grep 假命中。
MARKER = "TICKET35_" + "CP_MARKER"

APP = "src/clipllm02/studio/app.py"
CHAIN = "src/clipllm02/studio/web/chain.py"
SD = "src/clipllm02/studio/settings_dialog.py"
VISION = "src/clipllm02/studio/vision.py"
GUARD = "tests/test_json_boxes_collapse.py"

BREAKS = [
    {
        "name": "CP1 WebShell.show removed",
        "file": APP,
        "old": "        self.web_shell.show()\n",
        "new": f"        self.web_shell.hide()  # {MARKER}\n",
        "marker": MARKER,
        "gate": "tests/test_ticket35_real_entry.py",
        "expect": "test_start_creates_web_chain_with_shell_from_the_real_app",
    },
    {
        "name": "CP2 clipboard text payload emptied",
        "file": APP,
        "old": 'self.web_chain.feed_clipboard(text, input_kind="text")',
        "new": f'self.web_chain.feed_clipboard("", input_kind="text")  # {MARKER}',
        "marker": MARKER,
        "gate": "tests/test_ticket35_real_entry.py",
        "expect": "test_text_found_forwards_original_text_and_keeps_native_handler",
    },
    {
        "name": "CP3 gateway prompt replaced",
        "file": CHAIN,
        "old": "result = gw.explain(prompt, content)",
        "new": f'result = gw.explain("{MARKER}", content)',
        "marker": MARKER,
        "gate": "tests/test_ticket35_live_request.py",
        "expect": "test_intent_from_app_chain_calls_gateway_with_composed_prompt",
    },
    {
        "name": "CP4 result fields not fed",
        "file": CHAIN,
        "old": '"fields_html": render_structured_fields(data, descriptors),',
        "new": f'"fields_html": "{MARKER}",',
        "marker": MARKER,
        "gate": "tests/test_ticket35_live_request.py",
        "expect": "test_gateway_raw_is_expanded_onto_html_result_page",
    },
    {
        "name": "CP5 decision key box read-only again",
        "file": SD,
        "old": '            if key == "decision_model_key":\n',
        "new": ('            if key == "decision_model_key":\n'
                f'                edit.setReadOnly(True)  # {MARKER}\n'),
        "marker": MARKER,
        "gate": "tests/test_ticket35_decision_key.py",
        "expect": "test_key_box_is_editable_and_persisted_with_new_hint",
    },
    {
        "name": "CP6 decision key env fallback absent (manual only)",
        "file": VISION,
        "old": '    return str(decision.get("decision_model_key") or "").strip()',
        "new": (f'    return agnes_api_key()  # {MARKER}'),
        "marker": MARKER,
        "gate": "tests/test_ticket35_decision_key.py",
        "expect": "test_empty_decision_key_stays_empty_no_env_fallback",
    },
    {
        "name": "CP7 app.py ledger after-hash broken",
        "file": GUARD,
        "old": '"f0d60dce605644579211d087677caaf9fe74a9047a7d6b8c1e639cc1aa6c2bb4"',
        "new": '"f0d60dce605644579211d087677caaf9fe74a9047a7d6b8c1e639cc1aa6c2bb5"',
        "marker": "aa6c2bb5",
        "gate": "tests/test_ticket35_guard_ledger.py",
        "expect": "test_app_py_moved_from_trunk_to_change_ledger",
    },
    {
        "name": "CP8 trunk hash still guarded",
        "file": GUARD,
        "old": '"3ba3790af1ae6f06b91780e44739acfec6179a984b8c60cf995c435a4cdce59e"',
        "new": '"3ba3790af1ae6f06b91780e44739acfec6179a984b8c60cf995c435a4cdce59f"',
        "marker": "cdce59f",
        "gate": "tests/test_json_boxes_collapse.py",
        "expect": "test_frozen_file_hashes_match_baseline",
    },
]


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def clear_pyc(rel: str) -> None:
    base = ROOT / rel
    cache = base.parent / "__pycache__"
    if cache.is_dir():
        shutil.rmtree(cache, ignore_errors=True)


def run(rel: str) -> str:
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
    proc = subprocess.run([str(PY), "-m", "pytest", "-q", rel], cwd=ROOT,
                          env=env, capture_output=True, text=True, timeout=240)
    return proc.stdout + "\n" + proc.stderr


results = []
try:
    for case in BREAKS:
        target = ROOT / case["file"]
        original = target.read_bytes()
        before = sha(target)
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
        residue = target.read_text(encoding="utf-8").count(case["marker"])
        named = case["expect"] in out
        failed = "failed" in out.lower()
        ok = before == after and residue == 0 and named and failed
        summary = [ln.strip() for ln in out.splitlines()
                   if "failed" in ln or "passed" in ln]
        rec = {"name": case["name"], "status": "OK" if ok else "BAD",
               "before": before, "after": after,
               "sha_equal": before == after, "marker_hits": residue,
               "named_failure": named, "summary": summary[-1] if summary else ""}
        results.append(rec)
        print(json.dumps(rec, ensure_ascii=False), flush=True)
finally:
    pass

print("COUNTERPROOF_SUMMARY=" + json.dumps(
    {"total": len(results),
     "ok": sum(1 for r in results if r.get("status") == "OK"),
     "bad": [r["name"] for r in results if r.get("status") != "OK"]},
    ensure_ascii=False))
sys.exit(0 if all(r.get("status") == "OK" for r in results) else 1)
