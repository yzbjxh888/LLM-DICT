"""设置页头部紧凑：隐藏 h1 大标题、顶栏独占首行使关窗×贴右上角、整个标签 chip（含×）隐藏。

只改表现层：DOM/桥接与 tabstrip.js 的 switchTab/closeTab 一律保留；
其它两页（detect/result）的标题与标签×不受影响。
"""
import json
from pathlib import Path

import pytest
from PySide6.QtCore import QEventLoop, QTimer, QUrl
from PySide6.QtWidgets import QApplication

ROOT = Path(__file__).resolve().parents[1]
PAGES = ROOT / "src/clipllm02/studio/web/pages"
CSS = (PAGES / "all-styles.css").read_text(encoding="utf-8")

TABS = [
    {"id": 0, "label": "查询 1", "active": True},
    {"id": 1, "label": "查询 2", "active": False},
]


@pytest.fixture(scope="module")
def qapp():
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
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


def _load(url):
    from PySide6.QtWebEngineWidgets import QWebEngineView

    view = QWebEngineView()
    loop = QEventLoop()
    view.loadFinished.connect(lambda _ok: loop.quit())
    view.load(QUrl(url))
    QTimer.singleShot(20000, loop.quit)
    loop.exec()
    return view


def test_compact_rules_present():
    assert 'body[data-page="settings"] #app > h1 { display: none; }' in CSS
    # 顶栏块改为多行（新增 sticky top:0 固定，防止长内容滚出屏幕）；
    # 锁定 grid-area 仍在，且新增的固定属性由 test_scrollbar_handle_bounds 覆盖。
    topbar = CSS.split('body[data-page="settings"] #app > #topbar {', 1)[1].split("}", 1)[0]
    assert "grid-area: title" in topbar
    assert "position: sticky" in topbar and "top: 0" in topbar
    assert 'body[data-page="settings"] #tabstrip .tab-close { display: none; }' in CSS
    assert 'body[data-page="settings"] #tabstrip .tab-chip { display: none; }' in CSS
    # 原规则块不动：两个叉的尺寸/颜色契约仍由全局规则提供。
    assert "min-width: 18px" in CSS
    assert ".topbar-close:hover, .tab-close:hover" in CSS


def test_settings_header_dom(qapp):
    import clipllm02.studio.web.resources_rc  # noqa: F401  注册编译资源
    from clipllm02.studio.web.host import PAGE_URLS

    view = _load(PAGE_URLS["settings"])
    try:
        _js(view, "window.renderTabstrip(%s)" % json.dumps(TABS, ensure_ascii=False))
        r = _js(view, """JSON.stringify((() => {
          const h1 = document.querySelector('#app > h1');
          const bar = document.querySelector('#app > #topbar');
          const close = document.querySelector('#topbar-close');
          const tabClose = document.querySelector('#tabstrip .tab-close');
          const chip = document.querySelector('#tabstrip .tab-chip');
          const appBox = document.querySelector('#app').getBoundingClientRect();
          const barBox = bar.getBoundingClientRect();
          const closeBox = close.getBoundingClientRect();
          return {
            h1: getComputedStyle(h1).display,
            barArea: getComputedStyle(bar).gridArea,
            barTop: barBox.top,
            appTop: appBox.top,
            barWidth: barBox.width,
            appWidth: appBox.width,
            tabClose: getComputedStyle(tabClose).display,
            chipDisplay: getComputedStyle(chip).display,
            closeDisplay: getComputedStyle(close).display,
            closeRightGap: appBox.right - closeBox.right,
            chipCount: document.querySelectorAll('#tabstrip .tab-chip').length,
          };
        })())""")
        if isinstance(r, str):
            r = json.loads(r)
        assert r["h1"] == "none", f"h1 应隐藏，实际 {r['h1']}"
        assert r["tabClose"] == "none", f"设置页标签×应隐藏，实际 {r['tabClose']}"
        assert r["chipDisplay"] == "none", f"设置页整个标签 chip 应隐藏，实际 {r['chipDisplay']}"
        assert r["closeDisplay"] != "none", "关窗×须保留可见"
        assert "title" in r["barArea"], f"顶栏应占 title 行，实际 {r['barArea']}"
        assert r["barTop"] - r["appTop"] < 60, "顶栏应在首行（紧凑）"
        assert abs(r["barWidth"] - r["appWidth"]) < 100, "顶栏应横跨内容区宽度"
        assert r["closeRightGap"] < 60, f"关窗×应贴右上角，实际 gap={r['closeRightGap']}"
        assert r["chipCount"] == 2, "两个标签仍在（DOM 保留）"
    finally:
        view.close()


def test_other_pages_keep_tab_close(qapp):
    from clipllm02.studio.web.host import PAGE_URLS

    for page in ("detect", "result"):
        view = _load(PAGE_URLS[page])
        try:
            _js(view, "window.renderTabstrip(%s)" % json.dumps(TABS, ensure_ascii=False))
            r = _js(view, """JSON.stringify((() => ({
              tabClose: getComputedStyle(document.querySelector('#tabstrip .tab-close')).display
            }))())""")
            if isinstance(r, str):
                r = json.loads(r)
            assert r["tabClose"] != "none", f"{page} 标签×须保留"
        finally:
            view.close()
