"""票30 ① 底座：venv desktop extra + spec 从项目自身目录读 + 入口可启动。"""
from __future__ import annotations

import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VENV_PY = ROOT / ".venv" / "bin" / "python"
DESKTOP = ROOT / ".venv" / "bin" / "clipllm02-desktop"


def test_venv_has_desktop_extra():
    assert VENV_PY.is_file(), ".venv 缺失：先用 uv 重建 virtualenv"
    out = subprocess.run(
        [str(VENV_PY), "-c",
         "import PySide6, pygments, PySide6.QtWebEngineWidgets; "
         "print(PySide6.__version__, pygments.__version__)"],
        capture_output=True, text=True, timeout=90)
    assert out.returncode == 0, out.stderr
    version, pyg = out.stdout.split()
    assert tuple(int(x) for x in version.split(".")[:2]) >= (6, 8), version
    assert tuple(int(x) for x in pyg.split(".")[:2]) >= (2, 15), pyg


def test_spec_dir_points_to_project_own_spec():
    from clipllm02.settings import DEFAULT_SPEC_DIR, load_defaults
    assert DEFAULT_SPEC_DIR.resolve() == (ROOT / "spec").resolve(), DEFAULT_SPEC_DIR
    settings = load_defaults(DEFAULT_SPEC_DIR)
    assert settings.routes, "spec/ 出厂路由没读到"


def test_desktop_entry_starts_without_external_spec_dir(monkeypatch):
    monkeypatch.delenv("CLIPLLM02_SPEC_DIR", raising=False)
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
    out = subprocess.run(
        [str(DESKTOP), "--smoke", "票30 底座自检"],
        capture_output=True, text=True, timeout=180, env=env, cwd=str(ROOT))
    assert out.returncode == 0, out.stderr[-2000:]
    assert "clip-llm Studio" in out.stdout, out.stdout[-2000:]
