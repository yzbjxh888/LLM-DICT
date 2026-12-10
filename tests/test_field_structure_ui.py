# -*- coding: utf-8 -*-
"""票 47 阶段 B：字段三要素落地——字段名 / 写作要求 / 数据类型结构。

①【】里的字段名、②写作要求已可编辑；③ type（text/list/object/code/html，
object 可挂 children）此前存于数据但设置页不可选、呈现侧不认。本闸门锁住：
- B1: build_settings_payload 下发完整 FieldDescriptor（field_specs）；
- B2: cards.edit_field_structure 单一事实源 + update_item 的 field 分支；
- B3: qrc 真页面每张字段卡有 data-field-type 下拉，object 卡有子字段编辑区。

不写用户配置、不联网、不读 Key。
"""
from __future__ import annotations

import copy
import json
import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from clipllm02 import load_defaults  # noqa: E402
from clipllm02.field_descriptor import FIELD_TYPES, field_names  # noqa: E402
from clipllm02.studio.web.settings_io import build_settings_payload  # noqa: E402
from clipllm02.studio.web.settings_actions import update_item  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def _zhongwenyi_pack(data):
    return data["routes"]["中文词语"]


# ---------- B1: field_specs 下发 ----------

def test_payload_exposes_full_field_specs():
    payload = build_settings_payload(load_defaults())
    pack = next((r for r in payload["routes"] if r["id"] == "中文词语"), None)
    assert pack is not None
    specs = pack.get("field_specs")
    assert isinstance(specs, list) and specs, "必须下发完整字段描述对象，不只是名字数组"
    by_name = {f["name"]: f for f in specs}
    assert set(by_name) == set(pack["fields"]), "field_specs 与 fields 名字集合须一致"
    assert all(f.get("type") in FIELD_TYPES for f in specs), \
        "每个字段必须带合法 type"
    assert "definition" in by_name, "出厂中文词语须含 definition 字段"


def test_payload_field_specs_keep_children_when_object():
    # 自己构造一个 object 字段（出厂无 object 类型，靠 display_instruction
    # 描述对象数组是历史遗留，阶段 C 处理），验证 field_specs 原样下发。
    # 12-09：出厂变体已带字段，结构改动按乙方案写进本类别变体副本。
    # 背景仍是公共池，field_specs 读的是有效模板（变体副本优先）。
    import copy as _copy
    data = _copy.deepcopy(load_defaults().data)
    from clipllm02.studio.web.settings_actions import update_item
    data = update_item(data, "field", "中文词语:definition", {
        "type": "object",
        "children": '[{"name":"field","type":"text"},'
                    '{"name":"sense","type":"text"}]'})
    from clipllm02.studio.config import settings_from_data
    payload = build_settings_payload(settings_from_data(data))
    pack2 = next(r for r in payload["routes"] if r["id"] == "中文词语")
    spec2 = next(f for f in pack2["field_specs"] if f["name"] == "definition")
    assert spec2["type"] == "object"
    assert [c["name"] for c in spec2["children"]] == ["field", "sense"]


# ---------- B2: edit_field_structure 单一事实源 ----------

def test_edit_field_structure_sets_type_and_children():
    from clipllm02.cards import edit_field_structure
    data = copy.deepcopy(load_defaults().data)
    out = edit_field_structure(data, "中文词语", "definition", "object",
                               [{"name": "field", "type": "text"},
                                {"name": "sense", "type": "text"}])
    spec = next(f for f in out["routes"]["中文词语"]["fields"]
                if f["name"] == "definition")
    assert spec["type"] == "object"
    assert [c["name"] for c in spec["children"]] == ["field", "sense"]
    # 原数据未被就地改动
    assert data is not out


def test_edit_field_structure_non_object_drops_children():
    from clipllm02.cards import edit_field_structure
    data = copy.deepcopy(load_defaults().data)
    out = edit_field_structure(data, "中文词语", "neighbors", "list")
    spec = next(f for f in out["routes"]["中文词语"]["fields"]
                if f["name"] == "neighbors")
    assert spec["type"] == "list"
    assert "children" not in spec


def test_edit_field_structure_rejects_bad_type_and_empty_children():
    import pytest as _pytest
    from clipllm02.cards import edit_field_structure
    data = copy.deepcopy(load_defaults().data)
    with _pytest.raises(ValueError):
        edit_field_structure(data, "中文词语", "definition", "bogus")
    with _pytest.raises(ValueError):
        edit_field_structure(data, "中文词语", "definition", "object", [])


def test_update_item_field_delegates_to_edit_field_structure():
    """乙方案：改结构只写本类别变体副本，背景公共池与 routes 投影都不写。"""
    data = copy.deepcopy(load_defaults().data)
    out = update_item(data, "field", "中文词语:definition",
                      {"type": "object",
                       "children": '[{"name":"field","type":"text"}]'})
    scope = "query_method:中文词语"
    spec = next(f for f in out["freeform_template"]["variants"][scope]["fields"]
                if isinstance(f, dict) and f["name"] == "definition")
    assert spec["type"] == "object"
    assert spec["children"][0]["name"] == "field"
    # 背景公共池未改
    bg = next(f for f in out["freeform_template"]["fields"]
              if f["name"] == "definition")
    assert bg["type"] == "text"
    assert out["routes"]["中文词语"]["fields"] == data["routes"]["中文词语"]["fields"]


# ---------- B3: qrc 真页面 ----------

def _js(view, expr, timeout_ms=3000):
    from PySide6.QtCore import QEventLoop, QTimer
    box = {}
    loop = QEventLoop()

    def done(v):
        box["v"] = v
        loop.quit()

    view.page().runJavaScript(expr, done)
    QTimer.singleShot(timeout_ms, loop.quit)
    loop.exec()
    return box.get("v")


def test_qrc_settings_page_field_cards_have_type_dropdown():
    """qrc 真页面：每张字段卡有 data-field-type 下拉，选项覆盖五种 type。"""
    from PySide6.QtCore import QEventLoop, QTimer, QUrl
    from PySide6.QtWebEngineWidgets import QWebEngineView
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    import clipllm02.studio.web.resources_rc  # noqa: F401  注册编译资源
    view = QWebEngineView()
    loop = QEventLoop()
    view.loadFinished.connect(lambda _ok: loop.quit())
    view.load(QUrl("qrc:/pages/settings.html"))
    QTimer.singleShot(15000, loop.quit)
    loop.exec()

    payload = build_settings_payload(load_defaults())
    expr = """
      (function(){
        window.qtFeed(%s);
        // 选中中文词语模板以渲染它的字段卡
        if (typeof onRouteSelected === 'function') { onRouteSelected('中文词语'); }
        var cards = Array.prototype.slice.call(
          document.querySelectorAll('[data-field-cards="1"] .field-card'));
        var sels = Array.prototype.slice.call(
          document.querySelectorAll('[data-field-cards="1"] select[data-field-type]'));
        var types = sels.length ? Array.prototype.slice.call(sels[0].options)
          .map(function(o){ return o.value; }) : [];
        return JSON.stringify({
          cardCount: cards.length,
          selectCount: sels.length,
          types: types,
          firstType: sels.length ? sels[0].value : ''
        });
      })()
    """ % json.dumps(payload, ensure_ascii=False)
    box = {}

    def got(value):
        box["value"] = value
        loop.quit()

    view.page().runJavaScript(expr, got)
    QTimer.singleShot(15000, loop.quit)
    loop.exec()
    dom = json.loads(box["value"])
    view.close()

    assert dom["cardCount"] > 0, "qrc 页面应渲染出字段卡"
    assert dom["selectCount"] == dom["cardCount"], \
        "每张字段卡都要有 data-field-type 下拉"
    assert set(FIELD_TYPES).issubset(set(dom["types"])), \
        "下拉必须覆盖 text/list/object/code/html 五种类型"


# ---------- Task 8：B 档字段编辑器（背景 + 覆盖层） ----------

def test_payload_exposes_background_variants_and_effective():
    payload = build_settings_payload(load_defaults())
    assert isinstance(payload.get("mother_fields"), dict) and payload["mother_fields"]
    assert isinstance(payload.get("variants"), dict)
    eff = payload.get("effective_template")
    assert isinstance(eff, dict) and eff.get("fields") and eff.get("json_schema")


def _var_names(out, scope="query_method:中文词语"):
    return [f.get("name") for f in out["freeform_template"]["variants"][scope]["fields"]
            if isinstance(f, dict)]


def test_existing_field_only_writes_variant():
    """乙方案：使用现有字段=从背景复制描述符到变体，背景公共池字段数不变。"""
    from clipllm02.studio.web.settings_actions import add_item
    data = copy.deepcopy(load_defaults().data)
    out = add_item(data, "existing_field", {
        "field_id": "definition", "route_id": "中文词语"})
    assert "definition" in _var_names(out)
    # 复制描述符到变体，不改背景公共池
    assert len(out["freeform_template"]["fields"]) == \
        len(data["freeform_template"]["fields"])


def test_new_field_writes_full_descriptor_to_background():
    from clipllm02.studio.web.settings_actions import add_item
    descriptor = {
        "name": "metrics", "type": "list", "display_instruction": "输出指标数组",
        "items": {"type": "object", "properties": {
            "label": {"type": "string"}, "value": {"type": "string"}},
            "required": ["label"]},
        "render_html": "table", "minLength": 1,
    }
    data = copy.deepcopy(load_defaults().data)
    out = add_item(data, "new_field", {
        "descriptor": json.dumps(descriptor, ensure_ascii=False),
        "route_id": "中文词语"})
    bg = {f["name"]: f for f in out["freeform_template"]["fields"]}
    assert bg["metrics"]["type"] == "list"
    assert bg["metrics"]["items"]["type"] == "object"
    assert bg["metrics"]["render_html"] == "table"
    assert bg["metrics"]["minLength"] == 1
    assert "metrics" in _var_names(out)


def test_update_field_descriptor_keeps_deep_children():
    from clipllm02.studio.web.settings_actions import update_item
    descriptor = {
        "name": "definition", "type": "object",
        "display_instruction": "词条释义",
        "children": [
            {"name": "sense", "type": "object",
             "children": [{"name": "gloss", "type": "text",
                           "display_instruction": "释义正文"}]},
            {"name": "examples", "type": "list",
             "items": {"type": "string"}},
        ],
        "required": ["sense"], "render_html": "definition",
    }
    data = copy.deepcopy(load_defaults().data)
    out = update_item(data, "field", "中文词语:definition",
                      {"descriptor": json.dumps(descriptor, ensure_ascii=False)})
    bg = {f["name"]: f for f in out["freeform_template"]["fields"]}
    sense = next(c for c in bg["definition"]["children"] if c["name"] == "sense")
    assert sense["children"][0]["name"] == "gloss"
    assert bg["definition"]["required"] == ["sense"]
    assert bg["definition"]["render_html"] == "definition"


def test_field_action_rejects_empty_scope():
    from clipllm02.studio.web.settings_actions import add_item
    data = copy.deepcopy(load_defaults().data)
    with pytest.raises(ValueError):
        add_item(data, "existing_field", {"field_id": "definition", "route_id": ""})


def test_bridge_get_effective_template_slot():
    from clipllm02.studio.web.bridge import PageBridge
    from clipllm02.studio.config import settings_from_data
    bridge = PageBridge()
    data = copy.deepcopy(load_defaults().data)
    bridge.settings_provider = lambda: settings_from_data(data)
    obj = json.loads(bridge.getEffectiveTemplate("query_method:中文词语"))
    assert obj.get("fields") and obj.get("json_schema")


def test_qrc_field_editor_b_panels_constraints_and_recursive_tree():
    """qrc 真页面：两个字段入口分家、B 档全约束、递归树、只读有效模板视图。"""
    from PySide6.QtCore import QEventLoop, QTimer, QUrl
    from PySide6.QtWebEngineWidgets import QWebEngineView
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    import clipllm02.studio.web.resources_rc  # noqa: F401
    view = QWebEngineView()
    loop = QEventLoop()
    view.loadFinished.connect(lambda _ok: loop.quit())
    view.load(QUrl("qrc:/pages/settings.html"))
    QTimer.singleShot(15000, loop.quit)
    loop.exec()

    payload = build_settings_payload(load_defaults())
    expr = """
      (function(){
        window.qtFeed(%s);
        if (typeof onRouteSelected === 'function') { onRouteSelected('中文词语'); }
        var page = document.querySelector('.settings-page[data-page="提示词模板"]');
        var r = {};
        r.effectiveBtn = !!page.querySelector('[data-effective-view="1"]');
        var addBtn = page.querySelector('[data-name="add_field_button"]');
        var customBtn = page.querySelector('[data-name="custom_field_button"]');
        r.addLabel = addBtn ? addBtn.textContent : '';
        r.customLabel = customBtn ? customBtn.textContent : '';
        // “使用现有字段”打开双面板
        if (addBtn) { addBtn.click(); }
        var picker = document.querySelector('[data-field-picker="1"]');
        r.picker = !!picker;
        r.pickerOptions = picker
          ? picker.querySelectorAll('input[data-pick-field]').length : 0;
        closeFieldModal();
        // “新建字段”打开全约束表单
        if (customBtn) { customBtn.click(); }
        var designer = document.querySelector('[data-field-designer="1"]');
        r.designer = !!designer;
        r.inputs = designer
          ? Array.prototype.slice.call(designer.querySelectorAll('[data-field-input]'))
              .map(function (e) { return e.dataset.fieldInput; }) : [];
        var addChild = designer ? designer.querySelector('[data-add-child="1"]') : null;
        if (addChild) { addChild.click(); }
        var row = designer ? designer.querySelector('[data-child-row="1"]') : null;
        var grand = row ? row.querySelector('[data-add-grandchild="1"]') : null;
        if (grand) { grand.click(); }
        r.childRows = designer
          ? designer.querySelectorAll('[data-child-row="1"]').length : 0;
        r.nestedTrees = designer
          ? designer.querySelectorAll('.child-tree .child-tree').length : 0;
        r.softWarnings = designer
          ? designer.querySelectorAll('.soft-warning').length : 0;
        closeFieldModal();
        // 字段卡可展开结构/约束区
        var card = document.querySelector('[data-field-cards="1"] .field-card');
        var toggle = card ? card.querySelector('[data-toggle-structure]') : null;
        if (toggle) { toggle.click(); }
        var box = card ? card.querySelector('[data-field-structure]') : null;
        r.structure = !!(box && !box.hidden);
        r.structureInputs = box
          ? Array.prototype.slice.call(box.querySelectorAll('[data-field-input]'))
              .map(function (e) { return e.dataset.fieldInput; }) : [];
        return JSON.stringify(r);
      })()
    """ % json.dumps(payload, ensure_ascii=False)
    box = {}

    def got(value):
        box["value"] = value
        loop.quit()

    view.page().runJavaScript(expr, got)
    QTimer.singleShot(15000, loop.quit)
    loop.exec()
    dom = json.loads(box["value"])
    view.close()

    assert dom["picker"] and dom["pickerOptions"] > 0, \
        "使用现有字段必须打开背景字段双面板"
    assert "使用现有字段" in dom["addLabel"], dom["addLabel"]
    assert "新建字段" in dom["customLabel"], dom["customLabel"]
    assert dom["designer"], "新建字段必须打开全约束表单"
    for key in ("type", "display_instruction", "render_html", "items",
                "enum", "required", "minLength"):
        assert key in dom["inputs"], f"表单缺约束输入：{key}"
    assert dom["childRows"] >= 2 and dom["nestedTrees"] >= 1, \
        "子字段必须可递归添加孙层"
    assert dom["softWarnings"] >= 3, \
        "超出服务商子集的关键词必须标注仅提示词语义"
    assert dom["effectiveBtn"], "必须有只读解析后有效模板视图"
    assert dom["structure"], "字段卡必须能展开结构/约束区"
    assert set(("items", "enum", "required", "minLength", "render_html")).issubset(
        set(dom["structureInputs"]))
