"""设置页底栏功能键等宽、切标签位置稳定。

真机量到两处错落（2026-12-10）：
1. 三个主按钮按文字自适应宽度（取消 52 / 保存设置 76 / 确认 82px），
   宽度和中心点都不等，视觉错落；
2. 长内容页出现滚动条后底栏从 1400→1390px，按钮整体左移 10px，
   切换标签时位置漂移。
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
  const ids=['settings-reset','settings-cancel','settings-apply','settings-confirm'];
  const btns=ids.map(id=>{
    const r=document.getElementById(id).getBoundingClientRect();
    return {id, x:Math.round(r.x), w:Math.round(r.width), y:Math.round(r.y)};
  });
  return {buttons:btns,
          barW:Math.round(document.getElementById('settings-actions')
                          .getBoundingClientRect().width)};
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


def test_css_equal_width_and_stable_scrollbar():
    assert "html { scrollbar-width: none; overflow-y: scroll; }" in CSS, \
        "html 滚动条须不占布局宽：否则右侧三手柄贴 clientWidth 而非窗口右缘、点不到"
    # 回归：scrollbar-gutter:stable 会让 WebEngine 下最右侧三个缩放手柄
    # 命中失效（elementFromPoint=null），四边缩放整体报废，绝不可再用。
    assert "scrollbar-gutter" not in CSS, \
        "scrollbar-gutter 会击穿四边缩放手柄命中，禁止使用"
    assert "#settings-cancel, #settings-apply, #settings-confirm " \
           "{ min-width: 90px; }" in CSS, \
        "三个主操作须等宽"
    assert "min-width: 82px" not in CSS, \
        "旧的确认按钮 82px 自适应宽度须移除"


@pytest.mark.parametrize("size", [(1400, 900), (1000, 700)])
def test_footer_buttons_uniform_and_position_stable(qapp, size):
    import clipllm02.studio.web.resources_rc  # noqa: F401
    from clipllm02.studio.web.host import PAGE_URLS

    view = _load(PAGE_URLS["settings"], *size)
    try:
        _js(view, SHORT_FEED)
        short = _probe(view)
        # 长内容页：出现滚动条
        _js(view, "document.querySelector('.settings-page:not([hidden])')"
                  ".style.minHeight='1600px'")
        long_ = _probe(view)

        sb = {b["id"]: b for b in short["buttons"]}
        lb = {b["id"]: b for b in long_["buttons"]}
        main_ids = ["settings-cancel", "settings-apply", "settings-confirm"]

        widths = {sb[i]["w"] for i in main_ids}
        assert len(widths) == 1, f"三个主按钮须等宽，实际 {widths}"

        centers = [sb[i]["x"] + sb[i]["w"] / 2 for i in main_ids]
        gaps = [round(centers[k + 1] - centers[k]) for k in range(2)]
        assert gaps[0] == gaps[1], f"按钮中心须等距，实际 {gaps}"

        for i in ["settings-reset"] + main_ids:
            assert sb[i]["x"] == lb[i]["x"], \
                f"{i} 切到长内容标签后横向漂移：{sb[i]['x']}→{lb[i]['x']}"
            assert sb[i]["w"] == lb[i]["w"], \
                f"{i} 切到长内容标签后宽度变化"
        assert short["barW"] == long_["barW"], \
            f"底栏宽度须稳定：{short['barW']}→{long_['barW']}"
    finally:
        view.close()
