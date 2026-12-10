"""设置页底栏对齐：九个标签共用 DOM，切标签只切 hidden，内容长短不一。

短内容页（外观/知识库）此前 #app 只有内容高度、无滚动范围，sticky 底栏停在
文档流末尾，窗口底部留大片空白。现在 #app 撑满视口、content 行吃剩余高度，
actions 自然落在窗口底部；长内容页保持 sticky 贴底行为。
"""
import json
import os
from pathlib import Path

import pytest
from PySide6.QtCore import QEventLoop, QTimer, QUrl
from PySide6.QtWidgets import QApplication

ROOT = Path(__file__).resolve().parents[1]
PAGES = ROOT / "src/clipllm02/studio/web/pages"
CSS = (PAGES / "all-styles.css").read_text(encoding="utf-8")

SHORT_FEED = (
    "window.qtFeed({tabs:[],pages:["
    "{name:'外观',controls:[]},{name:'知识库',controls:[]}]})"
)
PROBE = """JSON.stringify((()=>{
  const a=document.querySelector('#settings-actions');
  const ap=document.querySelector('#app');
  const ab=a.getBoundingClientRect();
  return {
    innerHeight: innerHeight,
    docH: document.documentElement.scrollHeight,
    appH: ap.getBoundingClientRect().height,
    actionsBottom: ab.bottom,
    gapToWindow: innerHeight - ab.bottom,
    position: getComputedStyle(a).position,
    appMinHeight: getComputedStyle(ap).minHeight,
    rows: getComputedStyle(ap).gridTemplateRows
  };
})())"""


@pytest.fixture(scope="module")
def qapp():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    os.environ.setdefault("QTWEBENGINE_DISABLE_SANDBOX", "1")
    return QApplication.instance() or QApplication([])


def _js(view, expr):
    box = {}
    loop = QEventLoop()

    def done(v):
        box["value"] = v
        loop.quit()

    view.page().runJavaScript(expr, done)
    QTimer.singleShot(10000, loop.quit)
    loop.exec()
    return box.get("value")


def _load(url, width, height):
    from PySide6.QtWebEngineWidgets import QWebEngineView

    view = QWebEngineView()
    view.resize(width, height)
    loop = QEventLoop()
    view.loadFinished.connect(lambda _ok: loop.quit())
    view.load(QUrl(url))
    QTimer.singleShot(20000, loop.quit)
    loop.exec()
    return view


def _probe(view):
    r = _js(view, PROBE)
    return json.loads(r) if isinstance(r, str) else r


def test_css_pins_actions_to_viewport_bottom():
    block = CSS.split('body[data-page="settings"] #app {', 1)[1].split("}", 1)[0]
    assert "min-height: 100vh" in block, "设置页 #app 须撑满视口"
    assert "grid-template-rows: auto auto minmax(0, 1fr) 0 auto" in block, \
        "content 行须吃掉剩余高度，把 actions 行推到底"
    assert "align-content: stretch" in block, \
        "行伸缩须开启，否则 1fr 行不伸展"
    assert "grid-template-rows: auto auto auto minmax(0, 1fr) 0 auto" in CSS, \
        "窄屏 6 行布局须同步补 rows"
    actions = CSS.split("#settings-actions {", 1)[1].split("}", 1)[0]
    assert "position: sticky" in actions and "bottom: 0" in actions, \
        "长内容页仍须 sticky 贴底"


@pytest.mark.parametrize("size", [(1400, 900), (1400, 400), (800, 900), (600, 500)])
def test_short_page_footer_touches_window_bottom(qapp, size):
    import clipllm02.studio.web.resources_rc  # noqa: F401
    from clipllm02.studio.web.host import PAGE_URLS

    view = _load(PAGE_URLS["settings"], *size)
    try:
        _js(view, SHORT_FEED)
        r = _probe(view)
        assert r["gapToWindow"] <= 1, \
            f"{size} 短内容页底栏离窗口底 {r['gapToWindow']}px"
        assert r["docH"] == r["innerHeight"], \
            f"{size} 短内容页不应产生滚动（docH={r['docH']}）"
        assert abs(r["appH"] - r["innerHeight"]) <= 1, \
            f"{size} #app 应撑满视口（appH={r['appH']}）"
        assert r["position"] == "sticky", "底栏悬浮行为须保留"
    finally:
        view.close()


def test_long_page_keeps_sticky_footer(qapp):
    import clipllm02.studio.web.resources_rc  # noqa: F401
    from clipllm02.studio.web.host import PAGE_URLS

    view = _load(PAGE_URLS["settings"], 1400, 900)
    try:
        _js(view, SHORT_FEED)
        _js(view, "document.querySelector('.settings-page:not([hidden])')"
                ".style.minHeight='1600px'")
        r = _probe(view)
        assert r["gapToWindow"] <= 1, \
            f"长内容页底栏应仍贴窗口底，实际 {r['gapToWindow']}px"
        assert r["docH"] > r["innerHeight"], "长内容页应可滚动"
        assert r["appH"] > r["innerHeight"], "#app 应随内容增高"
    finally:
        view.close()
