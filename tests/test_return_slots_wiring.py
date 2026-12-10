# -*- coding: utf-8 -*-
"""票 46：返回值槽必须声明 result=str，否则 QWebChannel JS 侧 .then() 拿到 null。

红-绿契约：PySide6 的 QWebChannel 对未声明 result 的 @Slot 按 void 处理，
JS 调用返回的 Promise resolve 成 null。设置页的回填链全靠这四个槽的返回值。
"""
import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from PySide6.QtCore import QEventLoop, QTimer

from clipllm02.studio.web.bridge import PageBridge

# JS 侧会 await 的返回值槽 -> 必须返回 str
RETURN_SLOTS = ("snapshotSettings", "getSettingItem", "getRouteJson", "getDecisionJson")


def _qname(meta_method) -> str:
    """QMetaMethod.name() 返回 QByteArray，需 bytes() 再 decode。"""
    name = meta_method.name()
    return bytes(name).decode() if not isinstance(name, str) else name


def test_return_slots_declare_str_result():
    """四个返回值槽的 returnType 必须是 QString(str)，不能是 void(43)。"""
    meta = PageBridge.staticMetaObject
    found = {}
    for i in range(meta.methodCount()):
        m = meta.method(i)
        found[_qname(m)] = m.returnType()
    for slot in RETURN_SLOTS:
        rt = found.get(slot)
        assert rt is not None, f"{slot} 未注册为槽"
        assert rt != 43, (
            f"{slot} 的返回值槽未声明 result=str（returnType={rt}=void），"
            f"QWebChannel JS .then() 会拿到 null，导致设置页回填失效"
        )


def test_return_slots_qwebchannel_wire():
    """真机 QWebChannel：四个槽的 Promise 都应 resolve 出非空字符串。"""
    from PySide6.QtCore import QUrl
    from PySide6.QtWidgets import QApplication
    from PySide6.QtWebEngineWidgets import QWebEngineView
    from PySide6.QtWebChannel import QWebChannel

    app = QApplication.instance() or QApplication([])
    bridge = PageBridge()
    bridge.settings_provider = lambda: _fake_settings()
    view = QWebEngineView()
    ch = QWebChannel()
    ch.registerObject("bridge", bridge)
    view.page().setWebChannel(ch)
    html = """<!doctype html><html><body><script
      src="qrc:///qtwebchannel/qwebchannel.js"></script><script>
    new QWebChannel(qt.webChannelTransport,function(c){
      var b=c.objects.bridge, out={};
      b.snapshotSettings().then(function(t){out.snapshot=t;});
      b.getSettingItem('intent','general.freeform').then(function(t){out.item=t;});
      b.getRouteJson('LaTeX 公式').then(function(t){out.route=t;});
      b.getDecisionJson().then(function(t){out.decision=t;});
      window.__out=out; document.body.setAttribute('data-done','1');
    });
    </script></body></html>"""
    view.setHtml(html)
    for _ in range(30):
        app.processEvents()
        loop = QEventLoop()
        QTimer.singleShot(100, loop.quit)
        loop.exec()
        done = _js(view, "document.body.getAttribute('data-done')")
        if done == "1":
            break
    out = _js(view, "JSON.stringify(window.__out||{})")
    data = {}
    if isinstance(out, str):
        import json
        try:
            data = json.loads(out)
        except ValueError:
            data = {}
    for key in ("snapshot", "item", "route", "decision"):
        val = data.get(key)
        assert isinstance(val, str) and val.strip() and val != "null", (
            f"{key} 槽经 QWebChannel 返回了 {val!r}；应非空字符串"
        )
    view.deleteLater()


class _FakeSettings:
    data = {
        "intents": [{"id": "general.freeform", "label": "自定义",
                     "primary_route": None, "enabled": True}],
        "routes": {"LaTeX 公式": {"id": "LaTeX 公式", "label": "LaTeX 公式",
                                "query_type": "latex", "fields": ["title"],
                                "sections": {"title": "标题"}}},
        "decision_model_categories": {"英语单词": "英语单词，单个词"},
    }


def _fake_settings():
    return _FakeSettings()


def _js(view, expr, timeout_ms=3000):
    box = {}
    loop = QEventLoop()

    def done(v):
        box["v"] = v
        loop.quit()

    view.page().runJavaScript(expr, done)
    QTimer.singleShot(timeout_ms, loop.quit)
    loop.exec()
    return box.get("v")
