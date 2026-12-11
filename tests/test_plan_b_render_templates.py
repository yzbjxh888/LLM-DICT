"""方案 B 闸门 + 2026-12-07 两段语义定稿。

A 提示词模板库下发 gen.static / gen.interactive（prompt 逐字来自只读固定模板）；
B 查询方式子项新增「生图模板」位 intent_render_combo；
C 识别后下拉追加两条生图模板；
D 两步链路：第一段用「用户在提示词页编辑的模板正文」自由请求模型（不带 JSON
   输出契约），第二段把返回文本喂给固定模板出图；图片时第一段带图；
E 字段卡上移/下移/删除（单一事实源 cards.move_field / cards.delete_field）；
F qrc 真页面 DOM 取证（qrc:/ 而非 file://）。

2026-12-07 换代：第一段不再走 compose_prompt（它注入 JSON 契约、且查 gen.*
派生 id 会抛"主路由不存在"回落本地抽数）。新语义下第一段 prompt = 用户所选
提示词模板的编辑正文，第二段 prompt = 出厂固定渲染器。下面 TestTwoStageChain
里带"输出契约/本地简报进第一段"的旧断言已按新语义改写。

不联网、不改固定模板、不把 Key 写进任何输出。
"""
from __future__ import annotations

import copy
import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

_APP = QApplication.instance() or QApplication([])

from clipllm02 import load_defaults  # noqa: E402
from clipllm02.field_descriptor import field_names  # noqa: E402


def _variant_names(data, scope):
    """乙方案：variant.fields 是描述符副本列表，断言时按 name 提取。"""
    var = ((data.get("freeform_template", {}).get("variants") or {})
           .get(scope) or {})
    return [str(f.get("name")) for f in var.get("fields", [])
            if isinstance(f, dict) and f.get("name")]


from clipllm02.desktop.gateway import GatewayConfig, GatewayResult  # noqa: E402
from clipllm02.studio import config as cfgmod  # noqa: E402
from clipllm02.studio.config import settings_from_data  # noqa: E402
from clipllm02.studio.fixed_render import get_fixed_template  # noqa: E402
from clipllm02.studio.web import resources_rc  # noqa: F401,E402
from clipllm02.studio.web.bridge import PageBridge  # noqa: E402
from clipllm02.studio.web.chain import WebChain  # noqa: E402
from clipllm02.studio.web.host import PAGE_URLS, WebShell  # noqa: E402
from clipllm02.studio.web.render_routes import (  # noqa: E402
    GENERIC_RENDER_ROUTES, fixed_id_for,
)
from clipllm02.studio.web.settings_actions import (  # noqa: E402
    add_item, move_item, remove_item, update_item,
)
from clipllm02.studio.web.settings_controls import (  # noqa: E402
    COMBO_OPTIONS, CONTROL_SPEC, CONTROL_VALUE_SPEC,
)
from clipllm02.studio.web.settings_io import (  # noqa: E402
    CONTROL_TO_CONFIG, apply_draft, build_settings_payload, route_json_for,
)

ROOT = Path(__file__).resolve().parents[1]
SPEC = ROOT / "spec" / "builtin_render_templates.json"
STATIC_RAW = json.dumps({
    "query_type": "render.static",
    "code": '<div id="echarts-div" style="width:640px;height:420px;"></div>'
            "<script>var c=echarts.init(document.getElementById('echarts-div'),"
            "null,{renderer:'svg'});c.setOption({animation:false,"
            "xAxis:{type:'category',data:['甲','乙']},yAxis:{type:'value'},"
            "series:[{type:'bar',data:[3,7]}]});</script>",
}, ensure_ascii=False)
INTERACTIVE_RAW = json.dumps({
    "query_type": "render.interactive",
    "code": '<div id="plotly-div" style="width:640px;height:420px;"></div>'
            "<script>Plotly.newPlot('plotly-div', "
            "[{x:[1,2],y:[3,7],type:'scatter'}], {title:'x'}, "
            "{responsive:true});</script>",
}, ensure_ascii=False)


def pump(ms=180):
    loop = QEventLoop()
    timer = QTimer()
    timer.setSingleShot(True)
    timer.timeout.connect(loop.quit)
    timer.start(ms)
    try:
        loop.exec()
    finally:
        timer.stop()


def wait_for(predicate, timeout=4.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        _APP.processEvents()
        if predicate():
            return True
        time.sleep(0.01)
    return False


def _settings_with_intent(intent_id="custom.chart", **fields):
    data = copy.deepcopy(load_defaults().data)
    item = {"id": intent_id, "label": "图表查询", "hint": "",
            "primary_route": "通用解析", "template_route": "",
            "render_route": "", "prompt_override": "", "includes": [],
            "default_format": "static", "order": 900, "enabled": True,
            "custom": True}
    item.update(fields)
    data["intents"] = list(data.get("intents") or []) + [item]
    return settings_from_data(data)


class FakeGateway:
    def __init__(self, raw, vision_raw="识别结果：甲 3 台，乙 7 台"):
        self.config = GatewayConfig(api_url="http://fake", api_key="k",
                                    model="m")
        self.raw = raw
        self.vision_raw = vision_raw
        self.calls = []

    def explain(self, prompt, content, **kwargs):
        self.calls.append({"prompt": prompt, "content": content, "kwargs": kwargs})
        if kwargs.get("image"):
            return GatewayResult(html="", ok=True, raw=self.vision_raw)
        return GatewayResult(html="", ok=True, raw=self.raw)


class TestEditableRenderRoutes(unittest.TestCase):
    def test_payload_exposes_two_editable_render_routes(self):
        payload = build_settings_payload(load_defaults())
        routes = {r["id"]: r for r in payload["routes"]}
        self.assertEqual(set(GENERIC_RENDER_ROUTES), {"gen.static", "gen.interactive"})
        for route_id, fixed_id in GENERIC_RENDER_ROUTES.items():
            template = get_fixed_template(fixed_id)
            row = routes[route_id]
            self.assertTrue(row["editable"], route_id)
            self.assertEqual(row["prompt"], template.prompt)
            self.assertEqual(row["fields"], ["query_type", "code"])
            self.assertIn("echarts.init(" if fixed_id.endswith("static")
                          else "Plotly.newPlot(", row["prompt"])

    def test_fixed_renderers_stay_readonly_and_bytes_unchanged(self):
        raw = json.loads(SPEC.read_text(encoding="utf-8"))
        by_id = {t["template_id"]: t for t in raw["templates"]}
        for fixed_id in GENERIC_RENDER_ROUTES.values():
            self.assertFalse(by_id[fixed_id]["settings"]["editable"])
            self.assertEqual(by_id[fixed_id]["settings"]["visibility"],
                             "readonly_visible")
            self.assertEqual(get_fixed_template(fixed_id).prompt,
                             by_id[fixed_id]["prompt"])
        payload = build_settings_payload(load_defaults())
        self.assertEqual(len(payload["fixed_templates"]), 2)
        self.assertTrue(all(not t["editable"] for t in payload["fixed_templates"]))

    def test_combo_pools_and_edited_prompt_round_trip(self):
        settings = load_defaults()
        payload = build_settings_payload(settings)
        by_name = {c["name"]: c for p in payload["pages"]
                   for c in p["controls"]}
        render_opts = [o["value"] for o in by_name["intent_render_combo"]["options"]]
        self.assertEqual(render_opts, ["", *GENERIC_RENDER_ROUTES])
        follow_options = by_name["intent_followup_combo"]["options"]
        follow_opts = [o["value"] for o in follow_options]
        self.assertIn("", follow_opts)              # 直接呈现
        self.assertNotIn("auto", follow_opts)       # 自动判类已废弃（两项规格）
        for route_id in GENERIC_RENDER_ROUTES:
            self.assertIn(route_id, follow_opts)
        text_opts = [o["value"] for o in follow_options
                     if str(o["label"]).startswith("指定模板：")]
        self.assertFalse(set(GENERIC_RENDER_ROUTES) & set(text_opts))
        route_opts = [o["value"] for o in by_name["route_combo"]["options"]]
        for route_id in GENERIC_RENDER_ROUTES:
            self.assertIn(route_id, route_opts)
        seed = route_json_for(settings.data, "gen.static")
        self.assertNotIn("gen.static", settings.data["routes"])
        pack = json.loads(seed)
        self.assertEqual(pack["prompt"], get_fixed_template("render.static").prompt)
        self.assertEqual(list(field_names(pack["fields"])), ["query_type", "code"])

    def test_second_slot_writes_render_route_through_draft_and_actions(self):
        data = copy.deepcopy(load_defaults().data)
        out = apply_draft(data, {
            ("查询方式", "__selected_item_id"): "zh.legacy",
            ("查询方式", "intent_render_combo"): "gen.interactive",
        })
        intent = next(i for i in out["intents"] if i["id"] == "zh.legacy")
        self.assertEqual(intent["render_route"], "gen.interactive")
        self.assertEqual(CONTROL_TO_CONFIG["intent_render_combo"],
                         "intents.@.render_route")
        self.assertEqual(CONTROL_VALUE_SPEC["intent_render_combo"]["type"], "str")
        self.assertIn(("查询方式", "intent_render_combo", "QComboBox", "生图模板"),
                      CONTROL_SPEC)
        self.assertEqual(COMBO_OPTIONS["intent_render_combo"],
                         ["@placeholder_none", "@render_templates"])
        added = add_item(data, "intent", {"label": "图表题",
                                          "render_route": "gen.static"})
        new = [i for i in added["intents"] if i["label"] == "图表题"][0]
        self.assertEqual(new["render_route"], "gen.static")
        updated = update_item(data, "intent", "zh.legacy",
                              {"label": "改", "render_route": "gen.static"})
        zh = next(i for i in updated["intents"] if i["id"] == "zh.legacy")
        self.assertEqual(zh["render_route"], "gen.static")

    def test_route_prompt_edit_persists_without_touching_fixed_template(self):
        settings = _settings_with_intent(render_route="gen.static")
        with tempfile.TemporaryDirectory() as d:
            cfg = Path(d) / "settings.json"
            with patch.object(cfgmod, "config_path", return_value=cfg):
                chain = WebChain(settings=settings)
                seed = json.loads(route_json_for(settings.data, "gen.static"))
                seed["prompt"] = "【自定义生图契约】只输出 query_type 和 code"
                chain._on_route_json("gen.static", json.dumps(seed,
                                                              ensure_ascii=False))
                self.assertEqual(chain.settings.data["routes"]["gen.static"]["prompt"],
                                 "【自定义生图契约】只输出 query_type 和 code")
                self.assertEqual(get_fixed_template("render.static").prompt,
                                 json.loads(SPEC.read_text(encoding="utf-8"))
                                 ["templates"][0]["prompt"])
                payload = build_settings_payload(chain.settings)
                row = next(r for r in payload["routes"] if r["id"] == "gen.static")
                self.assertEqual(row["prompt"],
                                 "【自定义生图契约】只输出 query_type 和 code")


class TestTwoStageChain(unittest.TestCase):
    def test_image_intent_uses_editable_template_then_fixed_template(self):
        """票 47 D3：第一段用唯一事实源正文 + 输出契约（带图），模型按字段
        返回 JSON；第二段把 JSON 展平成简报后喂出厂固定模板出图。"""
        settings = _settings_with_intent(render_route="gen.static")
        # 用户编辑的正文存在唯一事实源 freeform_template["prompt"]。
        settings.data["freeform_template"]["prompt"] = \
            "【我为图片写的提示词】把图里的数据整理成画图用的文字：{custom_instruction}"
        gw = FakeGateway(STATIC_RAW, vision_raw="第一段识别结果：甲 3")
        chain = WebChain(settings=settings, gateway=gw)
        chain.feed_clipboard("[图片]", input_kind="image_screenshot")
        chain.set_chart_image((b"png-bytes", "image/png"))
        chain.submit_intent("custom.chart", content="[图片]")
        self.assertTrue(wait_for(lambda: any(e["type"] == "result"
                                             for e in chain.events)))
        self.assertEqual(len(gw.calls), 2)
        first, second = gw.calls
        # 第一段：唯一事实源正文 + 输出契约，并带上图片。
        self.assertIn("【我为图片写的提示词】", first["prompt"])
        self.assertIn("输出契约", first["prompt"])
        self.assertEqual(first["kwargs"]["image"], (b"png-bytes", "image/png"))
        # 第二段：固定模板 prompt，输入是第一段 JSON 展平后的简报。
        self.assertIn("echarts.init(", second["prompt"])
        self.assertIn("固定输出格式（最高优先级）", second["prompt"])
        self.assertIn("图表数据简报", second["prompt"])
        stages = [e for e in chain.events if e["type"] == "two_stage"]
        self.assertEqual(len(stages), 1)
        self.assertEqual(stages[0]["record"]["trigger"], "render_route")
        # 图片第一段返回视觉识别文本（非字段 JSON），原文直供第二段。
        self.assertIn(stages[0]["record"]["brief_stage"],
                      ("template:freeform", "template:raw"))
        payloads = [e["payload"] for e in chain.events if e["type"] == "result"]
        self.assertEqual(payloads[-1]["fields_kind"], "chart")
        self.assertEqual(payloads[-1]["chart_libraries"], ["ECharts"])
        self.assertFalse(any(e["type"] == "container" for e in chain.events))

    def test_followup_route_slot_selects_interactive_template(self):
        """票 47 D3：文本 + followup_route 指向交互模板，第一段用唯一事实源
        正文 + 输出契约请求（无图），第二段用固定交互模板出图。"""
        settings = _settings_with_intent(followup_route="gen.interactive")
        settings.data["freeform_template"]["prompt"] = \
            "【我的文本提示词】整理成折线图数据：{custom_instruction}"
        gw = FakeGateway(INTERACTIVE_RAW)
        chain = WebChain(settings=settings, gateway=gw)
        chain.feed_clipboard("甲 3 台\n乙 7 台")
        chain.submit_intent("custom.chart")
        self.assertTrue(wait_for(lambda: any(e["type"] == "result"
                                             for e in chain.events)))
        self.assertEqual(len(gw.calls), 2)  # 两段各一次
        self.assertIn("【我的文本提示词】", gw.calls[0]["prompt"])
        self.assertIn("输出契约", gw.calls[0]["prompt"])
        self.assertIn("Plotly.newPlot(", gw.calls[1]["prompt"])
        stage = next(e["record"] for e in chain.events if e["type"] == "two_stage")
        self.assertIn(stage["brief_stage"], ("template:freeform", "template:freeform:raw"))
        self.assertEqual(stage["trigger"], "followup_route")
        payload = [e["payload"] for e in chain.events if e["type"] == "result"][-1]
        self.assertEqual(payload["fields_kind"], "chart")
        self.assertEqual(payload["chart_libraries"], ["plotly.js"])

    def test_edited_template_prompt_is_used_but_fixed_validation_stays(self):
        data = copy.deepcopy(_settings_with_intent(
            render_route="gen.static").data)
        data["routes"]["gen.static"] = {
            "id": "gen.static", "label": "自定义静态图", "enabled": True,
            "query_type": "gen.static", "kind": "render",
            "prompt": "【自定义生图契约】只输出 query_type 与 code 两个键",
            "fields": [{"name": "query_type", "type": "text"},
                       {"name": "code", "type": "code"}],
            "sections": {},
        }
        # 用户在提示词页为模板写的正文（第一段用它），与 gen.static 的
        # 生图 prompt 无关——后者只在旧方案里被当作第一段提示词。
        data.setdefault("route_prompts", {})["通用解析"] = \
            "【我的第一段提示词】把内容整理成柱状图数据"
        gw = FakeGateway(STATIC_RAW)
        chain = WebChain(settings=settings_from_data(data), gateway=gw)
        chain.feed_clipboard("甲 3 台\n乙 7 台")
        chain.submit_intent("custom.chart")
        self.assertTrue(wait_for(lambda: any(e["type"] == "result"
                                             for e in chain.events)))
        self.assertIn("【我的第一段提示词】", gw.calls[0]["prompt"])
        self.assertNotIn("【自定义生图契约】", gw.calls[0]["prompt"])
        # 第二段仍是出厂固定模板（echarts 校验未被 gen.static 的编辑改动）。
        self.assertIn("echarts.init(", gw.calls[1]["prompt"])
        payload = [e["payload"] for e in chain.events if e["type"] == "result"][-1]
        self.assertEqual(payload["fields_kind"], "chart")
        self.assertEqual(fixed_id_for("gen.static"), "render.static")

    def test_plain_intent_keeps_original_compose_and_freeform_followup(self):
        gw = FakeGateway('{"title":"t","answer":"a"}')
        chain = WebChain(settings=load_defaults(), gateway=gw)
        chain.feed_clipboard("氯化钠为什么能融雪")
        chain.submit_intent("zh.legacy")
        self.assertTrue(wait_for(lambda: any(e["type"] == "result"
                                             for e in chain.events)))
        self.assertIn("【输出契约", gw.calls[0]["prompt"])
        self.assertFalse(any(e["type"] == "two_stage" for e in chain.events))
        chain._on_followup("再问一句")
        self.assertTrue(wait_for(lambda: any(e["type"] == "result_followup"
                                             for e in chain.events)))
        self.assertIn("不要输出 JSON", gw.calls[1]["prompt"])
        self.assertFalse(any(e["type"] == "two_stage" for e in chain.events))

    def test_followup_after_render_intent_renders_again(self):
        settings = _settings_with_intent(render_route="gen.static")
        gw = FakeGateway(STATIC_RAW)
        chain = WebChain(settings=settings, gateway=gw)
        chain.feed_clipboard("甲 3 台")
        chain.submit_intent("custom.chart")
        self.assertTrue(wait_for(lambda: len(gw.calls) >= 1))
        chain._on_followup("换成折线图")
        # submit 1 次 + 追问两段 2 次 = 3 次；等足再断言，避免竞态。
        self.assertTrue(wait_for(lambda: len(gw.calls) >= 3))
        stages = [e["record"] for e in chain.events if e["type"] == "two_stage"]
        self.assertEqual([s["trigger"] for s in stages],
                         ["render_route", "followup"])
        # 追问的问题文本出现在追问那一次第一段请求的 content 里。
        self.assertTrue(any("换成折线图" in c["content"] for c in gw.calls))


class TestFieldCardPrimitives(unittest.TestCase):
    def test_move_field_updates_fields_and_sections_together(self):
        data = copy.deepcopy(load_defaults().data)
        before = list(field_names(data["routes"]["中文词语"]["fields"]))
        self.assertGreater(len(before), 2)
        after = move_item(data, "field", "中文词语:" + before[1], -1)
        # 乙方案：排序写在 variant 副本列表，routes 投影不再写
        scope = "query_method:中文词语"
        names = _variant_names(after, scope)
        self.assertEqual(names[:2], [before[1], before[0]])
        self.assertEqual(list(field_names(data["routes"]["中文词语"]["fields"])),
                         before)  # 原始输入未被就地修改
        boundary = move_item(after, "field", "中文词语:" + names[0], -1)
        self.assertEqual(_variant_names(boundary, scope), names)

    def test_delete_field_keeps_at_least_one_field(self):
        data = copy.deepcopy(load_defaults().data)
        rid = "中文词语"
        original_projection = copy.deepcopy(data["routes"][rid]["fields"])
        # 12-09：出厂变体已带字段，_seed_scope_fields 不再从 routes 播种。
        # 直接把当前变体裁剪成单字段，模拟用户删到只剩一个的现场。
        from clipllm02.template_pack import set_template_pack
        data = set_template_pack(data, f"query_method:{rid}",
                                 fields=[{"name": "title", "type": "text"}],
                                 sections={"title": "【占位】说明"})
        out = remove_item(data, "field", rid + ":title")
        variant = out["freeform_template"]["variants"].get("query_method:" + rid) or {}
        self.assertIn("title", [f.get("name") for f in variant.get("fields", [])
                                if isinstance(f, dict)])
        self.assertEqual(data["routes"][rid]["fields"], original_projection)

    def test_bridge_move_slot_emits_typed_signal(self):
        bridge = PageBridge()
        seen = []
        bridge.settingItemMoved.connect(lambda k, i, d: seen.append((k, i, d)))
        bridge.moveSettingItem("field", "中文词语:definition", -1)
        self.assertEqual(seen, [("field", "中文词语:definition", -1)])
        meta = bridge.staticMetaObject
        method = next(meta.method(i) for i in range(meta.methodCount())
                      if bytes(meta.method(i).name()).decode() == "moveSettingItem")
        self.assertEqual(method.returnType(), 43)  # void


class TestPlanBQrcDom(unittest.TestCase):
    """真 QWebEngine + qrc:/ 页面取证：控件、回填、字段卡按钮都真实存在。"""

    @classmethod
    def setUpClass(cls):
        cls._tmp = tempfile.TemporaryDirectory()
        cls._cfg = Path(cls._tmp.name) / "settings.json"
        cls._patcher = patch.object(cfgmod, "config_path", return_value=cls._cfg)
        cls._patcher.start()
        cls.chain = WebChain(settings=_settings_with_intent(
            render_route="gen.static"), with_shell=True)
        cls.shell = cls.chain.shell
        assert cls.chain.bridge is not None and cls.shell is not None
        cls.shell.resize(1100, 800)
        cls.shell.show()
        cls.shell.set_page("settings")
        assert wait_for(lambda: cls.chain.bridge.is_ready("settings"))
        assert wait_for(lambda: cls.shell.js(
            "document.body.dataset.fed||''") == "1")

    @classmethod
    def tearDownClass(cls):
        cls.shell.hide()
        pump(50)
        cls.shell.close()
        cls._patcher.stop()
        cls._tmp.cleanup()

    def _js(self, expr):
        return self.shell.js("JSON.stringify((function(){%s})())" % expr)

    def test_qrc_page_has_two_template_slots_and_render_options(self):
        self.assertEqual(self.shell.view.url().toString(), PAGE_URLS["settings"])
        raw = self._js(
            "var s=document.querySelector("
            "'.settings-page[data-page=\"查询方式\"]');"
            "var r=s.querySelector('[data-name=\"intent_render_combo\"]');"
            "var f=s.querySelector('[data-name=\"intent_followup_combo\"]');"
            "return {url:location.href,tag:r&&r.tagName,"
            "options:r?Array.from(r.options).map(function(o){return o.value}):[],"
            "follow:f?Array.from(f.options).map(function(o){return o.value}):[],"
            "text:document.body.textContent.indexOf('生图模板')>=0,"
            "fixed:document.getElementById('fixed-render-templates').dataset.editable||'0'};")
        state = json.loads(raw)
        self.assertTrue(state["url"].startswith("qrc:/pages/settings.html"))
        self.assertEqual(state["tag"], "SELECT")
        self.assertEqual(state["options"], ["", "gen.static", "gen.interactive"])
        for value in ("", "gen.static", "gen.interactive"):
            self.assertIn(value, state["follow"])
        self.assertNotIn("auto", state["follow"])   # 自动判类已废弃（两项规格）
        self.assertTrue(state["text"])
        self.assertEqual(state["fixed"], "0")

    def test_clicking_intent_backfills_render_route(self):
        self._js(
            "var group=document.querySelector("
            "'[data-page=\"查询方式\"] .query-group[data-query-group=\"通用解析\"]');"
            "if(group){group.click();}"
            "var card=document.querySelector("
            "'[data-page=\"查询方式\"] .tree-item[data-item-id=\"custom.chart\"]');"
            "if(!card){return 'no-card';}"
            "card.click(); return 'clicked';")
        self.assertTrue(wait_for(lambda: json.loads(self._js(
            "var e=document.querySelector("
            "'[data-page=\"查询方式\"] [data-name=\"intent_render_combo\"]');"
            "return {v:e?e.value:''};"))["v"] == "gen.static"))
        state = json.loads(self._js(
            "var e=document.querySelector("
            "'[data-page=\"查询方式\"] [data-name=\"intent_render_combo\"]');"
            "return {v:e.value,selected:Array.from(e.options).filter("
            "function(o){return o.selected}).length};"))
        self.assertEqual(state["v"], "gen.static")
        self.assertEqual(state["selected"], 1)

    def test_field_cards_have_up_down_delete_with_boundaries(self):
        self._js("onRouteSelected('中文词语'); return 1;")
        state = json.loads(self._js(
            "var cards=Array.from(document.querySelectorAll("
            "'[data-field-cards=\"1\"] .field-card'));"
            "return {n:cards.length,actions:cards.map(function(c){"
            "return Array.from(c.querySelectorAll('button')).map(function(b){"
            "return b.textContent+':'+(b.disabled?'off':'on')});}),"
            "ids:cards.map(function(c){return c.dataset.fieldId})};"))
        self.assertGreater(state["n"], 2)
        # Task 8：字段卡新增「结构/约束」按钮，原有三个动作仍排在末尾。
        for actions in state["actions"][1:-1]:
            self.assertEqual(actions[-3:], ["上移:on", "下移:on", "删除:on"])
            self.assertIn("结构/约束:on", actions)
        self.assertEqual(state["actions"][0][1], "上移:off")
        self.assertEqual(state["actions"][-1][2], "下移:off")

    def test_field_card_move_and_delete_reach_config_and_refresh(self):
        self._js("onRouteSelected('中文词语'); return 1;")
        before = json.loads(self._js(
            "return {ids:Array.from(document.querySelectorAll("
            "'[data-field-cards=\"1\"] .field-card')).map("
            "function(c){return c.dataset.fieldId})};"))["ids"]
        self._js(
            "var b=document.querySelector('[data-field-cards=\"1\"] "
            ".field-card:nth-child(2) button[data-field-action=\"up\"]');"
            "b.click(); return 1;")
        self.assertTrue(wait_for(lambda: json.loads(self._js(
            "return {ids:Array.from(document.querySelectorAll("
            "'[data-field-cards=\"1\"] .field-card')).map("
            "function(c){return c.dataset.fieldId})};"))["ids"][:2]
            == [before[1], before[0]]))
        # 乙方案：排序写进 variant 副本列表，按 name 断言；routes 投影不再写
        cfg_fields = json.loads(self._cfg.read_text(encoding="utf-8")) \
            ["freeform_template"]["variants"]["query_method:中文词语"]["fields"]
        self.assertEqual([f.get("name") for f in cfg_fields[:2]],
                         [before[1], before[0]])
        self._js("window.confirm=function(){return true;}; return 1;")
        self._js(
            "var b=document.querySelector('[data-field-cards=\"1\"] "
            ".field-card button[data-field-action=\"delete\"]');"
            "b.click(); return 1;")
        self.assertTrue(wait_for(lambda: len(json.loads(self._js(
            "return {ids:Array.from(document.querySelectorAll("
            "'[data-field-cards=\"1\"] .field-card')).map("
            "function(c){return c.dataset.fieldId})};"))["ids"])
            == len(before) - 1))


if __name__ == "__main__":
    unittest.main()
