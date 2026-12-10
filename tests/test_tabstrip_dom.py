"""甲方案第二票：三页网页自画标签行的 DOM 集成测试。

用真 qrc 页面 + runJavaScript 验证：
- 三页都有 #tabstrip 容器、都引用 tabstrip.js
- renderTabstrip 画出标签 chip，激活态正确
- 点标签调 bridge.switchTab(sid)，点红叉调 bridge.closeTab(sid)
"""
import json
from pathlib import Path

import pytest
from PySide6.QtCore import QEventLoop, QTimer, QUrl
from PySide6.QtWidgets import QApplication

ROOT = Path(__file__).resolve().parents[1]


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


def _load(page_url):
    from PySide6.QtWebEngineWidgets import QWebEngineView
    view = QWebEngineView()
    loop = QEventLoop()
    view.loadFinished.connect(lambda _ok: loop.quit())
    view.load(QUrl(page_url))
    QTimer.singleShot(20000, loop.quit)
    loop.exec()
    return view


TABS = [
    {"id": 0, "label": "高斯积分", "active": True},
    {"id": 1, "label": "纳维斯托克斯", "active": False},
]


@pytest.mark.parametrize("page", ["detect", "result", "settings"])
def test_page_has_tabstrip_and_renderer(qapp, page):
    from clipllm02.studio.web.host import PAGE_URLS
    text = Path(ROOT / "src/clipllm02/studio/web/pages" / f"{page}.html").read_text(encoding="utf-8")
    assert 'id="tabstrip"' in text, f"{page} 缺标签行容器"
    assert "tabstrip.js" in text, f"{page} 未引用标签行脚本"
    assert "renderTabstrip" in text, f"{page} qtFeed 未调标签行渲染"


@pytest.mark.parametrize("page", ["detect", "result", "settings"])
def test_render_tabstrip_draws_chips(qapp, page):
    from clipllm02.studio.web.host import PAGE_URLS
    view = _load(PAGE_URLS[page])
    try:
        _js(view, "window.renderTabstrip(%s)" % json.dumps(TABS, ensure_ascii=False))
        n = _js(view, "document.querySelectorAll('#tabstrip .tab-chip').length")
        assert n == 2, f"{page} 应画出两个标签 chip，实际 {n}"
        active = _js(view, "document.querySelectorAll('#tabstrip .tab-chip.is-active').length")
        assert active == 1, f"{page} 应恰好一个激活标签"
        first_label = _js(view, "document.querySelector('#tabstrip .tab-label').textContent")
        assert first_label == "高斯积分", f"{page} 标签名错误: {first_label}"
    finally:
        view.close()


def test_chip_click_calls_bridge(qapp):
    from clipllm02.studio.web.host import PAGE_URLS
    view = _load(PAGE_URLS["detect"])
    try:
        # 用 mock bridge 覆盖，记录调用
        _js(view, """
          window.__calls = [];
          window.bridge = {
            switchTab: function(i){ window.__calls.push(['switch', i]); },
            closeTab: function(i){ window.__calls.push(['close', i]); }
          };
          window.renderTabstrip(%s);
        """ % json.dumps(TABS, ensure_ascii=False))
        # 点第二个标签的 label → switchTab(1)
        _js(view, "document.querySelectorAll('#tabstrip .tab-label')[1].click()")
        # 点第一个标签的 close → closeTab(0)
        _js(view, "document.querySelectorAll('#tabstrip .tab-close')[0].click()")
        import json as _json
        raw = _js(view, "JSON.stringify(window.__calls)")
        calls = _json.loads(raw) if isinstance(raw, str) else (raw or [])
        assert ["switch", 1] in calls, f"点标签应调 switchTab(1), 实际 {calls}"
        assert ["close", 0] in calls, f"点红叉应调 closeTab(0), 实际 {calls}"
    finally:
        view.close()
