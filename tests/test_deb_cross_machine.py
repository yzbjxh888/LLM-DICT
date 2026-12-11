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

    def test_pyside6_usable_range_with_addons(self):
        # 可用区间 [6.8.3, 6.12)：下界=本机 venv 实跑验证那套；上界避开
        # 6.12.x 拆出 PySide6-WebEngine + GBM/SCANOUT 在本机 SIGABRT。
        # 区间内任一版本只要过 WebEngine/abi3/冒烟守卫即可，不再写死单版本。
        self.assertIn('PYSIDE6_MIN="6.8.3"', self.text)
        self.assertIn('PYSIDE6_MAX="6.12.0"', self.text)
        self.assertIn('PySide6_Essentials-*.dist-info', self.text)
        self.assertIn('PySide6_Addons-*.dist-info', self.text)
        self.assertIn('version_in_range', self.text)
        self.assertNotIn("'PySide6>=6.8,<7'", self.text)

    def test_offline_first_online_fallback(self):
        # 优先复用 .venv 里落在区间内的整套（断网可打包），没有才联网装
        self.assertIn('.venv/lib/python*/site-packages', self.text)
        self.assertIn('if [ -n "$VENV_SITE" ]; then', self.text)
        self.assertIn('PySide6-Essentials>=${PYSIDE6_MIN},<${PYSIDE6_MAX}', self.text)
        self.assertIn('PySide6-Addons>=${PYSIDE6_MIN},<${PYSIDE6_MAX}', self.text)

    def test_build_guard_enforces_same_version_in_range(self):
        # Essentials/Addons 必须同版本且落在区间内，防止拼出半残依赖
        self.assertIn('[ "$ever" != "$aver" ] || ! version_in_range "$ever"', self.text)

    def test_build_guard_smoke_creates_webengine_view(self):
        # 光 import 会假阳性：必须真创建 QWebEngineView 才抓得出 SIGABRT/缺库
        self.assertIn('QWebEngineView().setHtml', self.text)
        self.assertIn('QT_QPA_PLATFORM=offscreen', self.text)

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
