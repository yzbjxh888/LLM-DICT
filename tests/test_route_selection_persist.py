"""Web 设置页「模板选中态被 refresh 冲掉」回归（2026-12-09）。

症状：新建模板/类别后，页面 refresh 用 feed 重绘，route_combo 恒为
「请选择模板」占位，selectedItem.route 为空，字段按钮被守卫挡回，
用户看到「字段调节不生效」。

根因三段：
1. build_settings_payload 不下发 route_combo 的当前选中值（_value 恒空）；
2. _commit_settings_data 无条件清空 settings_draft，抹掉前端 emitChange
   写入的 __selected_item_id；
3. qtFeed 重绘 DOM 后不恢复 selectedItem.route / 字段卡。

修复：后端下发 selected_route、提交时保留选中 id、前端重绘后恢复。
本文件固化后端两段的契约；前端 JS 逻辑以源码断言固化。
"""
from __future__ import annotations

import copy
import json
import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from clipllm02.settings import load_defaults  # noqa: E402
from clipllm02.studio.web.settings_io import (  # noqa: E402
    build_settings_payload,
)

ROOT = Path(__file__).resolve().parents[1]
HTML = ROOT / "src" / "clipllm02" / "studio" / "web" / "pages" / "settings.html"


def _combo_control(payload: dict) -> dict:
    for page in payload["pages"]:
        for control in page["controls"]:
            if control["name"] == "route_combo":
                return control
    raise AssertionError("payload 里没有 route_combo 控件")


def test_payload_selected_route_becomes_combo_value():
    """显式传入 selected_route 时，route_combo 的 value 应为该 id。"""
    payload = build_settings_payload(load_defaults(), selected_route="拉丁语")
    assert _combo_control(payload)["value"] == "拉丁语"


def test_payload_default_selected_route_stays_empty():
    """不传 selected_route 时保持空占位，向后兼容既有调用。"""
    payload = build_settings_payload(load_defaults())
    assert _combo_control(payload)["value"] == ""


def test_payload_selected_route_present_in_options():
    """传入的选中 id 应在下拉选项中（新建类别后它已在 routes 里）。"""
    settings = load_defaults()
    data = copy.deepcopy(settings.data)
    data["routes"]["拉丁语"] = {
        "id": "拉丁语", "label": "拉丁语", "enabled": True,
        "query_type": "free", "kind": "route", "prompt": "",
        "sections": {}, "fields": [],
        "derived_template_source": "decision_model",
    }
    from clipllm02.studio.web.settings_io import settings_from_data
    payload = build_settings_payload(settings_from_data(data),
                                     selected_route="拉丁语")
    combo = _combo_control(payload)
    assert combo["value"] == "拉丁语"
    assert any(o["value"] == "拉丁语" for o in combo["options"])


def test_selected_item_id_prefers_template_page():
    """draft 同时有多页 __selected_item_id 时，字段操作须取提示词模板页。"""
    from clipllm02.desktop.gateway import Gateway, GatewayConfig
    from clipllm02.studio.web.chain import WebChain

    chain = WebChain(gateway=Gateway(GatewayConfig()))
    chain.settings_draft = {
        ("查询方式", "__selected_item_id"): "custom.chart",
        ("提示词模板", "__selected_item_id"): "中文词语",
    }
    assert chain._selected_item_id() == "中文词语"


def test_commit_keeps_selected_item_id():
    """提交后 settings_draft 仍保留 __selected_item_id，供刷新回填 combo。"""
    from clipllm02.desktop.gateway import Gateway, GatewayConfig
    from clipllm02.studio.web import settings_actions
    from clipllm02.studio.web.chain import WebChain

    saved = {}
    original = settings_actions.save_config

    def _no_disk(data):
        saved["data"] = copy.deepcopy(data)

    settings_actions.save_config = _no_disk
    try:
        chain = WebChain(gateway=Gateway(GatewayConfig()))
        chain.settings_draft = {("提示词模板", "__selected_item_id"): "拉丁语"}
        before = copy.deepcopy(chain.settings.data)
        new_data = copy.deepcopy(before)
        new_data["routes"]["拉丁语"] = {
            "id": "拉丁语", "label": "拉丁语", "enabled": True,
            "query_type": "free", "kind": "route", "prompt": "",
            "sections": {}, "fields": [],
            "derived_template_source": "decision_model",
        }
        chain._commit_settings_data(new_data, "add:category")
        assert chain._selected_item_id() == "拉丁语", chain.settings_draft
    finally:
        settings_actions.save_config = original


def test_qtfeed_restores_selected_route():
    """qtFeed 重绘后需用 combo.value 恢复 selectedItem.route 与字段卡。"""
    html = HTML.read_text(encoding="utf-8")
    assert "function onRouteSelected(routeId)" in html
    # 重绘尾部需从下拉框当前值补一次选中态
    assert "route_combo" in html
    restore = [
        ln for ln in html.splitlines()
        if "onRouteSelected" in ln and "combo" in ln and "value" in ln
    ]
    assert restore, "qtFeed 未从 combo 当前值恢复选中态"


def test_field_modal_factory_adds_open_class():
    """fieldModal 工厂必须给弹窗加 open 类，否则 display:none 用户看不到。

    UI 原型落地后签名扩展为 fieldModal(title, anchor)（支持就地展开），
    open 类改为构造时直接写进 className —— 断言适配新实现，语义不变。
    """
    html = HTML.read_text(encoding="utf-8")
    # 取 fieldModal 到 closeFieldModal 之间的源码（工厂函数体区间）
    start = html.find("function fieldModal(")
    assert start >= 0, "未找到 fieldModal 工厂"
    factory = html[start:].split("function closeFieldModal", 1)[0]
    assert (
        "classList.add('open')" in factory
        or "field-modal open" in factory
    ), factory


if __name__ == "__main__":
    pytest.main([__file__])
