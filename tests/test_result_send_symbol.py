# -*- coding: utf-8 -*-
"""结果页追问按钮可见文字=纯符号；静态预览与运行时一致。"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = ROOT / "src/clipllm02/studio/web/pages/result.html"
PREVIEW = Path("/home/zhang/Vault/UI设计素材-交付")


class ResultSendButtonContract(unittest.TestCase):
    def _visible_text(self, html: str, btn_id: str) -> str:
        """取按钮 >文字< 之间的可见文本，忽略 title= 等属性里的提示。"""
        i = html.find('id="%s"' % btn_id)
        self.assertGreaterEqual(i, 0, "缺少 " + btn_id)
        gt = html.find('>', i)
        lt = html.find('</button>', gt)
        return html[gt + 1:lt].strip()

    def test_runtime_send_is_symbol_only(self):
        txt = self._visible_text(RUNTIME.read_text(encoding="utf-8"), "followup-send")
        self.assertIn("➤", txt)
        self.assertNotIn("发送", txt, "运行时追问按钮可见文字不应有汉字")

    def test_runtime_custom_is_symbol_only(self):
        from pathlib import Path as P
        detect = ROOT / "src/clipllm02/studio/web/pages/detect.html"
        txt = self._visible_text(detect.read_text(encoding="utf-8"), "send-custom")
        self.assertIn("➤", txt)
        self.assertNotIn("发送", txt)

    def test_runtime_has_no_result_title(self):
        self.assertNotIn("<h1>结果页</h1>", RUNTIME.read_text(encoding="utf-8"))

    @unittest.skipUnless(PREVIEW.exists(), "静态预览目录不存在")
    def test_preview_send_is_symbol_only(self):
        for name in ("result.html", "结果页-预览.html"):
            p = PREVIEW / name
            if not p.exists():
                continue
            txt = self._visible_text(p.read_text(encoding="utf-8"), "followup-send")
            self.assertIn("➤", txt, name)
            self.assertNotIn("发送", txt, name + " 按钮可见文字不应有汉字")


if __name__ == "__main__":
    unittest.main()
