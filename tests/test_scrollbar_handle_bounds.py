"""三处真机回归：句柄贴窗口右缘可命中 / 设置页顶栏不出屏 / 无 backdrop-filter 抖动。

2026-12-10 真机复现的三个问题，纯文本断言测不到，必须用 WebEngine 量：
1. 滚动条占宽 10px → 右侧三手柄贴 clientWidth(=窗口-10)，elementFromPoint(右缘)=null；
   scrollbar-width:none 令 clientWidth==innerWidth 后三手柄全部命中。
2. static 顶栏在长内容滚到底时 top=-1252（关窗×一起出屏）；sticky top:0 修复。
3. sticky 底栏的 backdrop-filter 每帧重采样 → 滚动抖动；改用不透明背景后 blur=0。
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

SHORT_FEED = ("window.qtFeed({tabs:[],pages:["
              "{name:'外观',controls:[]},{name:'知识库',controls:[]}]})")

# 量：clientWidth vs innerWidth、三右侧手柄命中、顶栏 top、底栏 bottom、blur 数
PROBE = """JSON.stringify((()=>{
  const W=innerWidth,H=innerHeight,de=document.documentElement;
  const hit={};
  [['R',W-1,H/2],['TR',W-1,1],['BR',W-1,H-1]].forEach(function(p){
    const e=document.elementFromPoint(p[1],p[2]);
    hit[p[0]]=e?((e.className&&e.className.baseVal!==undefined)?e.className.baseVal:e.className)||e.tagName:null;});
  const g=id=>{const el=document.getElementById(id);if(!el)return null;
    const r=el.getBoundingClientRect();return {t:Math.round(r.top),b:Math.round(r.bottom)};};
  const blur=[...document.querySelectorAll('*')].filter(e=>{
    const b=getComputedStyle(e).backdropFilter;return b&&b!=='none';}).length;
  return {W:W,clientW:de.clientWidth,hit:hit,topbar:g('topbar'),actions:g('settings-actions'),
          blur:blur,scrollY:Math.round(scrollY),docH:de.scrollHeight};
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
        box["v"] = v
        loop.quit()

    view.page().runJavaScript(expr, done)
    QTimer.singleShot(10000, loop.quit)
    loop.exec()
    return box.get("v")


def _load(url, width, height):
    from PySide6.QtWebEngineWidgets import QWebEngineView

    view = QWebEngineView()
    view.resize(width, height)
    loop = QEventLoop()
    view.loadFinished.connect(lambda *_: loop.quit())
    view.load(QUrl(url))
    QTimer.singleShot(20000, loop.quit)
    loop.exec()
    return view


def _probe(view):
    r = _js(view, PROBE)
    return json.loads(r) if isinstance(r, str) else r


def test_css_locks_three_fixes():
    # 1. 不占宽滚动条 + 无 gutter（gutter 同样击穿手柄）
    assert "html { scrollbar-width: none; overflow-y: scroll; }" in CSS
    assert "scrollbar-gutter" not in CSS
    # 2. 设置页顶栏 sticky 固定
    assert "position: sticky" in CSS and "top: 0" in CSS
    assert "z-index: 1200" in CSS
    # 3. 设置页 sticky 底栏无 blur 抖动源（preview-nav 的 blur 不在词典三页里，不算）
    actions = CSS.split("#settings-actions {", 1)[1].split("}", 1)[0]
    assert "backdrop-filter" not in actions, \
        "设置页底栏 backdrop-filter 在 WebEngine 下造成滚动抖动，禁止使用"
    assert "backdrop-filter: blur(12px)" not in CSS


@pytest.mark.parametrize("size", [(1000, 700), (560, 500)])
def test_handles_hug_right_edge_and_hittable(qapp, size):
    """三页都要：窗口右缘/右上角/右下角命中的是 resize 手柄，不是 null。"""
    import clipllm02.studio.web.resources_rc  # noqa: F401
    from clipllm02.studio.web.host import PAGE_URLS

    for page in ("detect", "result", "settings"):
        view = _load(PAGE_URLS[page], *size)
        try:
            if page == "settings":
                _js(view, SHORT_FEED)
            p = _probe(view)
            assert p["clientW"] == p["W"], \
                f"{page} clientWidth 须等于 innerWidth（滚动条不占位）"
            for k in ("R", "TR", "BR"):
                assert p["hit"][k] is not None and "resize-edge" in str(p["hit"][k]), \
                    f"{page} {size} 右缘 {k} 未命中手柄：{p['hit'][k]}"
            assert p["blur"] == 0, f"{page} 不应有 backdrop-filter"
        finally:
            view.close()


@pytest.mark.parametrize("size", [(1000, 700), (560, 500)])
def test_settings_top_and_bottom_never_leave_screen(qapp, size):
    """长内容滚到底：顶栏 top>=0、底栏 bottom<=视口高，任何尺寸都不出屏。"""
    import clipllm02.studio.web.resources_rc  # noqa: F401
    from clipllm02.studio.web.host import PAGE_URLS

    view = _load(PAGE_URLS["settings"], *size)
    try:
        _js(view, SHORT_FEED)
        _js(view, "document.querySelector('.settings-page:not([hidden])')"
                  ".style.minHeight='2000px'")
        _js(view, "window.scrollTo(0, document.documentElement.scrollHeight)")
        p = _probe(view)
        assert p["scrollY"] > 0, "页面须确实滚动了"
        assert p["topbar"]["t"] >= 0, \
            f"顶栏滚出屏幕：top={p['topbar']['t']}"
        assert p["actions"]["b"] <= size[1] + 1, \
            f"底栏越出屏幕：bottom={p['actions']['b']} > {size[1]}"
    finally:
        view.close()
