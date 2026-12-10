"""deb 必须可跨机安装：不得把构建机的解释器路径编进包里。

2026-12-10 回归：旧版用 `uv venv`，venv/bin/python 是指向
/home/zhang/.hermes/tools/python-3.14.9.../bin/python3.14 的绝对符号链接，
换机器即失效。改为依赖装进普通目录 deps + 启动器用目标机 /usr/bin/python3。
PySide6 / shiboken6 均为 cp310-abi3 wheel，一份依赖可跑任意 Python 3.10+。
"""
import os
import sys
import unittest
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
_SCRIPT = _ROOT / "scripts" / "build_deb.sh"


class TestDebCrossMachine(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = _SCRIPT.read_text(encoding="utf-8")

    def test_no_venv_anywhere_in_build(self):
        code = "\n".join(
            line for line in self.text.splitlines()
            if not line.lstrip().startswith("#")
        )
        self.assertNotIn("uv venv", code)
        self.assertNotIn("python3 -m venv", code)
        self.assertNotIn("$INSTALL/.venv", code)

    def test_deps_copied_as_plain_directory(self):
        self.assertIn('cp -a "$VENV_SITE/PySide6"', self.text)
        self.assertIn('"$INSTALL/deps/"', self.text)
        self.assertIn('PYTHONPATH="/opt/clipllm02/src:/opt/clipllm02/deps', self.text)

    def test_launchers_use_target_system_python(self):
        self.assertGreaterEqual(self.text.count("PY=/usr/bin/python3"), 3)
        self.assertNotIn("/opt/clipllm02/.venv/bin/python", self.text)

    def test_dev_console_scripts_not_bundled(self):
        # 从 venv/site-packages 复制，根本不带 bin/，无需事后剔除
        self.assertNotIn('"$VENV_SITE/bin"', self.text)

    def test_guard_rejects_build_machine_paths(self):
        self.assertIn("-lname '/*'", self.text)
        self.assertIn("/home/zhang", self.text)  # 仅出现在防回归扫描里

    def test_control_declares_system_python_floor(self):
        self.assertIn("Depends: python3 (>= 3.10)", self.text)

    def test_pyside6_pinned_to_683_with_addons(self):
        # 钉死 6.8.3（venv 已验证那套）：>=6.8 会解析到 6.12.1，其
        # GBM/SCANOUT 渲染路径在本机 SIGABRT，桌面图标一双击就闪退。
        # Essentials 不含 WebEngine，必须同时带 Addons。
        self.assertIn('PySide6_Essentials-6.8.3.dist-info', self.text)
        self.assertIn('PySide6_Addons-6.8.3.dist-info', self.text)
        self.assertNotIn("'PySide6>=6.8,<7'", self.text)
        self.assertIn('PySide6.__version__ == "6.8.3"', self.text)

    def test_build_guard_blocks_69plus(self):
        self.assertIn(r'^Version: 6\.(9|1[0-9])', self.text)

    def test_build_guard_checks_webengine_import(self):
        self.assertIn(
            "import PySide6.QtWebEngineCore, PySide6.QtWebEngineWidgets, PySide6.QtWebChannel",
            self.text,
        )

    def test_build_strips_pyc_from_deps(self):
        self.assertIn("-type d -name __pycache__ -prune -exec rm -rf", self.text)
        self.assertIn("-type f -name '*.pyc' -delete", self.text)

    def test_postinst_checks_webengine(self):
        self.assertIn(
            "import clipllm02, PySide6.QtWebEngineCore, PySide6.QtWebEngineWidgets",
            self.text,
        )


if __name__ == "__main__":
    unittest.main()
