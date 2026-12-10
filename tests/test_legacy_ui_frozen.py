"""冻结隔离守卫：四个旧 QT UI 模块只留逻辑与测试载体，禁止源码侧改动字节或新增引用。

来源：2026-12-10 剥离地图 v2 的"S1/S2-lite 已完成、S3 起全量迁移代价过高"决策。
运行时旧界面已不可达（S1 删除原生设置入口、票 36 入口全部改道 HTML），
但 tests/ 下 61 个文件、344 处仍借这些类验证业务规则，故先冻结而非删除；
待逐簇迁移完成后，按 legacy-ui-retirement skill 退役本守卫与旧文件。

冻结内容：
1. 四个文件字节哈希不许变（settings_dialog.py 的哈希亦是账本链尾，双重保护）。
2. src/ 里对四个模块的 import 者集合不许扩大 —— 防止旧 UI 从任何新代码路径复活。

本守卫自身是"退役标记"：S11 删除旧文件时，须把本文件一并删掉（届时它已无保护对象）。
"""
import hashlib
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"

# 冻结基线：2026-12-10 实测，HEAD 0a19f41（S2-lite 之后）。
FROZEN_HASHES = {
    "src/clipllm02/studio/settings_dialog.py":
        "b6ba09732dfe2773f45c31ce6ae76bf25529dd27c7f4ead93b66a63b5d38d739",
    "src/clipllm02/studio/query_tab.py":
        "886a09249fa36f798cb32d7e0908acf90a8a923a46b979e5da095f88792e129a",
    "src/clipllm02/studio/main_window.py":
        "babc82f91bf30b8014f52781c3fab77c202e835563f11997302830287232c59d",
    "src/clipllm02/studio/settings_skin.py":
        "a1f0a13bf6ad064cd57400e0681a512ab22295054db661d547bd2accb3f21b20",
}

# 允许的 src import 者（当前基线，冻结後不许新增）。
ALLOWED_IMPORTERS = {
    "settings_dialog": frozenset(),
    "query_tab": frozenset({
        "clipllm02/studio/app.py",
        "clipllm02/studio/main_window.py",
    }),
    "main_window": frozenset({
        "clipllm02/studio/__main__.py",
        "clipllm02/studio/app.py",
    }),
    "settings_skin": frozenset({
        "clipllm02/studio/settings_dialog.py",
    }),
}

_IMPORT_RE_TMPL = r"(?:from\s+[\w.]*\b|import\s+)[\w.]*\b{module}\b"


def sha(rel):
    return hashlib.sha256((ROOT / rel).read_bytes()).hexdigest()


def src_importers_of(module):
    """src/ 中 import 了 module 的文件集合（相对 src/），忽略注释行。"""
    pattern = re.compile(_IMPORT_RE_TMPL.format(module=re.escape(module)))
    found = set()
    for path in SRC.rglob("*.py"):
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip().startswith("#"):
                continue
            if pattern.search(line):
                found.add(path.relative_to(SRC).as_posix())
                break
    return found


class TestLegacyUIFrozen(unittest.TestCase):
    def test_legacy_ui_bytes_frozen(self):
        for rel, expected in FROZEN_HASHES.items():
            with self.subTest(file=rel):
                self.assertEqual(sha(rel), expected,
                                 f"旧 UI 文件被改动（冻结隔离禁止）：{rel}")

    def test_no_new_src_importers(self):
        for module, allowed in ALLOWED_IMPORTERS.items():
            with self.subTest(module=module):
                actual = src_importers_of(module)
                self.assertLessEqual(actual, allowed,
                                     f"旧 UI 出现新 import 者（冻结隔离禁止）："
                                     f"{module} 新增 {sorted(actual - allowed)}")

    def test_detector_would_catch_a_new_importer(self):
        """正因探针：证明检测器真能抓到新增引用，守卫不是空壳。"""
        pattern = re.compile(
            _IMPORT_RE_TMPL.format(module=re.escape("settings_dialog")))
        fake_lines = [
            "from .settings_dialog import SettingsDialog",
            "# from .settings_dialog import SettingsDialog",
            "x = 'settings_dialog'",
        ]
        # 用与 src_importers_of 相同的判定逻辑：非注释行 + 正则命中。
        hits = [ln for ln in fake_lines
                if not ln.strip().startswith("#") and pattern.search(ln)]
        self.assertEqual(len(hits), 1,
                         "检测器失效：应只抓到真实 import 行，不抓注释/字符串")
        self.assertIn("SettingsDialog", hits[0])
