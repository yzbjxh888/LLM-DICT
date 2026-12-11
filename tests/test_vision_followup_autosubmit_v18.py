"""两项规格守卫（原 ticket 34 v18）：auto_submit 由每条方式的 followup_route 决定。

2026-12-11 规格收敛：下拉从三项变两项，"auto 自动判类"废弃，image.ocr
出厂默认指定 LaTeX 公式模板。行为契约（hand-derived）：
  concrete template -> auto_submit=True（钉住该模板）
  followup ""       -> auto_submit=False（出初判让用户选 / 直接呈现）
  老载荷无 followup 字段 + image.ocr -> 兼容默认 LaTeX 公式模板

No Qt window, no network, no real config: lightweight stand-ins drive the real
StudioApp._on_vision_done method and capture process_text kwargs.
"""
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock

from clipllm02 import load_defaults
from clipllm02.studio.app import StudioApp

OCR_TEXT = r"\(E = mc^2\)"


def drive(followup, *, intent_id="image.ocr", include_followup=True,
          settings=None):
    """Run the real _on_vision_done and return the kwargs it gave process_text."""
    app = MagicMock()
    app.settings = settings if settings is not None else load_defaults()
    seen = {}
    app.process_text = lambda text, **kw: seen.update(kw, text=text)
    tab = MagicMock()
    tab.request_generation = 0
    payload = [tab, SimpleNamespace(ok=True, text=OCR_TEXT),
               intent_id, "提取图片中的文字"]
    if include_followup:
        payload.append(followup)
    StudioApp._on_vision_done(app, tuple(payload))
    return seen


class TestAutoSubmitByFollowup(unittest.TestCase):
    def test_concrete_template_submits_and_pins_route(self):
        seen = drive("LaTeX 公式")
        self.assertTrue(seen.get("auto_submit"), seen)
        self.assertEqual(seen.get("force_route"), "LaTeX 公式", seen)
        self.assertEqual(seen.get("source"), "vision", seen)
        self.assertTrue(seen.get("force_dedup_bypass"), seen)

    def test_empty_followup_waits_for_user_choice(self):
        # 直接呈现：process_text never called: no second request
        seen = drive("", intent_id="image.explain")
        self.assertFalse(seen.get("auto_submit"), seen)
        self.assertFalse(seen, seen)

    def test_legacy_payload_defaults_to_latex_template_and_submits(self):
        # 老载荷没有 followup 字段：image.ocr 兼容默认改为 LaTeX 公式模板。
        seen = drive(None, include_followup=False)
        self.assertTrue(seen.get("auto_submit"), seen)
        self.assertEqual(seen.get("force_route"), "LaTeX 公式", seen)


if __name__ == "__main__":
    unittest.main()
