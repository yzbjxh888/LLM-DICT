"""设置页弹出卡片统一紧凑、字号不突兀。

三类弹窗：类别/规则编辑 .inline-editor、查询方式编辑 .intent-editor-panel、
字段设置 .field-modal（含字段选择/设计/有效模板视图）。
内边距与间距收紧；控件统一 12px（原先继承 body 的 14px，比 12px 标签大一号，
是"字号突兀"的主因），按钮压到 28px 高。规则只作用于 settings 页，
detect/result 的卡片与输入框不受影响。
"""
import json
from pathlib import Path

import pytest
from PySide6.QtCore import QEventLoop, QTimer, QUrl
from PySide6.QtWidgets import QApplication

ROOT = Path(__file__).resolve().parents[1]
CSS = (ROOT / "src/clipllm02/studio/web/pages/all-styles.css").read_text(encoding="utf-8")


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


def _result(raw):
    return json.loads(raw) if isinstance(raw, str) else raw


def test_css_rules_present():
    assert "body[data-page=\"settings\"] .inline-editor input," in CSS
    assert "body[data-page=\"settings\"] .intent-editor-panel input," in CSS
    assert "body[data-page=\"settings\"] .field-modal input," in CSS
    assert "body[data-page=\"settings\"] .field-modal button { min-height: 28px" in CSS
    assert ".field-modal h3 { margin: 0 0 8px; color: var(--ink); font-size: 13px; }" in CSS
    assert ".inline-editor { display: none; width: 100%; margin: 6px 0 10px; padding: 10px 12px;" in CSS
    assert ".intent-editor-panel { width: 100%; margin: 6px 0 10px; padding: 10px 12px;" in CSS
    assert ".field-modal > div { width: 100%; max-height: min(72vh, 760px); overflow: auto; padding: 12px;" in CSS
    assert ".advanced-box { display: none; margin: 6px 0 10px; }" in CSS
    assert ".advanced-box textarea { width: 100%; min-height: 120px;" in CSS
    # 不残留旧的突兀尺寸
    assert "font-size: 17px" not in CSS
    assert "margin: 8px 0 15px; padding: 16px 18px" not in CSS


def test_popovers_compact_in_real_dom(qapp):
    import clipllm02.studio.web.resources_rc  # noqa: F401  注册编译资源
    from clipllm02.studio.web.host import PAGE_URLS

    view = _load(PAGE_URLS["settings"])
    try:
        _js(view, """(() => {
          const host = document.getElementById('app');
          const ed = document.createElement('div'); ed.className = 'inline-editor open';
          ed.innerHTML = '<div class="inline-editor-heading">编辑类别</div>' +
            '<div class="control-row"><label>类别名</label><input type="text" value="英语短语"></div>' +
            '<div class="editor-actions"><button>取消</button><button class="primary">保存修改</button></div>';
          host.appendChild(ed);
          const panel = document.createElement('section'); panel.className = 'intent-editor-panel';
          panel.innerHTML = '<div class="intent-editor-head"><strong class="intent-editor-title">编辑：查询方式</strong>' +
            '<button class="intent-editor-close">收起</button></div>' +
            '<p class="intent-editor-hint">提示</p>' +
            '<div class="control-row"><label>名称</label><input type="text"></div>';
          host.appendChild(panel);
          const wrap = document.createElement('div'); wrap.className = 'field-modal open';
          const box = document.createElement('div');
          box.innerHTML = '<h3>新建字段</h3>' +
            '<div class="constraint-grid"><label>字段名</label><input type="text">' +
            '<label>写作要求</label><textarea rows="2"></textarea></div>' +
            '<div class="editor-actions"><button>取消</button><button>创建字段</button></div>';
          wrap.appendChild(box); host.appendChild(wrap);
          const fc = document.createElement('div'); fc.className = 'field-card'; fc.textContent = '字段';
          host.appendChild(fc);
          const adv = document.createElement('div'); adv.className = 'advanced-box open';
          adv.innerHTML = '<textarea rows="2"></textarea>';
          host.appendChild(adv);
          window.__probe = {ed: ed, panel: panel, box: box, fc: fc, adv: adv};
        })()""")
        r = _result(_js(view, """JSON.stringify((() => {
          const cs = el => getComputedStyle(el);
          const p = window.__probe;
          return {
            page: document.body.dataset.page,
            edPad: cs(p.ed).padding,
            edMargin: cs(p.ed).marginTop + ' ' + cs(p.ed).marginBottom,
            edHeadSize: cs(p.ed.querySelector('.inline-editor-heading')).fontSize,
            edInputSize: cs(p.ed.querySelector('input')).fontSize,
            edBtnH: cs(p.ed.querySelector('.editor-actions button')).minHeight,
            panelPad: cs(p.panel).padding,
            panelTitleSize: cs(p.panel.querySelector('.intent-editor-title')).fontSize,
            panelInputSize: cs(p.panel.querySelector('input')).fontSize,
            boxPad: cs(p.box).padding,
            h3Size: cs(p.box.querySelector('h3')).fontSize,
            fieldInputSize: cs(p.box.querySelector('input')).fontSize,
            textareaSize: cs(p.box.querySelector('textarea')).fontSize,
            fieldBtnH: cs(p.box.querySelector('.editor-actions button')).minHeight,
            fieldCardMinH: cs(p.fc).minHeight,
            advancedAreaMinH: cs(p.adv.querySelector('textarea')).minHeight,
            bodySize: cs(document.body).fontSize,
          };
        })())"""))
        assert r["page"] == "settings"
        assert r["edPad"] == "10px 12px", f"类别编辑内边距: {r['edPad']}"
        assert r["edMargin"] == "6px 10px", f"类别编辑外边距: {r['edMargin']}"
        assert r["edHeadSize"] == "12px", f"编辑类别标题: {r['edHeadSize']}"
        assert r["edInputSize"] == "12px", f"类别输入框字号: {r['edInputSize']}"
        assert r["edBtnH"] == "28px", f"弹窗按钮高度: {r['edBtnH']}"
        assert r["panelPad"] == "10px 12px", f"查询方式面板内边距: {r['panelPad']}"
        assert r["panelTitleSize"] == "12px", f"查询方式标题: {r['panelTitleSize']}"
        assert r["panelInputSize"] == "12px", f"查询方式输入框: {r['panelInputSize']}"
        assert r["boxPad"] == "12px", f"字段弹窗内边距: {r['boxPad']}"
        assert r["h3Size"] == "13px", f"字段弹窗标题: {r['h3Size']}"
        assert r["fieldInputSize"] == "12px", f"字段输入框: {r['fieldInputSize']}"
        assert r["textareaSize"] == "12px", f"字段 textarea: {r['textareaSize']}"
        assert r["fieldBtnH"] == "28px", f"字段弹窗按钮: {r['fieldBtnH']}"
        assert r["fieldCardMinH"] == "34px", f"字段卡片高度: {r['fieldCardMinH']}"
        assert r["advancedAreaMinH"] == "120px", f"高级编辑区高度: {r['advancedAreaMinH']}"
        assert r["bodySize"] == "14px", "body 字号本身不变"
    finally:
        view.close()


def test_other_pages_untouched(qapp):
    """设置页的紧凑/字号规则不污染结果页。"""
    from clipllm02.studio.web.host import PAGE_URLS

    view = _load(PAGE_URLS["result"])
    try:
        _js(view, """(() => {
          const box = document.createElement('div'); box.className = 'card';
          box.innerHTML = '<p>测试</p><input type="text">';
          document.body.appendChild(box);
        })()""")
        r = _result(_js(view, """JSON.stringify((() => {
          const card = document.querySelector('body > .card');
          return {
            page: document.body.dataset.page,
            inputSize: getComputedStyle(card.querySelector('input')).fontSize,
            cardDisplay: getComputedStyle(card).display,
          };
        })())"""))
        assert r["page"] == "result"
        assert r["inputSize"] == "14px", "结果页输入框仍继承 body 14px"
        assert r["cardDisplay"] != "flex", "结果页卡片未被设置页 flex 规则污染"
    finally:
        view.close()
