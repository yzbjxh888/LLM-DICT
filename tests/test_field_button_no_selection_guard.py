"""Web 设置页字段按钮的未选中守卫回归（2026-12-09）。

症状：新建模板/类别后，字段卡下拉框停在「请选择模板」占位项，
selectedItem.route 为空；点「使用现有字段 / 新建字段」被守卫直接挡回，
用户看到"字段调节不生效"。修复：守卫先从下拉框当前值补一次选中，
仍为空才给出明确的引导文案。

这是纯 HTML/JS 逻辑，项目没有 Qt WebEngine 的 JS 单测框架，
故以源码断言固化关键片段，防止后续改动把守卫改回去。
"""
from pathlib import Path

import pytest

SETTINGS_HTML = (Path(__file__).resolve().parents[1]
                 / "src/clipllm02/studio/web/pages/settings.html")


@pytest.fixture(scope="module")
def html() -> str:
    return SETTINGS_HTML.read_text(encoding="utf-8")


def test_field_button_guard_falls_back_to_combo(html):
    # 守卫必须先尝试 selectedItem.route，再回退到下拉框当前值
    assert "var ridField = selectedItem.route || '';" in html
    assert 'select[data-name="route_combo"]' in html
    assert "onRouteSelected(combo.value); ridField = combo.value;" in html


def test_field_button_guard_has_explicit_guidance(html):
    # 仍无选中时给出可操作的引导（指向「请选择模板」下拉框），
    # 不再是一句笼统的"请先选中要编辑的模板"
    assert "请先在上方" in html
    assert "下拉框选中一个模板" in html
