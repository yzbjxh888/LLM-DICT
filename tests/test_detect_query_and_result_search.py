"""初判页查询框反映真实查询内容 + 结果页选中文本搜索（下拉多引擎）。

- detect.html 顶部输入框必须 value=本次查询内容（不是灰字 profile），
  地球下拉/加号据此检索真实内容。
- result.html 地球按钮（乙）+ 选中文本右键菜单（甲）：
  取 window.getSelection() 调 bridge.searchProviders 列引擎，选中调
  requestWebSearch(id, text)；加号调 requestNewTab。放大镜（在结果中检索）
  因实际是重查大模型、无效，已移除。
- 桥接信号 app.py 已接后端，这里只钉页面层入口。
"""
from __future__ import annotations

import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parents[1]
PAGES = ROOT / "src" / "clipllm02" / "studio" / "web" / "pages"


class TestDetectQueryBox:
    def test_payload_carries_search_text(self):
        from clipllm02.studio.web.chain import build_detect_payload
        payload = build_detect_payload("高斯积分公式 ∫e^{-x^2}dx", input_kind="text")
        assert payload.get("search_text") == "高斯积分公式 ∫e^{-x^2}dx"

    def test_detect_feed_sets_input_value_not_placeholder(self):
        html = (PAGES / "detect.html").read_text(encoding="utf-8")
        # qtFeed 必须把 search_text 写进 value，真实反映查询内容
        assert "search.value" in html, "初判页未把查询内容写入输入框 value"
        assert "data.search_text" in html, "初判页未消费 payload 的 search_text"


class TestResultSelectionSearch:
    @pytest.fixture(scope="class")
    @classmethod
    def html(cls):
        return (PAGES / "result.html").read_text(encoding="utf-8")

    def test_result_has_search_buttons(self, html):
        # 票 55：放大镜"选词检索"（重查大模型、无效）移除；
        # 地球改多引擎下拉，加号保留。
        assert 'id="result-search"' not in html
        assert 'id="result-web"' in html
        assert 'id="result-newtab"' in html
        assert "showWebMenu" in html
        assert "searchProviders" in html
        assert "requestWebSearch" in html
        assert "requestNewTab" in html

    def test_result_has_context_menu(self, html):
        assert "contextmenu" in html, "结果页无右键菜单"
        assert "getSelection" in html, "未取选中文本"

    def test_selection_helper_guards_empty(self, html):
        # 取选中文本必须去空白，空时不发请求
        assert "window.getSelection()" in html
        assert ".toString()" in html
        assert ".trim()" in html
        assert "if (!text) { return; }" in html
