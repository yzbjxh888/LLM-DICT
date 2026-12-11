"""防复发门禁：编译资源(qrc)必须与磁盘源文件逐字节一致。

改完 HTML/CSS 若忘记重编 resources_rc.py，界面仍是旧版，而只测 marker 存在
的测试全绿发现不了。本测试遍历所有页面资源逐一比对，失败信息里给出重编命令。

重编（项目根执行；.venv/bin 脚本 shebang 指向旧目录，需用解释器直接调用）：
  .venv/bin/python .venv/bin/pyside6-rcc src/clipllm02/studio/web/resources.qrc \
      -o src/clipllm02/studio/web/resources_rc.py
"""
from __future__ import annotations

import os
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QFile  # noqa: E402
from clipllm02.studio.web import resources_rc  # noqa: F401,E402
from clipllm02.studio.web.host import PAGE_URLS  # noqa: E402

PAGES_DIR = Path(__file__).resolve().parents[1] / "src/clipllm02/studio/web/pages"
RCC_CMD = (".venv/bin/python .venv/bin/pyside6-rcc "
           "src/clipllm02/studio/web/resources.qrc "
           "-o src/clipllm02/studio/web/resources_rc.py")


def qrc_text(url: str) -> str:
    handle = QFile(url.replace("qrc:/", ":", 1))
    if not handle.open(QFile.OpenModeFlag.ReadOnly):
        raise AssertionError(f"qrc 资源打不开：{url}")
    return bytes(handle.readAll()).decode("utf-8")


# 页面 + 共享 CSS/JS：全部是 qrc 里会被真正加载的资源。
RESOURCES = list(PAGE_URLS.values()) + [
    "qrc:/pages/all-styles.css",
    "qrc:/pages/tabstrip.js",
]


class TestQrcMatchesSource(unittest.TestCase):
    def test_all_page_resources_byte_identical_to_source(self):
        for url in RESOURCES:
            with self.subTest(resource=url):
                source = PAGES_DIR / url.rsplit("/", 1)[-1]
                expected = source.read_text(encoding="utf-8")
                actual = qrc_text(url)
                self.assertEqual(
                    actual, expected,
                    f"{url} 与源文件不一致——重编：{RCC_CMD}",
                )


if __name__ == "__main__":
    unittest.main()
