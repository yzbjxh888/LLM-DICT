"""设置页：固定出图模板只读区在表现层隐藏，数据层（readonly_visible）保留。

用户 2026-12-10 要求该卡片在所有标签下都不显示。三处现有测试仍按
“section 存在且只读”校验，故只改表现层，不删节点、不改 data-*、不动 spec。
"""
import json
import os
import sys
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(_ROOT / "src"))

from PySide6.QtCore import QEventLoop, QFile, QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

_APP = QApplication.instance() or QApplication([])

from clipllm02.settings import load_defaults  # noqa: E402
from clipllm02.studio.web.host import WebShell  # noqa: E402
from clipllm02.studio.web.settings_io import build_settings_payload  # noqa: E402
import clipllm02.studio.web.resources_rc  # noqa: E402,F401

_CSS_PATH = _ROOT / "src/clipllm02/studio/web/pages/all-styles.css"
_HIDE_RULE = 'body[data-page="settings"] #fixed-render-templates { display: none; }'


class TestFixedTemplatesHidden(unittest.TestCase):
    def test_css_hides_section_and_drops_old_visible_rules(self):
        css = _CSS_PATH.read_text(encoding="utf-8")
        self.assertIn(_HIDE_RULE, css)
        self.assertNotIn("grid-area: templates", css)

    def test_css_qrc_byte_identical(self):
        f = QFile(":/pages/all-styles.css")
        self.assertTrue(f.open(QFile.ReadOnly), "qrc 里没有 all-styles.css")
        data = bytes(f.readAll()).decode("utf-8")
        f.close()
        self.assertEqual(data, _CSS_PATH.read_text(encoding="utf-8"))
        self.assertIn(_HIDE_RULE, data)

    def test_dom_section_hidden_but_data_layer_intact(self):
        shell = WebShell()
        shell.resize(900, 700)
        shell.show()
        try:
            shell.set_page("settings")
            shell.feed(build_settings_payload(load_defaults()))
            loop = QEventLoop()
            QTimer.singleShot(80, loop.quit)
            loop.exec()
            raw = shell.js(
                "JSON.stringify((function(){"
                "var s=document.getElementById('fixed-render-templates');"
                "return {exists:!!s,"
                "display:getComputedStyle(s).display,"
                "rectH:s.getBoundingClientRect().height,"
                "editable:s.dataset.editable||'0',"
                "readonly:s.dataset.readonly||'0',"
                "title:(s.querySelector('h2')||{}).textContent||''"
                "};})())")
            dom = json.loads(raw)
            self.assertTrue(dom["exists"], "section 节点必须仍在 DOM")
            self.assertEqual(dom["display"], "none", "表现层必须隐藏")
            self.assertEqual(dom["rectH"], 0, "隐藏后不得留下网格空洞")
            self.assertEqual(dom["editable"], "0", "只读属性保留")
            self.assertEqual(dom["readonly"], "1", "只读标记保留")
            self.assertIn("固定出图模板", dom["title"])
        finally:
            shell.hide()


if __name__ == "__main__":
    unittest.main()
