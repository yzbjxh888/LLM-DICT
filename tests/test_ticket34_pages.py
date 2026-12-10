"""Ticket 34 gates: detect.html / result.html 真页面层（qrc 里的字节）。

RED 阶段失败原因：页面仍是票 30 的 probe stub（只有 qt-data 一行），
不显示原文、三区、两套路由内容。用 QFile 读 qrc，证明编译后的资源同步。
"""
from __future__ import annotations

import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QFile  # noqa: E402
from clipllm02.studio.web import resources_rc  # noqa: F401,E402
from clipllm02.studio.web.host import DOM_MARKERS, PAGE_URLS  # noqa: E402


def qrc_text(url: str) -> str:
    handle = QFile(url.replace("qrc:/", ":", 1))
    if not handle.open(QFile.OpenModeFlag.ReadOnly):
        raise AssertionError(f"qrc 资源打不开：{url}")
    return bytes(handle.readAll()).decode("utf-8")


class TestDetectPageRealtime(unittest.TestCase):
    def test_detect_page_renders_original_text_and_three_zones(self):
        html = qrc_text(PAGE_URLS["detect"])
        self.assertIn(DOM_MARKERS["detect"], html)
        for token in ("raw_text", "input_kind", "query_methods",
                      "other_angles", "custom_input", "推荐", "其他角度"):
            self.assertIn(token, html)

    def test_detect_page_has_no_probe_placeholder(self):
        html = qrc_text(PAGE_URLS["detect"])
        self.assertNotIn("probe", html)
        self.assertNotIn("等待 Qt 喂数据", html)

    def test_fixed_template_buttons_call_bridge(self):
        html = qrc_text(PAGE_URLS["detect"])
        self.assertIn("submitIntent", html)
        self.assertIn("selectFixedTemplate", html)
        # 票 40：按钮统一走 hostReady 门面，逐字钉住每个模板按钮的真实回传。
        self.assertIn(
            "window.callHost(function(b){ b.selectFixedTemplate('render.static'); })", html)
        self.assertIn(
            "window.callHost(function(b){ b.selectFixedTemplate('render.interactive'); })", html)


class TestResultPageFields(unittest.TestCase):
    def test_result_page_renders_field_sections_and_charts(self):
        html = qrc_text(PAGE_URLS["result"])
        self.assertIn(DOM_MARKERS["result"], html)
        for token in ("fields", "object", "render_html", "code",
                      "result-fields", "render-host", "fixed-render"):
            self.assertIn(token, html)

    def test_result_page_has_no_probe_placeholder(self):
        html = qrc_text(PAGE_URLS["result"])
        self.assertNotIn("probe", html)
        self.assertNotIn("等待 Qt 喂数据", html)


if __name__ == "__main__":
    unittest.main()
