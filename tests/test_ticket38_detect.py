"""票 38 闸门①：初判页按用户目标图逐项对齐（真 qrc 页面 + 真 DOM）。

目标文案来自用户两张截图的逐字转录（票 38 §目标界面）。所有卡片/类别/
其他角度文案必须从运行时配置读取，闸门用哨兵值防止硬编码假绿。
"""
import copy
import json
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

_APP = QApplication.instance() or QApplication([])

from clipllm02.settings import load_defaults  # noqa: E402
from clipllm02.studio.config import settings_from_data  # noqa: E402
from clipllm02.studio.web.chain import build_detect_payload  # noqa: E402
from clipllm02.studio.web.host import WebShell  # noqa: E402


def _sentinel_settings():
    """在出厂配置上注入哨兵：硬编码实现无法通过这些断言。"""
    data = copy.deepcopy(load_defaults().data)
    data["decision_model_categories"] = {
        "T38哨兵类别": "哨兵类别",
        "英语短语": "英语短语，多个词组成的固定搭配",
    }
    for intent in data.get("intents") or []:
        if intent.get("primary_route") == "英语单词":
            intent["primary_route"] = "T38哨兵类别"
        if intent.get("label") == "音标与读法":
            intent["label"] = "T38哨兵角度"
    views = data.setdefault("other_views", {}).setdefault("items", [])
    if views:
        views[0]["label"] = "T38哨兵视角"
    result = settings_from_data(data)
    # settings_from_data 会深合并出厂类别；夹具显式把哨兵放到首位，
    # 才能证明 current_category 也来自运行时配置而非写死的"英语单词"。
    cats = {"T38哨兵类别": "哨兵类别"}
    cats.update({k: v for k, v in
                 (result.data.get("decision_model_categories") or {}).items()
                 if k != "T38哨兵类别"})
    result.data["decision_model_categories"] = cats
    return result


def _target_settings():
    """用户目标图对应的运行时配置：11 个类别（含哲学术语）。"""
    data = copy.deepcopy(load_defaults().data)
    cats = data["decision_model_categories"]
    if "哲学术语" not in cats:
        cats["哲学术语"] = "哲学术语判别描述"
    return settings_from_data(data)


class TestDetectPayloadIsConfigDriven(unittest.TestCase):
    def test_categories_cards_and_views_come_from_runtime_config(self):
        payload = build_detect_payload("profile 这个词",
                                       settings=_sentinel_settings())
        self.assertIn("T38哨兵类别", payload.get("categories") or [],
                      "类别下拉必须读运行时决策模型类别配置")
        self.assertEqual(payload.get("current_category"), "T38哨兵类别")
        angle_labels = [c.get("label") for c in payload.get("angle_cards") or []]
        self.assertIn("T38哨兵角度", angle_labels,
                      "四角度卡文案必须读 intent 配置")
        other_labels = [v.get("label") for v in
                        (payload.get("menu") or {}).get("others") or []]
        self.assertIn("T38哨兵视角", other_labels,
                      "其他角度文案必须读 other_views 配置")

    def test_text_and_image_routes_still_render_different_content(self):
        settings = load_defaults()
        text = build_detect_payload("hello", settings=settings)
        image = build_detect_payload("hello", input_kind="image_screenshot",
                                     settings=settings)
        self.assertEqual(text["input_kind"], "text")
        self.assertEqual(image["input_kind"], "image_screenshot")
        self.assertNotEqual(text["menu"]["recommended"],
                            image["menu"]["recommended"],
                            "票 34 两套路由内容不同，不得回退")


class TestDetectDomMatchesTargetImage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.shell = WebShell()
        cls.shell.resize(900, 700)
        cls.shell.show()
        _APP.processEvents()

    @classmethod
    def tearDownClass(cls):
        cls.shell.hide()
        _APP.processEvents()

    def _dom(self, *, input_kind="text", expand=False):
        payload = build_detect_payload("profile", input_kind=input_kind,
                                       settings=_target_settings())
        self.shell.set_page("detect")
        self.shell.feed(payload)
        loop = QEventLoop()
        QTimer.singleShot(80, loop.quit)
        loop.exec()
        if expand:
            self.shell.js("document.getElementById('category-more').click()")
        raw = self.shell.js("JSON.stringify((function(){"
                            "function texts(sel){return Array.from("
                            "document.querySelectorAll(sel)).map(function(e)"
                            "{return e.textContent.trim();});}"
                            "var si=document.getElementById('search-input');"
                            "var ci=document.getElementById('custom-input');"
                            "var menu=document.getElementById('category-menu');"
                            "return {"
                            "searchPlaceholder:si?si.placeholder:null,"
                            "searchValue:si?si.value:null,"
                            "icons:Array.from(document.querySelectorAll('#topbar button,#search-row button'))"
                            ".map(function(e){return e.getAttribute('aria-label')||e.id;}),"
                            "svgIcons:document.querySelectorAll('#topbar svg,#search-row svg').length,"
                            "searchRowTriangle:/▾/.test((document.getElementById('search-row')||{}).textContent||''),"
                            "current:(document.getElementById('category-current')"
                            "||{}).textContent||null,"
                            "more:(document.getElementById('category-more')"
                            "||{}).textContent||null,"
                            "dropdown:texts('#category-menu button'),"
                            "menuHidden:menu?menu.hidden:null,"
                            "custom:(document.getElementById('category-custom')"
                            "||{}).textContent||null,"
                            "close:(document.getElementById('category-close')"
                            "||{}).textContent||null,"
                            "cards:texts('#angle-cards .angle-card'),"
                            "others:texts('#other_angles .tile'),"
                            "composerPlaceholder:ci?ci.placeholder:null,"
                            "sendLabel:(document.getElementById('send-custom')"
                            "||{}).textContent||null,"
                            "hasCloseBridge:!!(window.bridge&&"
                            "window.bridge.closeRequested),"
                            "hasCustomBridge:!!(window.bridge&&"
                            "window.bridge.submitCustom)"
                            "};})())")
        return json.loads(raw)

    def test_topbar_search_and_two_icons(self):
        dom = self._dom()
        # 票 54：查询框反映本次真实查询内容（value=profile），placeholder 是提示文案
        self.assertEqual(dom["searchPlaceholder"], "输入要查询的内容")
        self.assertEqual(dom["searchValue"], "profile", "查询框 value 应反映本次查询内容")
        # 两行顶栏：顶栏=新建/关窗，搜索行=放大镜(内嵌查询)/联网；四个均为 SVG 线性描边
        # 注意 #topbar 内还含 tabstrip 动态生成的标签红叉，故按 aria-label 定点校验、不写死总数
        for label in ("新建标签", "关闭窗口", "查询", "联网搜索"):
            self.assertIn(label, dom["icons"], f"缺少图标按钮：{label}")
        self.assertGreaterEqual(dom["svgIcons"], 4, "四个固定图标全部内联 SVG（无 emoji）")
        self.assertFalse(dom["searchRowTriangle"], "联网搜索不带 ▾ 三角标记")

    def test_category_row_and_eleven_item_dropdown(self):
        dom = self._dom(expand=True)
        self.assertEqual(dom["current"], "英语单词", "当前类别加粗显示")
        self.assertIn("其他", dom["more"])
        self.assertFalse(dom["menuHidden"], "点击其他▾后下拉必须可见")
        self.assertEqual(len(dom["dropdown"]), 11, "下拉 11 项")
        self.assertEqual(dom["dropdown"][0], "初判·英语单词")
        self.assertEqual(dom["dropdown"][-1], "哲学术语")
        self.assertEqual(dom["custom"], "自定义")
        self.assertEqual(dom["close"], "关闭")
        self.assertTrue(dom["hasCloseBridge"])

    def test_four_angle_cards_and_six_other_angles(self):
        dom = self._dom()
        self.assertEqual(len(dom["cards"]), 4, "四角度卡")
        self.assertIn("音标与读法", "".join(dom["cards"]))
        self.assertEqual(len(dom["others"]), 6, "其他角度六项")
        self.assertIn("历史背景与起源", dom["others"])

    def test_top_custom_toggles_single_bottom_composer(self):
        dom = self._dom()
        self.assertEqual(dom["composerPlaceholder"], "描述你想怎么解释...")
        self.assertTrue(dom["sendLabel"])
        self.assertTrue(dom["hasCustomBridge"])
        snap = ("(function(){var z=document.getElementById('custom_input');"
                "var b=document.getElementById('category-custom');"
                "return JSON.stringify({open:!z.hidden,"
                "expanded:b.getAttribute('aria-expanded'),"
                "dialog:!!document.getElementById('custom-dialog')});})()")
        state = json.loads(self.shell.js(snap))
        self.assertFalse(state["open"], "顶部自定义默认收起底部输入框")
        self.assertEqual(state["expanded"], "false")
        self.assertFalse(state["dialog"], "不再有独立 dialog，只留一个输入框")
        self.shell.js("document.getElementById('category-custom').click()")
        state = json.loads(self.shell.js(snap))
        self.assertTrue(state["open"], "点顶部自定义必须弹出底部输入框")
        self.assertEqual(state["expanded"], "true")
        self.shell.js("document.getElementById('category-custom').click()")
        state = json.loads(self.shell.js(snap))
        self.assertFalse(state["open"], "再点一次必须收起")

    def test_bottom_send_submits_custom_instruction(self):
        self._dom()
        seen = []
        self.shell.bridge.customSubmitted.connect(lambda text: seen.append(text))
        self.shell.js(
            "(function(){var t=document.getElementById('custom-input');"
            "t.value='请用反常识角度解释';"
            "document.getElementById('send-custom').click();})()")
        loop = QEventLoop()
        QTimer.singleShot(80, loop.quit)
        loop.exec()
        self.assertEqual(seen, ["请用反常识角度解释"],
                         "发送键必须把底部输入提交给大模型链路")

    def test_enter_submits_custom_shift_enter_does_not(self):
        self._dom()
        seen = []
        self.shell.bridge.customSubmitted.connect(lambda text: seen.append(text))
        # Enter → 发送；Shift+Enter → 留给 textarea 换行；纯空白 → 不发。
        self.shell.js(
            "(function(){var t=document.getElementById('custom-input');"
            "t.value='回车发送';"
            "t.dispatchEvent(new KeyboardEvent('keydown',{key:'Enter',bubbles:true}));"
            "t.value='换行不发送';"
            "t.dispatchEvent(new KeyboardEvent('keydown',{key:'Enter',"
            "shiftKey:true,bubbles:true}));"
            "t.value='   ';"
            "t.dispatchEvent(new KeyboardEvent('keydown',{key:'Enter',bubbles:true}));})()")
        loop = QEventLoop()
        QTimer.singleShot(80, loop.quit)
        loop.exec()
        self.assertEqual(seen, ["回车发送"],
                         "Enter 发送去空白文本；Shift+Enter 与空内容不得发送")

    def test_image_route_shows_different_cards(self):
        text = self._dom(input_kind="text")
        image = self._dom(input_kind="image_screenshot")
        self.assertNotEqual(text["cards"], image["cards"],
                            "文本/图片两路由显示不同内容，不回退")


if __name__ == "__main__":
    unittest.main()
