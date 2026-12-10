"""搜索引擎下拉（甲）：🌐 列出设置页启用的全部引擎；删掉无效的"在结果中检索"。

- bridge.searchProviders() 是返回值槽，实时从 settings 读启用引擎 id/label；
  设置页增删改后下一次调用即反映，不做前端缓存。
- detect.html / result.html 的 🌐 改为弹引擎菜单；选中调 requestWebSearch(id, text)。
- 放大镜（在当前内容里检索 -> process_text 重查大模型）从两页彻底移除。
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

PAGES = Path(__file__).resolve().parents[1] / "src/clipllm02/studio/web/pages"


class _Provider:
    def __init__(self, pid, label):
        self.id = pid
        self.label = label


class _Settings:
    def __init__(self, providers):
        self._providers = providers

    def enabled_search_providers(self, contexts):
        return tuple(self._providers)


@pytest.fixture
def bridge():
    from clipllm02.studio.web.bridge import PageBridge
    b = PageBridge()
    b.settings_provider = lambda: _Settings([
        _Provider("baidu", "百度"),
        _Provider("google", "Google"),
        _Provider("baike", "百度百科"),
    ])
    return b


def test_search_providers_slot_returns_enabled_id_label(bridge):
    data = json.loads(bridge.searchProviders())
    assert data == [
        {"id": "baidu", "label": "百度"},
        {"id": "google", "label": "Google"},
        {"id": "baike", "label": "百度百科"},
    ]


def test_search_providers_slot_empty_when_no_settings():
    from clipllm02.studio.web.bridge import PageBridge
    b = PageBridge()  # settings_provider 未注入
    assert json.loads(b.searchProviders()) == []


# --- 页面层：引擎菜单存在、放大镜内嵌且走引擎下拉 -------------------------

def test_detect_uses_dropdown_and_drops_magnifier():
    html = (PAGES / "detect.html").read_text(encoding="utf-8")
    assert "searchProviders" in html, "初判页未取引擎列表"
    assert "showWebMenu" in html, "初判页无引擎下拉菜单"
    # 🌐 改内联 SVG 线性描边图标（去掉 ▾ 三角），仍走引擎下拉。
    assert 'id="icon-web"' in html, "联网搜索按钮须保留"
    web = html[html.find('id="icon-web"'):html.find('id="icon-web"') + 400]
    assert "<svg" in web and "stroke=" in web, "🌐 需内联 SVG 描边图标"
    assert "webMenu" in web, "🌐 须走引擎下拉 webMenu"
    assert "▾" not in web, "🌐 不应再有 ▾ 三角"
    # 放大镜改为「新查询=重新复制初判+查询路由」：走 bridge.requestSearch，
    # 与 🌐 的引擎下拉 webMenu 区分（用户 2026-12-10 定案：初判页/结果页一致）。
    assert 'id="icon-search"' in html, "放大镜需内嵌在搜索框内（icon-search）"
    assert 'id="search-box"' in html, "放大镜需在 search-box 容器内"
    icon_block = html[html.find('id="icon-search"'):html.find('id="icon-search"') + 300]
    assert "requery" in icon_block and "webMenu" not in icon_block, \
        "初判页放大镜须走 requery（重新初判路由），不再走引擎下拉 webMenu"
    assert "window.requery" in html, "初判页缺少 requery 实现"
    fn = html[html.find("window.requery = function"):]
    assert "requestSearch" in fn[:400], "requery 须调 requestSearch 回到初判页"


def test_result_uses_dropdown_and_drops_magnifier():
    html = (PAGES / "result.html").read_text(encoding="utf-8")
    assert "searchProviders" in html, "结果页未取引擎列表"
    assert "showWebMenu" in html, "结果页无引擎下拉菜单"
    assert 'id="result-web"' in html, "结果页联网搜索按钮须保留"
    web = html[html.find('id="result-web"'):html.find('id="result-web"') + 400]
    assert "<svg" in web and "stroke=" in web, "🌐 需内联 SVG 描边图标"
    assert "▾" not in web, "🌐 不应再有 ▾ 三角"
    assert 'id="result-search"' not in html, "结果页'选词检索'按钮未移除"
    assert "在结果中检索" not in html, "右键菜单仍有无效的'在结果中检索'"
    # 放大镜改为「重新复制初判+查询路由」：走 bridge.requestSearch，
    # 与 🌐 的引擎下拉 webMenu 区分（用户 2026-12-10 定案）。
    assert "requestSearch" in html, "结果页放大镜须走 requestSearch 重新初判路由"
    assert "window.requery" in html, "结果页缺少 requery 重新查询实现"


def test_both_pages_select_engine_by_id():
    for name in ("detect.html", "result.html"):
        html = (PAGES / name).read_text(encoding="utf-8")
        assert "requestWebSearch(p.id" in html or "requestWebSearch(provider.id" in html, \
            f"{name} 未按所选引擎 id 发起搜索"
