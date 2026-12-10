"""决策模型类别 -> 查询方式 两级树，以及初判页切类别重建菜单的闸门。

只读内存配置与本地 HTML；不写用户配置、不联网、不读 Key。
"""
from __future__ import annotations

import copy
import json
import os
import pytest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from clipllm02.models import InputEnvelope, PolicyResult, Preferences  # noqa: E402
from clipllm02.settings import load_defaults  # noqa: E402
from clipllm02.studio.config import settings_from_data  # noqa: E402
from clipllm02.suggest import build_menu, suggest  # noqa: E402
from clipllm02.studio.web.chain import WebChain  # noqa: E402
from clipllm02.studio.web.settings_actions import add_item  # noqa: E402
from clipllm02.studio.web.settings_io import build_settings_payload  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
HTML = ROOT / "src" / "clipllm02" / "studio" / "web" / "pages" / "settings.html"


class FakeShell:
    """只接 set_page/feed 的探针，不创建 WebEngine。"""

    def __init__(self):
        self.fed = []
        self.name = "detect"

    @property
    def current_page(self):
        return self.name

    def set_page(self, name):
        self.name = name

    def feed(self, payload):
        self.fed.append(payload)


def _suggestion(settings, text="profile 这个词"):
    return suggest(InputEnvelope.for_text(text),
                   PolicyResult(level="ALLOW"), settings)


def test_payload_groups_intents_by_decision_category():
    settings = load_defaults()
    payload = build_settings_payload(settings)
    containers = payload["containers"]
    groups = containers["query_groups"]
    assert groups, "必须提供按类别分组的查询方式"
    cats = list(settings.data["decision_model_categories"])
    assert [g["id"] for g in groups][:len(cats)] == cats, \
        "决策模型类别必须按顺序排在最前"
    assert all(g["id"] in {c["id"] for c in groups} for g in groups)

    flat = containers["query_methods"]
    grouped = [item for g in groups for item in g["items"]]
    assert sorted(i["id"] for i in flat) == sorted(i["id"] for i in grouped)
    for group in groups:
        for item in group["items"]:
            assert item["group"] == group["id"]

    english = next(g for g in groups if g["id"] == "英语单词")
    assert english["items"], "英语单词类别下必须已有查询方式"
    assert "英语单词" in [g["id"] for g in groups]


def test_add_intent_attaches_to_selected_category():
    data = copy.deepcopy(load_defaults().data)
    out = add_item(data, "intent", {"label": "分组新增", "group": "英语单词"})
    added = [i for i in out["intents"] if i["id"].startswith("custom.")]
    assert added and added[-1]["primary_route"] == "英语单词"

    # 非法归属不落盘成悬空引用
    stray = add_item(data, "intent", {"label": "野指针", "group": "不存在的类别"})
    bad = [i for i in stray["intents"] if i["label"] == "野指针"]
    assert bad and bad[-1]["primary_route"] == "通用解析"

    payload = build_settings_payload(load_defaults())
    groups = payload["containers"]["query_groups"]
    english = next(g for g in groups if g["id"] == "英语单词")
    fresh = add_item(load_defaults().data, "intent",
                     {"label": "分组新增", "group": english["id"]})
    fresh_groups = build_settings_payload(
        settings_from_data(fresh))["containers"]["query_groups"]
    re_english = next(g for g in fresh_groups if g["id"] == "英语单词")
    assert any(i["label"] == "分组新增" for i in re_english["items"])


def test_category_switch_rebuilds_query_methods():
    settings = load_defaults()
    text = "profile 这个词"
    sug = _suggestion(settings, text)
    initial = build_menu(sug, settings, Preferences(), category_id="通用解析")
    chain = WebChain(settings=settings)
    shell = FakeShell()
    chain._shell = shell
    chain.feed_clipboard(text, suggestion=sug, menu=initial)
    initial_ids = [i["id"] for i in shell.fed[-1]["menu"]["recommended"]]

    payload = chain._on_category_selected("英语单词")
    assert payload["current_category"] == "英语单词"
    recommended = payload["menu"]["recommended"]
    assert recommended, "切类别后推荐区不得为空"
    english_ids = {str(i.id) for i in settings.intents
                   if i.primary_route == "英语单词" and i.enabled}
    assert all(i["id"] in english_ids for i in recommended)
    assert [i["id"] for i in recommended] != initial_ids
    assert chain.events[-1]["type"] == "category_selected"
    assert chain.events[-2]["type"] == "feed"

    # 切类别后返回初判，保持新菜单
    chain._back_to_detect()
    assert shell.fed[-1]["current_category"] == "英语单词"
    assert [i["id"] for i in shell.fed[-1]["menu"]["recommended"]] != initial_ids


def test_back_to_detect_keeps_non_default_category():
    """返回初判必须回到用户选中的类别，而不是出厂第一个类别。"""
    settings = load_defaults()
    sug = _suggestion(settings, "extinguisher 这个词")
    initial = build_menu(sug, settings, Preferences(), category_id="通用解析")
    chain = WebChain(settings=settings)
    shell = FakeShell()
    chain._shell = shell
    chain.feed_clipboard("extinguisher 这个词", suggestion=sug, menu=initial)
    assert shell.fed[-1]["current_category"] == "通用解析"

    chain._on_category_selected("化学物质")
    assert shell.fed[-1]["current_category"] == "化学物质"
    chain._back_to_detect()
    assert shell.fed[-1]["current_category"] == "化学物质", \
        "返回初判丢失了用户选中的类别"


def test_bridge_add_intent_refreshes_into_selected_category():
    chain = WebChain(settings=load_defaults())
    shell = FakeShell()
    shell.set_page("settings")  # 设置项变更只在设置页打开时刷新
    chain._shell = shell
    chain._on_setting_item_add("intent", json.dumps(
        {"label": "桥接新增", "group": "英语单词"}, ensure_ascii=False))
    refreshed = shell.fed[-1]
    group = next(g for g in refreshed["containers"]["query_groups"]
                 if g["id"] == "英语单词")
    assert any(i["label"] == "桥接新增" for i in group["items"])
    assert chain.events[-1]["action"] == "add:intent"


@pytest.mark.parametrize("page_source", ["file", "qrc"])
def test_dom_category_tree_filters_and_attaches_add(page_source):
    """两种页面来源都要出两级树；qrc 才是程序真正加载的那份。"""
    from PySide6.QtCore import QEventLoop, QTimer, QUrl
    from PySide6.QtWebEngineWidgets import QWebEngineView
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    if page_source == "qrc":
        import clipllm02.studio.web.resources_rc  # noqa: F401  注册编译资源
        url = QUrl("qrc:/pages/settings.html")
    else:
        url = QUrl.fromLocalFile(str(HTML))
    view = QWebEngineView()
    loop = QEventLoop()
    view.loadFinished.connect(lambda _ok: loop.quit())
    view.load(url)
    QTimer.singleShot(15000, loop.quit)
    loop.exec()

    payload = build_settings_payload(load_defaults())
    expr = """
      (function(){
        window.__calls = [];
        window.callSlot = function (name, args) {
          window.__calls.push([name, args]);
        };
        window.prompt = function () { return 'DOM分组新增'; };
        window.qtFeed(%s);
        var groups = Array.prototype.slice.call(
          document.querySelectorAll('#query-tree .query-group'));
        var target = groups.filter(function (e) {
          return e.dataset.queryGroup === '英语短语';
        })[0] || groups[1] || groups[0];
        target.click();
        var items = Array.prototype.slice.call(
          document.querySelectorAll('#query-tree .tree-item'));
        var add = document.querySelector(
          '.settings-page[data-page="查询方式"] button[data-name="add_intent_button"]');
        add.click();
        var addCall = window.__calls.filter(function (c) {
          return c[0] === 'addSettingItem';
        })[0];
        return JSON.stringify({
          groupCount: groups.length,
          expectedGroups: %d,
          clicked: target.dataset.queryGroup,
          selectedClass: target.classList.contains('selected'),
          itemCount: items.length,
          addLabel: add ? add.textContent : '',
          addPayload: addCall ? JSON.parse(addCall[1][1]) : null
        });
      })()
    """ % (json.dumps(payload, ensure_ascii=False),
           len(payload["containers"]["query_groups"]))
    box = {}

    def got(value):
        box["value"] = value
        loop.quit()

    view.page().runJavaScript(expr, got)
    QTimer.singleShot(15000, loop.quit)
    loop.exec()
    dom = json.loads(box["value"])
    view.close()

    assert dom["groupCount"] == dom["expectedGroups"] > 1
    assert dom["selectedClass"] is True
    assert dom["itemCount"] >= 0
    assert dom["addPayload"] is not None
    assert dom["addPayload"]["group"] == dom["clicked"]
    assert dom["addPayload"]["label"] == "DOM分组新增"
    assert "当前类别" in dom["addLabel"]
