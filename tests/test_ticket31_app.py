"""票31 Gate 4：三入口可选 + 失败在屏幕上显示原因（不是静默回退）。"""
from __future__ import annotations

import json
import os
from pathlib import Path

import pytest
from PySide6.QtWidgets import QApplication

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parents[1]
from clipllm02.studio.fixed_render import (  # noqa: E402
    handle_fixed_result, mark_selection,
)


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


def test_bridge_exposes_fixed_template_selection(qapp):
    from clipllm02.studio.web.bridge import PageBridge
    bridge = PageBridge()
    seen = []
    bridge.fixedTemplateSelected.connect(seen.append)
    bridge.selectFixedTemplate("render.static")
    assert seen == ["render.static"]


def test_detect_and_result_pages_expose_fixed_template_selector_buttons():
    for page in ("detect.html", "result.html"):
        text = (ROOT / "src/clipllm02/studio/web/pages" / page).read_text(
            encoding="utf-8")
        assert 'data-fixed-template="render.static"' in text, page
        assert 'data-fixed-template="render.interactive"' in text, page
        assert "selectFixedTemplate" in text, page


def test_mark_selection_from_all_three_entries_sets_one_tab_field():
    class Tab:
        pass

    for entry, kwargs in (
        ("text", {"template_id": "render.static"}),
        ("image_direct", {"template_id": "render.interactive"}),
        ("image_followup", {"followup_route": "render.interactive"}),
    ):
        tab = Tab()
        template = mark_selection(tab, entry, **kwargs)
        assert getattr(tab, "fixed_template_id", "") == template.template_id


def test_bad_fixed_format_is_shown_on_screen_without_fallback():
    class Tab:
        def __init__(self):
            self.shown = []

        def show_result(self, html_text, *, title="", error=""):
            self.shown.append((html_text, title, error))

    class NeverRender:
        def render(self, *a, **k):
            raise AssertionError("坏格式不得交库渲染")

    tab = Tab()
    raw = json.dumps({"query_type": "render.interactive",
                      "code": "<div id='plotly-div'>没有库调用</div>"},
                     ensure_ascii=False)
    out = handle_fixed_result(tab, "render.interactive", raw,
                              viewer=NeverRender())
    assert out["ok"] is False and out["stage"] == "validate"
    assert len(tab.shown) == 1
    html_text, title, error = tab.shown[0]
    assert "固定出图模板" in html_text
    assert "Plotly.newPlot(" in html_text
    assert "固定出图模板" in title
    assert error == out["error"]
