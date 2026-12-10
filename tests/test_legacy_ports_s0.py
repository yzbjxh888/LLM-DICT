"""S0 剥离地基：QueryTab 的票据校验抽成零 Qt 依赖纯函数。

改前 RED：legacy_ports 模块不存在；改后 GREEN：纯函数覆盖 generation /
envelope / 老载荷兼容三道票据，且 app.py 的真实 _on_vision_done 调用它。
"""
import unittest

from clipllm02.studio.legacy_ports import vision_ticket_allowed


def payload(*, generation=None, envelope="", with_ticket_fields=True):
    p = [None, None, "image.ocr", "OCR", "auto", "prompt"]
    if with_ticket_fields:
        p += [generation, envelope]
    return tuple(p)


class TestVisionTicketPort(unittest.TestCase):
    def test_matching_generation_and_envelope_allowed(self):
        self.assertEqual(
            vision_ticket_allowed(payload(generation=7, envelope="env-1"), 7, "env-1"),
            (True, ""),
        )

    def test_stale_generation_dropped(self):
        self.assertEqual(
            vision_ticket_allowed(payload(generation=6, envelope="env-1"), 7, "env-1"),
            (False, "stale-vision"),
        )

    def test_stale_envelope_dropped(self):
        self.assertEqual(
            vision_ticket_allowed(payload(generation=7, envelope="old"), 7, "env-1"),
            (False, "stale-vision-envelope"),
        )

    def test_missing_tab_envelope_dropped_when_payload_has_one(self):
        self.assertEqual(
            vision_ticket_allowed(payload(generation=7, envelope="env-1"), 7, None),
            (False, "stale-vision-envelope"),
        )

    def test_old_payload_without_ticket_fields_allowed(self):
        self.assertEqual(
            vision_ticket_allowed(payload(with_ticket_fields=False), 7, None),
            (True, ""),
        )

    def test_null_generation_means_no_check(self):
        self.assertEqual(
            vision_ticket_allowed(payload(generation=None, envelope=""), 7, None),
            (True, ""),
        )


class TestAppUsesPort(unittest.TestCase):
    def test_source_calls_port_not_inline_ticket_logic(self):
        from pathlib import Path
        import clipllm02.studio.app as app_mod
        src = Path(app_mod.__file__).read_text(encoding="utf-8")
        self.assertIn("vision_ticket_allowed(", src)
        # 内联票据比较必须从 _on_vision_done 消失（抽走而非并存两套）。
        start = src.index("def _on_vision_done")
        end = src.find("\n    def ", start + 10)
        if end == -1:
            end = len(src)
        body = src[start:end]
        self.assertNotIn("!= tab.request_generation", body)
        self.assertNotIn("!= tab.env.envelope_id", body)


if __name__ == "__main__":
    unittest.main()
