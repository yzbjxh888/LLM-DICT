"""顶栏搜索框（放大镜/回车）= 一次新查询，和复制一样回到初判页。

用户 2026-12-10 定案（覆盖旧的"放大镜走引擎下拉"决定）：
- 初判页与结果页的放大镜/回车语义一致，都走 requery → bridge.requestSearch
  → app.on_query_submitted → process_text + feed_clipboard，回到初判页选查询方式。
- 🌐 保留引擎联网搜索（webMenu），与放大镜区分。
"""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from pathlib import Path
from unittest.mock import MagicMock, patch

from PySide6.QtWidgets import QApplication

from clipllm02.settings import load_defaults
from clipllm02.studio.app import StudioApp

_APP = QApplication.instance() or QApplication([])
_PAGES = Path(__file__).resolve().parents[1] / "src/clipllm02/studio/web/pages"


def _html(name: str) -> str:
    return (_PAGES / f"{name}.html").read_text(encoding="utf-8")


def _requery_fn(html: str) -> str:
    i = html.find("window.requery = function")
    assert i >= 0, "缺少 window.requery 实现"
    return html[i:i + 500]


def test_both_pages_magnifier_and_enter_use_requery():
    for name in ("detect", "result"):
        html = _html(name)
        # 放大镜走 requery，不再走引擎下拉 webMenu。
        icon = html[html.find('id="icon-search"'):html.find('id="icon-search"') + 300]
        assert "requery" in icon and "webMenu" not in icon, (
            f"{name} 放大镜须走 requery，不再走 webMenu")
        # 回车同样走 requery。
        inp = html[html.find('id="search-input"'):html.find('id="search-input"') + 260]
        assert "Enter" in inp and "requery" in inp, f"{name} 回车须走 requery"
        # requery 实现取搜索框内容并调 requestSearch。
        fn = _requery_fn(html)
        assert "search-input" in fn, f"{name} requery 须取搜索框内容"
        assert "requestSearch" in fn, f"{name} requery 须调 requestSearch"


def test_web_button_still_uses_engine_dropdown():
    for name in ("detect", "result"):
        html = _html(name)
        web = html[html.find('id="icon-web"'):html.find('id="icon-web"') + 200]
        assert "webMenu" in web, f"{name} 🌐 须保留引擎联网搜索"


def test_query_submitted_feeds_detect_page_like_copy():
    """放大镜触发后必须把初判页喂回 WebShell，否则界面停在结果页看似无反应。"""
    app = StudioApp(load_defaults())
    try:
        app.web_chain = MagicMock()
        routed = ("suggestion", "menu")
        with patch.object(app, "process_text", return_value=routed) as pt:
            app.on_query_submitted("  textarea  ")
        pt.assert_called_once_with("  textarea  ", source="query_bar",
                                   force_dedup_bypass=True)
        app.web_chain.set_chart_image.assert_called_once_with(None)
        app.web_chain.feed_clipboard.assert_called_once_with(
            "  textarea  ", input_kind="text",
            suggestion="suggestion", menu="menu")
    finally:
        app.shutdown()


def test_query_submitted_blocked_does_not_feed_detect_page():
    """硬拦截/去重返回 None 时不得喂初判页（与复制路径守卫一致）。"""
    app = StudioApp(load_defaults())
    try:
        app.web_chain = MagicMock()
        with patch.object(app, "process_text", return_value=None):
            app.on_query_submitted("blocked")
        app.web_chain.feed_clipboard.assert_not_called()
    finally:
        app.shutdown()
