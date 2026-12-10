"""设置页 HTML 真控件 + settings_io 类型感知落盘的针对性测试。

本文件只读 HTML 源文件、内存里的草稿与配置；不写用户配置、不联网。
"""
from __future__ import annotations

import copy
import json
import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from clipllm02.settings import load_defaults  # noqa: E402
from clipllm02.studio.web.settings_controls import (  # noqa: E402
    CONTROL_SPEC,
)
from clipllm02.studio.web.settings_io import (  # noqa: E402
    CONTROL_TO_CONFIG,
    apply_draft,
    build_settings_payload,
    validate_draft,
)

ROOT = Path(__file__).resolve().parents[1]
HTML = ROOT / "src" / "clipllm02" / "studio" / "web" / "pages" / "settings.html"
SPEC_NAMES = {name for _page, name, _kind, _label in CONTROL_SPEC}


def _defaults():
    return copy.deepcopy(load_defaults().data)


def test_control_to_config_covers_all_keyed_controls():
    keyed = {
        "font_spin", "dark_check", "library_check", "library_dir_edit",
        "main_model_api_url", "main_model_key", "main_model_name",
        "decision_model_api_url", "decision_model_key", "decision_model_name",
        "short_source_local", "short_source_decision", "vision_enabled_check",
        "image_default_combo", "popup_max_mb_spin", "max_tokens_spin",
        "other_max_spin", "persistent_check", "new_tab_check",
        "auto_hide_check", "dup_spin", "route_label_edit", "intent_enabled",
        "intent_label_edit", "intent_hint_edit", "intent_route_combo",
        "intent_template_combo", "intent_render_combo", "intent_order_spin",
        "intent_includes_edit",
        "intent_format_combo", "intent_prompt", "intent_followup_combo",
        "other_label_edit", "other_hint_edit", "other_prompt_edit",
    }
    keyed |= {f"hotkey_edits['{k}']" for k in (
        "dismiss", "back_to_detect", "new_tab", "close_tab", "switch_tab",
        "open_input", "settings", "vision", "requery", "search")}
    assert keyed <= set(CONTROL_TO_CONFIG)
    assert keyed <= SPEC_NAMES
    # 只读说明 / 按钮 / 容器不得写进配置
    assert "hint" not in CONTROL_TO_CONFIG
    assert "add_category_button" not in CONTROL_TO_CONFIG
    assert "category_cards" not in CONTROL_TO_CONFIG


def test_payload_carries_kind_specific_metadata():
    payload = build_settings_payload(load_defaults())
    assert len(payload["pages"]) == 9
    controls = [c for p in payload["pages"] for c in p["controls"]]
    assert len(controls) == 101
    by_name = {c["name"]: c for c in controls}

    assert by_name["font_spin"]["min"] == 9
    assert by_name["font_spin"]["max"] == 28
    assert by_name["max_tokens_spin"]["min"] == 256
    combos = [c for c in controls if c["kind"] == "QComboBox"]
    assert combos
    for combo in combos:
        assert combo["options"], combo["name"]
        assert all({"value", "label"} <= set(o) for o in combo["options"])
    assert by_name["short_source_local"]["radio_value"] == "local_classifier"
    assert by_name["short_source_decision"]["radio_value"] == "decision_model"
    assert any(o["value"] for o in by_name["image_default_combo"]["options"])
    containers = payload["containers"]
    assert containers["other_views"], "其他视角条目必须可交互"
    assert containers["search_providers"], "搜索源条目必须可交互"


def test_apply_draft_converts_bool_int_nested_and_hotkeys():
    data = _defaults()
    draft = {
        ("外观", "font_spin"): "22",
        ("外观", "dark_check"): "TRUE",
        ("知识库", "library_check"): "false",
        ("知识库", "library_dir_edit"): "/tmp/笔记",
        ("模型与图片", "popup_max_mb_spin"): "0",
        ("模型与图片", "max_tokens_spin"): "4096",
        ("模型与图片", "main_model_key"): "local-secret",
        ("模型与图片", "decision_model_name"): "decision-x",
        ("模型与图片", "short_source_local"): "true",
        ("行为", "hotkey_edits['settings']"): "Ctrl+K",
        ("行为", "dup_spin"): "7",
        ("其他视角", "other_max_spin"): "3",
        ("提示词模板", "add_route_button"): "ignored",
    }
    assert validate_draft(data, draft) == []
    out = apply_draft(data, draft)
    assert out["desktop_font_size"] == 22
    assert out["desktop_dark_theme"] is True
    assert out["desktop_library_enabled"] is False
    assert out["desktop_library_dir"] == "/tmp/笔记"
    assert out["image"]["clipboard_popup_max_mb"] == 0
    assert out["desktop_max_tokens"] == 4096
    assert out["main_model_config"]["main_model_key"] == "local-secret"
    assert out["decision_model_config"]["main_model_name"] == "decision-x"
    assert out["short_classifier_source"] == "local_classifier"
    assert out["local_classifier_enabled"] is True
    assert out["decision_model_enabled"] is False
    assert out["hotkeys"]["settings"] == "Ctrl+K"
    assert out["desktop_dup_ttl"] == 7
    assert out["other_views"]["max_items"] == 3
    assert "add_route_button" not in out
    # 入参不被改动
    assert data["desktop_font_size"] == 14
    assert data["image"]["clipboard_popup_max_mb"] != 0


def test_apply_draft_selected_intent_fields_and_includes():
    data = _defaults()
    draft = {
        ("查询方式", "__selected_item_id"): "en.legacy",
        ("查询方式", "intent_label_edit"): "改过的名字",
        ("查询方式", "intent_enabled"): "false",
        ("查询方式", "intent_order_spin"): "42",
        ("查询方式", "intent_includes_edit"): "英语单词:phonetic|examples, 通用解析:key_points",
        ("查询方式", "intent_format_combo"): "table",
        ("查询方式", "intent_prompt"): "自定义提示词",
        ("查询方式", "intent_followup_combo"): "auto",
    }
    out = apply_draft(data, draft)
    intent = next(i for i in out["intents"] if i["id"] == "en.legacy")
    assert intent["label"] == "改过的名字"
    assert intent["enabled"] is False
    assert intent["order"] == 42
    assert intent["includes"] == [
        {"route_id": "英语单词", "sections": ["phonetic", "examples"],
         "as": "补充片段"},
        {"route_id": "通用解析", "sections": ["key_points"], "as": "补充片段"},
    ]
    assert intent["default_format"] == "table"
    assert "table" in intent["supported_formats"]
    assert intent["prompt_override"] == "自定义提示词"
    assert intent["followup_route"] == "auto"
    assert "__selected_item_id" not in json.dumps(out)


def test_validate_draft_rejects_out_of_range_numbers():
    cases = [
        ("外观", "font_spin", "999"),
        ("模型与图片", "max_tokens_spin", "10"),
        ("模型与图片", "popup_max_mb_spin", "99"),
        ("其他视角", "other_max_spin", "99"),
        ("查询方式", "intent_order_spin", "0"),
        ("行为", "dup_spin", "-1"),
        ("外观", "font_spin", "abc"),
    ]
    for page, name, value in cases:
        errors = validate_draft(_defaults(), {(page, name): value})
        assert errors, (page, name, value)
        assert errors[0]["page"] == page
        assert errors[0]["name"] == name


def test_validate_draft_detects_hotkey_conflict():
    draft = {
        ("行为", "hotkey_edits['settings']"): "F3",
        ("行为", "hotkey_edits['vision']"): "F3",
    }
    errors = validate_draft(_defaults(), draft)
    assert errors and "重复" in errors[0]["message"]


def test_html_renders_real_controls_and_drops_demo_buttons():
    text = HTML.read_text(encoding="utf-8")
    assert 'data-page="settings"' in text
    assert 'data-marker="settings-page-ready"' in text
    assert 'qrc:///qtwebchannel/qwebchannel.js' in text
    assert "dataset.handshake = 'host-ready'" in text
    assert "bridge.hostReady('settings')" in text
    assert "document.body.dataset.fed = '1'" in text
    for kind in ("QSpinBox", "QComboBox", "QPlainTextEdit", "QCheckBox",
                 "QRadioButton", "QLabel", "QPushButton", "QKeySequenceEdit"):
        assert "spec.kind === '%s'" % kind in text, kind
    assert "el.type = 'number'" in text
    assert "el.type = 'checkbox'" in text
    assert "document.createElement('select')" in text
    assert "document.createElement('textarea')" in text
    assert "el.dataset.name = spec.name" in text
    assert "el.dataset.page = page" in text
    assert "el.dataset.kind = spec.kind" in text
    assert "b.changeSetting(page, name, value)" in text
    assert "emitChange(page, spec.name, changed)" in text
    # 票 45：intent_followup_combo / followup_route 是真实配置控件回填，
    # 不是演示残留；只禁独立的演示按钮/提交串。
    for demo in ("submit-intent", "send-config",
                 "submitIntent('settings-intent')", "submitFollowup"):
        assert demo not in text, demo
    for slot in ("addSettingItem", "removeSettingItem",
                 "requestSettingsRefresh", "triggerSettingAction"):
        assert "callSlot('%s'" % slot in text, slot
    assert "callSlot('updateSettingItem'" in text  # 条目编辑由 HTML 直接发信号


def test_dom_real_control_types(tmp_path):
    """直接在本地 HTML 上跑一次 qtFeed，验证渲染出的 DOM 形态。"""
    from PySide6.QtCore import QEventLoop, QTimer, QUrl
    from PySide6.QtWebEngineWidgets import QWebEngineView
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    view = QWebEngineView()
    loop = QEventLoop()

    def done(_ok):
        loop.quit()

    view.loadFinished.connect(done)
    view.load(QUrl.fromLocalFile(str(HTML)))
    QTimer.singleShot(10000, loop.quit)
    loop.exec()
    payload = build_settings_payload(load_defaults())
    expr = "window.qtFeed(%s); JSON.stringify((function(){return {" \
           "controls:document.querySelectorAll('[data-name]').length," \
           "filled:Array.from(document.querySelectorAll('[data-name]')).filter(" \
           "function(e){return e.dataset.filled==='1';}).length," \
           "number:document.querySelectorAll('input[type=number]').length," \
           "checkbox:document.querySelectorAll('input[type=checkbox]').length," \
           "select:document.querySelectorAll('select').length," \
           "textarea:document.querySelectorAll('textarea').length," \
           "button:document.querySelectorAll('.settings-page button').length," \
           "cats:document.querySelectorAll('#category-cards .card').length," \
           "rules:document.querySelectorAll('#rule-cards .card').length," \
           "tree:document.querySelectorAll('#query-tree .tree-item').length," \
           "fed:document.body.dataset.fed||''" \
           "};})())" % json.dumps(payload, ensure_ascii=False)
    box = {}

    def got(value):
        box["value"] = value
        loop.quit()

    view.page().runJavaScript(expr, got)
    QTimer.singleShot(10000, loop.quit)
    loop.exec()
    dom = json.loads(box["value"])
    assert dom["controls"] == 101
    assert dom["filled"] == 101
    assert dom["fed"] == "1"
    for key in ("number", "checkbox", "select", "textarea", "button"):
        assert dom[key] > 0, (key, dom)
    assert dom["cats"] > 0 and dom["rules"] > 0 and dom["tree"] > 0
    view.close()
    del app


# --- Task 6：设置页下发背景与变体数据 ---------------------------------------

def test_factory_field_library_descriptors_from_background():
    """从 freeform_template.fields 取完整描述符，按 name 索引；不改原函数。"""
    from clipllm02.studio.field_library import factory_field_library_descriptors
    data = _defaults()
    descs = factory_field_library_descriptors(data)
    assert isinstance(descs, dict)
    assert len(descs) >= 50
    # 每条是真描述符（有 name/type），来自背景，不是字段库的 {id,label,sources}
    sample = next(iter(descs.values()))
    assert {"name", "type"} <= set(sample)
    assert "sources" not in sample
    assert all(f.get("name") in descs for f in data["freeform_template"]["fields"])


def test_payload_carries_mother_fields_variants_effective_template():
    """payload 下发 mother_fields / variants / effective_template 三样。"""
    from clipllm02.studio.config import settings_from_data
    data = _defaults()
    payload = build_settings_payload(settings_from_data(data))
    # 母模板：全量描述符，按 name 索引
    mf = payload["mother_fields"]
    assert isinstance(mf, dict) and len(mf) >= 50
    assert all({"name", "type"} <= set(d) for d in mf.values())
    # variants：全部作用域键（出厂为空 dict）
    assert isinstance(payload["variants"], dict)
    # effective_template：默认作用域解析结果，四要素齐全
    eff = payload["effective_template"]
    assert {"prompt", "fields", "sections", "json_schema"} <= set(eff)
    assert len(eff["fields"]) == len(data["freeform_template"]["default_fields"])
    assert eff["json_schema"]["type"] == "object"


def test_payload_effective_template_reflects_variant_override():
    """variant 覆盖写作要求与启用字段表时，effective_template 跟着变。"""
    from clipllm02.template_pack import set_template_pack, resolve_effective_template
    from clipllm02.studio.config import settings_from_data
    data = _defaults()
    data = set_template_pack(
        data, "query_method:en.legacy",
        fields=["title", "answer"],
        sections={"answer": "覆盖后的写作要求"},
    )
    payload = build_settings_payload(settings_from_data(data))
    eff = payload["effective_template"]
    # 默认作用域仍读 default_fields，不受别的 variant 影响
    assert len(eff["fields"]) == len(data["freeform_template"]["default_fields"])
    # variants 下发了全部作用域键
    assert "query_method:en.legacy" in payload["variants"]
    # 直接解析该作用域确认覆盖生效（payload 的 effective 是默认作用域）
    eff2 = resolve_effective_template(data, "query_method:en.legacy")
    assert [f["name"] for f in eff2["fields"]] == ["title", "answer"]
    assert eff2["sections"]["answer"] == "覆盖后的写作要求"

