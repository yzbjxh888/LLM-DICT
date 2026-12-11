"""票30 页面层：三页 HTML 的 QWebEngine 承载 + 通用渲染容器。

系统层（剪贴板 XFixes / 全局 Esc / 中文输入 / 窗口调节 / 托盘）不在此文件，
全部照搬基准、一行不改。这里只做页面层：真 HTML、沙箱、数据通道、容器。
"""
from __future__ import annotations

import json
from pathlib import Path

from PySide6.QtCore import (QByteArray, QCoreApplication, QEventLoop, QFile,
                            QRect, QSettings, Qt, QTimer, QUrl)
from PySide6.QtGui import QCursor, QGuiApplication, QKeySequence, QShortcut
from PySide6.QtWebChannel import QWebChannel
from PySide6.QtWebEngineCore import QWebEnginePage
from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtWidgets import QStackedWidget, QTabBar, QVBoxLayout, QWidget

from . import resources_rc  # noqa: F401  -- 注册 qrc:/ 资源
from ...desktop import x11_state
from ..config import DEFAULT_HOTKEYS
from .bridge import PageBridge
from .sandbox import (DEFAULT_POLICY, QrcOnlyInterceptor, apply_to_settings,
                      describe, install_chromium_flags)
from .whitelist import library_urls

# 必须在 QApplication 创建前设置；模块导入发生在构造窗口之前。
install_chromium_flags()

PAGE_URLS = {
    "detect": "qrc:/pages/detect.html",
    "result": "qrc:/pages/result.html",
    "settings": "qrc:/pages/settings.html",
}
DOM_MARKERS = {
    "detect": 'data-marker="detect-page-ready"',
    "result": 'data-marker="result-page-ready"',
    "settings": 'data-marker="settings-page-ready"',
}
CONTAINER_URL = "qrc:/pages/container.html"


def _run_js(page: QWebEnginePage, expr: str, timeout_ms: int = 20000):
    """同步取 runJavaScript 的返回值（验收脚本/探针用）。"""
    box: dict = {}
    loop = QEventLoop()

    def done(value):
        box["value"] = value
        loop.quit()

    page.runJavaScript(expr, done)
    QTimer.singleShot(timeout_ms, loop.quit)
    loop.exec()
    return box.get("value")


def _run_js_async(page: QWebEnginePage, expr: str) -> None:
    """fire-and-forget：喂数据/渲染只投递，不新建 QEventLoop 同步等待。

    需要返回值的探针/测试继续用 _run_js；两条路径不要混用。
    """
    page.runJavaScript(expr)


def _inject_libraries(page: QWebEnginePage, urls, injected: set[str] | None = None) -> None:
    """把白名单库源码注入当前页面；qrc 子资源在本环境不触发脚本加载。"""
    for url in urls or ():
        if injected is not None and url in injected:
            continue
        handle = QFile(str(url).replace("qrc:/", ":/", 1))
        if not handle.open(QFile.OpenModeFlag.ReadOnly):
            continue
        source = bytes(handle.readAll()).decode("utf-8")
        handle.close()
        _run_js_async(page, source)
        if injected is not None:
            injected.add(str(url))


def rewrite_katex_font_urls(css: str) -> str:
    """把 KaTeX CSS 里的相对字体路径改写成绝对 qrc 路径。

    CSS 经 <style> 注入到 result.html(qrc:/pages/)，相对 url(fonts/X) 会被
    解析成 qrc:/pages/fonts/X；字体实际注册在 qrc:/vendor/fonts/X，故必须改写。
    """
    import re as _re
    return _re.sub(r"url\(fonts/([^)]+)\)", r"url(qrc:/vendor/fonts/\1)", css)


def _inject_katex(page: QWebEnginePage, injected: set[str]) -> None:
    """结果页公式真排版：注入 KaTeX 的 JS 源码 + CSS 样式。

    qrc 子资源在本环境不触发 <script src>/<link>，只能读源码注入：
    - JS 直接执行源码，暴露 window.katex（renderMath 依赖它）。
    - CSS 包成 <style> 插进 head（innerHTML 插入 style 标签会生效）。
    用 injected 去重，换页时 set_page 会清空该集合。
    """
    if "__katex__" in injected:
        return
    js = QFile(":/vendor/katex.min.js")
    css = QFile(":/vendor/katex.min.css")
    if not js.open(QFile.OpenModeFlag.ReadOnly):
        return
    js_src = bytes(js.readAll()).decode("utf-8")
    js.close()
    css_src = ""
    if css.open(QFile.OpenModeFlag.ReadOnly):
        css_src = bytes(css.readAll()).decode("utf-8")
        css.close()
        # CSS 注入到 qrc:/pages/result.html，相对字体路径必须改写成绝对 qrc 路径。
        css_src = rewrite_katex_font_urls(css_src)
    _run_js_async(page, js_src)
    _run_js_async(page,
                  "if(!document.getElementById('katex-css')){"
                  "var s=document.createElement('style');s.id='katex-css';"
                  "s.textContent=" + json.dumps(css_src, ensure_ascii=False) + ";"
                  "document.head.appendChild(s);}")
    injected.add("__katex__")


def _load_async(page_view: QWebEngineView, url: str) -> None:
    """fire-and-forget 加载页面：不建 QEventLoop、不同步等 loadFinished。

    页面就绪由 bridge.pageReady 信号 → _on_page_ready → _waiting 队列处理，
    feed 在数据早到时也会入队等报到后 flush，故同步等待本就是多余的。
    WebShell 的开新会话/换页必须走这条：真机 xcb 下 _load 的嵌套事件循环
    里页面报到会触发建/关会话、把 view deleteLater，loadFinished 永不返回，
    只能干等 20s 超时——表现为开标签卡顿、当前页滚轮失效。
    RenderContainer 构造后要立即 render/js，仍需同步 _load，不要改成这个。
    """
    page_view.load(QUrl(url))


def _load(page_view: QWebEngineView, url: str) -> None:
    """同步加载（仅 RenderContainer 等"加载完立刻用"的场景用）。

    WebShell 的多会话开/换页一律用 _load_async，别再走这里的嵌套循环。
    """
    loop = QEventLoop()

    def done(_ok):
        loop.quit()

    page_view.loadFinished.connect(done)
    page_view.load(QUrl(url))
    QTimer.singleShot(20000, loop.quit)
    loop.exec()
    # 真机 xcb 下嵌套事件循环里页面报到可能触发建/关会话，view 的底层 C++
    # 对象届时可能已被 deleteLater；disconnect 一个已删对象会抛 RuntimeError，
    # 不能让它炸掉新会话构造（首个会话构造期会连带整个 WebShell 起不来）。
    try:
        page_view.loadFinished.disconnect(done)
    except RuntimeError:
        pass


class ShellWebView(QWebEngineView):
    """票 37：Chromium 抢走键盘焦点时，把 Esc 转发给顶层 WebShell。

    借鉴 eleviewer web_panel.py:208-244：QWebEngineView 不把 Esc 交给外层
    QWidget，必须在 view 层 override 再 sendEvent 到 window()。
    """

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            QCoreApplication.sendEvent(self.window(), event)
            return
        super().keyPressEvent(event)


class _WebSession:
    """票 A：一个标签会话的完整状态：三页 view / channel / bridge / 页面状态。

    QWebEngineView 隐藏后 DOM 仍在，所以每个会话为 detect/result/settings
    三页各留一个独立 view（首次切到时懒加载），切走再回来时浏览器自然保留
    该页的渲染结果、滚动位置和追问历史——三页互不干扰。三页共用一个
    QWebChannel bridge：JS 只调用槽/发信号、feed 靠定向 runJavaScript，
    共享不会串数据（见 probe_multichannel 验证）。
    """

    __slots__ = ("id", "views", "extra_interceptors", "channel", "bridge",
                 "page_name", "waiting", "libs_injected", "interceptor", "label")

    def __init__(self, sid: int, view: ShellWebView, channel: QWebChannel,
                 bridge: PageBridge, interceptor):
        self.id = sid
        self.views: dict[str, ShellWebView] = {"detect": view}
        self.extra_interceptors: list = []   # result/settings 的拦截器保活
        self.channel = channel
        self.bridge = bridge
        self.page_name = "detect"
        self.waiting: dict[str, list[dict]] = {}
        # 按页隔离库注入状态：各页是独立 JS 上下文，回切时不能重复注入。
        self.libs_injected: dict[str, set[str]] = {}
        self.interceptor = interceptor
        # 会话标签名：由喂进来的查询文本生成；空时用"查询 N"兜底。
        self.label = ""

    @property
    def view(self) -> ShellWebView:
        """当前页的 view；别名给 shell.view 与全套 feed/js 路径零改动。"""
        return self.views.get(self.page_name) or next(iter(self.views.values()))

    @view.setter
    def view(self, value: ShellWebView) -> None:
        self.views[self.page_name] = value


def default_geometry_settings() -> QSettings:
    """票 38：窗口几何的默认落盘位置（QSettings，0 网络、不碰用户 Key）。"""
    return QSettings("clip-llm02", "WebShell")


class WebShell(QWidget):
    """三页 HTML 的 QWebEngine 承载壳。"""

    def __init__(self, *, bridge: PageBridge | None = None,
                 policy=DEFAULT_POLICY, parent=None, geometry_settings=None):
        super().__init__(parent)
        self.policy = policy
        # 票 36：正经标题（保留给无障碍/诊断），但窗口无边框——系统标题栏
        # 由网页顶栏取代（拖动条 + 关闭 ×）。铁律：窗口标志只在构造时设一次，
        # 绝不能运行时 setWindowFlags（会重建 X 窗口、引发闪烁/fcitx 重置）。
        self.setWindowTitle("clip-llm 释")
        self.setWindowFlags(self.windowFlags() | Qt.FramelessWindowHint)
        self._bridge_seeded = bridge          # 首会话复用 chain 传入的 bridge
        self.setObjectName("webShell")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        # 票 38：无历史几何时给一个能容纳目标图各区的默认尺寸；
        # 下面 restoreGeometry 会覆盖它，故不影响记忆恢复。
        self.resize(1100, 720)
        # 票 A-4：可见多标签栏。QStackedWidget 只负责堆叠 view，用户要靠这排
        # 标签新建/切换/关闭会话，实现「读到一半开新标签对照」。
        self._tab_bar = QTabBar(self)
        self._tab_bar.setTabsClosable(True)
        self._tab_bar.setDocumentMode(True)
        self._tab_bar.currentChanged.connect(self._on_tab_changed)
        self._tab_bar.tabCloseRequested.connect(self._on_tab_close)
        # 甲方案：标签行改由网页顶栏自绘（输入框与红叉同一行）。QTabBar 对象
        # 与 _sync_tabbar 的全部状态逻辑保留（切换/关闭/快捷键/测试访问器照旧），
        # 只是不再显示；网页通过 dataFed 的 tabs 字段渲染同款标签行。
        self._tab_bar.hide()
        layout.addWidget(self._tab_bar)
        self._stack = QStackedWidget(self)
        layout.addWidget(self._stack)
        self._sessions: dict[int, _WebSession] = {}
        self._tab_sids: list[int] = []   # tab index -> session id
        self._next_session_id = 0
        self._active_id = self._make_session(self._bridge_seeded)
        self._sync_tabbar()

        self._geometry_settings = (geometry_settings
                                   if geometry_settings is not None
                                   else default_geometry_settings())
        stored = self._geometry_settings.value("geometry", QByteArray())
        if isinstance(stored, QByteArray) and not stored.isEmpty():
            self.restoreGeometry(stored)
            # 票 40：损坏/极小几何（曾存下 63x2 负坐标）会让真入口变成空窗。
            # 合法几何仍按字节原样恢复，这里只兜底异常值。
            if self.width() < 320 or self.height() < 240:
                self.resize(1100, 720)
            if self.x() < 0 or self.y() < 0:
                self.move(80, 80)

        # 票 36 后真正显示的是本壳，原生 ResizableWindow 一直隐藏，它的
        # _flash_on_top / extend_flash 因此全部失效。这里复用同一套机制：
        # 新查询用 _NET_WM_STATE_ABOVE 短暂置顶，400ms 后自动解除。
        self._floated = False
        self._pin_timer = QTimer(self)
        self._pin_timer.setSingleShot(True)
        self._pin_timer.setInterval(400)
        self._pin_timer.timeout.connect(self._unfloat)

        # 票 36：Esc 钩子由 app 注入，按键送进既有 dismiss 状态机，不另写规则。
        self.on_escape = None
        # 票 37：ApplicationShortcut 保证焦点在 Chromium 里也能收到 dismiss。
        self.dismiss_key = DEFAULT_HOTKEYS["dismiss"]
        self._dismiss_shortcut = QShortcut(QKeySequence(self.dismiss_key), self)
        self._dismiss_shortcut.setContext(Qt.ApplicationShortcut)
        self._dismiss_shortcut.activated.connect(self._on_dismiss_key)
        # 票 A-6：Ctrl+W 关当前标签。此前只绑在原生隐藏窗口，WebShell 没接
        # → 用户按 Ctrl+W 等于操作看不见的旧标签，表现为"无效"。
        close_key = DEFAULT_HOTKEYS.get("close_tab", "Ctrl+W")
        self._close_tab_shortcut = QShortcut(QKeySequence(close_key), self)
        self._close_tab_shortcut.setContext(Qt.ApplicationShortcut)
        self._close_tab_shortcut.activated.connect(self._on_close_tab_key)
        self.close_tab_key = self._close_tab_shortcut  # 测试/外部读键用

    # ---- 票 A：多会话容器。以下属性是"当前会话别名"，让 chain 零改动。 ----

    def _make_session(self, bridge: PageBridge | None = None) -> int:
        """创建一个独立会话（view + channel + bridge + 页面状态），返回 id。"""
        sid = self._next_session_id
        self._next_session_id += 1
        view = ShellWebView(self)
        apply_to_settings(view.page().settings(), self.policy)
        interceptor = QrcOnlyInterceptor(self.policy, self)
        view.page().setUrlRequestInterceptor(interceptor)
        channel = QWebChannel(view.page())
        view.page().setWebChannel(channel)
        bd = bridge or PageBridge(self)
        # 注意：seeded bridge 的 settings_provider 由 chain 在构造前注入，
        # 这里绝不覆盖它（否则设置页回填读不到 settings）；新建 bridge 的
        # provider 默认 None，等第二票由 chain 按会话注入。
        channel.registerObject("bridge", bd)
        bd.pageReady.connect(lambda page, s=sid: self._on_page_ready(page, session_id=s))
        sess = _WebSession(sid, view, channel, bd, interceptor)
        self._sessions[sid] = sess
        self._stack.addWidget(view)
        self._tab_sids.append(sid)   # 票 A-4：标签栏同步用
        # 修复真机启动崩溃：构造首个会话时，_load 的嵌套事件循环里页面就可能
        # 报到并触发 _on_page_ready → current_session → self._active_id。
        # 若等到赋值表达式 `self._active_id = self._make_session(...)` 返回才
        # 赋值就晚了（xcb 真机实测 AttributeError）。这里在 load 前先指明当前
        # 会话；new_session 追加会话时 _active_id 已存在，保持不动。
        if not hasattr(self, "_active_id"):
            self._active_id = sid
        # 票 A-5：异步加载，不在建会话时同步嵌套等 loadFinished（卡顿根因）。
        _load_async(view, PAGE_URLS["detect"])
        # 票 A-2：通知 chain 把新 bridge 接上槽（seeded 会话构造时尚无回调）。
        cb = getattr(self, "on_session_created", None)
        if cb is not None:
            cb(sid, bd)
        return sid

    @property
    def current_session(self) -> _WebSession:
        return self._sessions[self._active_id]

    @property
    def current_session_id(self) -> int:
        return self._active_id

    @property
    def session_count(self) -> int:
        return len(self._sessions)

    def _has_sessions(self) -> bool:
        """bare shell（__new__ 绕过构造的测试桩）没有会话容器，走普通属性。"""
        return "_sessions" in self.__dict__

    @property
    def view(self):
        if self._has_sessions():
            return self.current_session.view
        return self.__dict__.get("_bare_view")

    @view.setter
    def view(self, value) -> None:
        if self._has_sessions():
            self.current_session.view = value
        else:
            self.__dict__["_bare_view"] = value

    @property
    def bridge(self):
        if self._has_sessions():
            return self.current_session.bridge
        return self.__dict__.get("_bare_bridge")

    @bridge.setter
    def bridge(self, value) -> None:
        if self._has_sessions():
            self.current_session.bridge = value
        else:
            self.__dict__["_bare_bridge"] = value

    @property
    def _page_name(self) -> str:
        if self._has_sessions():
            return self.current_session.page_name
        return self.__dict__.get("_bare_page_name", "detect")

    @_page_name.setter
    def _page_name(self, value: str) -> None:
        if self._has_sessions():
            self.current_session.page_name = str(value)
        else:
            self.__dict__["_bare_page_name"] = str(value)

    @property
    def _waiting(self) -> dict:
        if self._has_sessions():
            return self.current_session.waiting
        return self.__dict__.setdefault("_bare_waiting", {})

    @property
    def _libs_injected(self) -> set:
        if self._has_sessions():
            # 每页独立 JS 上下文，库注入状态按页隔离；回切不重复注入。
            sess = self.current_session
            page = self._page_name
            return sess.libs_injected.setdefault(page, set())
        return self.__dict__.setdefault("_bare_libs", set())

    def _ensure_page_view(self, name: str) -> ShellWebView:
        """懒加载某页的常驻 view：首次切到时建好通道拦截器并加入堆叠。

        与 _make_session 的 detect view 同构；三页共用会话的同一个 bridge
        （已注册在 channel 上），因此这里不再新建 bridge / 重接 pageReady。
        """
        sess = self.current_session
        view = sess.views.get(name)
        if view is not None:
            return view
        view = ShellWebView(self)
        apply_to_settings(view.page().settings(), self.policy)
        interceptor = QrcOnlyInterceptor(self.policy, self)
        view.page().setUrlRequestInterceptor(interceptor)
        channel = QWebChannel(view.page())
        view.page().setWebChannel(channel)
        channel.registerObject("bridge", sess.bridge)
        sess.views[name] = view
        sess.extra_interceptors.append(interceptor)
        self._stack.addWidget(view)
        return view

    def new_session(self) -> int:
        """新建并切到会话，返回新 id。新会话从 detect 页开始。"""
        sid = self._make_session()
        self.switch_session(sid)
        self._sync_tabbar()
        return sid

    def switch_session(self, sid: int) -> bool:
        if sid not in self._sessions:
            return False
        self._active_id = sid
        self._stack.setCurrentWidget(self.current_session.view)
        self._sync_tabbar()
        return True

    def close_session(self, sid: int) -> bool:
        """关闭指定会话；至少保留一个。关闭当前会话时切到剩余第一个。"""
        if sid not in self._sessions or len(self._sessions) <= 1:
            return False
        sess = self._sessions.pop(sid)
        # 三页常驻 view 全部移除销毁，避免幽灵渲染进程/内存泄漏。
        if getattr(sess, "views", None):
            for v in list(sess.views.values()):
                self._stack.removeWidget(v)
                v.deleteLater()
            sess.views.clear()
        else:  # bare/老桩：单一 view
            self._stack.removeWidget(sess.view)
            sess.view.deleteLater()
        if sid in self._tab_sids:
            self._tab_sids.remove(sid)
        if self._active_id == sid:
            self._active_id = next(iter(self._sessions))
            self._stack.setCurrentWidget(self.current_session.view)
        self._sync_tabbar()
        return True

    # ---- 票 A-4：可见标签栏同步 ----

    @property
    def tab_bar(self) -> QTabBar:
        """票 A-4：公开标签栏访问器（测试/外部检查可见性用）。"""
        return self._tab_bar

    def start_drag(self) -> None:
        """网页顶栏拖动条 → Qt 原生窗口拖动（不让 Chromium 吃鼠标事件）。

        QWidget.windowHandle().startSystemMove() 由窗口管理器接管移动，
        无窗口句柄（无显示器/offscreen）时静默返回，不抛异常。
        """
        handle = self.windowHandle()
        if handle is not None:
            handle.startSystemMove()

    def start_resize(self, edge: str) -> None:
        """网页四边/四角缩放手柄 → Qt 原生 startSystemResize（不让 Chromium 吃事件）。

        edge 为 'top'/'bottom'/'left'/'right' 或 'top-left' 等组合；
        无窗口句柄（offscreen）时静默返回，不抛异常。
        """
        handle = self.windowHandle()
        if handle is None:
            return
        parts = str(edge or "").split("-")
        mapping = {
            "top": Qt.TopEdge, "bottom": Qt.BottomEdge,
            "left": Qt.LeftEdge, "right": Qt.RightEdge,
        }
        # PySide6 的 Qt.Edges 是 QFlags：无参构造会抛 TypeError，enum 也不能 int()。
        # 用第一个具体 edge 构造 Qt.Edges，其余按位或。
        edges = None
        for part in parts:
            flag = mapping.get(part)
            if flag is not None:
                edges = Qt.Edges(flag) if edges is None else (edges | flag)
        if edges is not None:
            handle.startSystemResize(edges)

    def _sync_tabbar(self) -> None:
        """按 _tab_sids 重建标签文字与选中项；用 blockSignals 防回环。"""
        bar = getattr(self, "_tab_bar", None)
        if bar is None:
            return
        bar.blockSignals(True)
        try:
            while bar.count() > len(self._tab_sids):
                bar.removeTab(bar.count() - 1)
            for i, sid in enumerate(self._tab_sids):
                sess = self._sessions.get(sid)
                label = (getattr(sess, "label", "") or f"查询 {sid + 1}")
                if bar.count() <= i:
                    bar.addTab(label)
                elif bar.tabText(i) != label:
                    bar.setTabText(i, label)
            if self._active_id in self._tab_sids:
                idx = self._tab_sids.index(self._active_id)
                if bar.currentIndex() != idx:
                    bar.setCurrentIndex(idx)
        finally:
            bar.blockSignals(False)
        # 甲方案：同步刷新网页自绘的标签行（切/关/命名后立即更新）。
        # 用 runJavaScript 直接调 renderTabstrip，不走 qtFeed——避免一份只含
        # tabs 的轻量数据把页面正文（raw_text/fields_html）清空。
        self._push_tabstrip_to_page()

    def _push_tabstrip_to_page(self) -> None:
        bare = not getattr(self, "_has_sessions", lambda: True)()
        if bare:
            return
        view = getattr(self, "view", None)
        if view is None:
            return
        try:
            payload = json.dumps(self._tabs_payload(), ensure_ascii=False)
            _run_js_async(view.page(),
                          "if(window.renderTabstrip){window.renderTabstrip(%s);}" % payload)
        except Exception:
            pass  # JS 注入失败不影响 Qt 侧会话状态（标签逻辑照常）

    def _on_tab_changed(self, index: int) -> None:
        if 0 <= index < len(self._tab_sids):
            sid = self._tab_sids[index]
            if sid != self._active_id:
                self.switch_session(sid)

    def set_session_label(self, sid: int, text: str) -> None:
        """用查询文本给会话命名（14 字截断）；空文本保留序号兜底。"""
        if not getattr(self, "_has_sessions", lambda: True)():
            return  # 老测试用 __new__ 构造的 bare 桩，没有会话容器
        sess = self._sessions.get(sid)
        if sess is None:
            return
        clean = (str(text or "")).strip().replace("\n", " ").replace("\r", " ")
        sess.label = (clean[:14] + "…") if len(clean) > 14 else clean
        self._sync_tabbar()

    def set_close_tab_key(self, sequence: str) -> None:
        """设置页改键后同步 WebShell 的 close_tab 快捷键。"""
        key = QKeySequence(str(sequence or ""))
        if key.isEmpty():
            self._close_tab_shortcut.setEnabled(False)
            return
        self._close_tab_shortcut.setEnabled(True)
        self._close_tab_shortcut.setKey(key)

    def _on_close_tab_key(self) -> None:
        """Ctrl+W 关当前会话（至少留一个，由 close_session 守住）。"""
        self.close_session(self._active_id)

    def _on_tab_close(self, index: int) -> None:
        if 0 <= index < len(self._tab_sids):
            self.close_session(self._tab_sids[index])

    def set_dismiss_key(self, sequence: str) -> None:
        """设置页改键后同步 WebShell 的全局 dismiss 快捷键。"""
        self.dismiss_key = str(sequence)
        self._dismiss_shortcut.setKey(QKeySequence(self.dismiss_key))

    def _on_dismiss_key(self) -> None:
        if callable(self.on_escape):
            self.on_escape()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape and callable(self.on_escape):
            self.on_escape()
            event.accept()
            return
        super().keyPressEvent(event)

    @property
    def current_page(self) -> str:
        return self._page_name

    def closeEvent(self, event) -> None:
        """票 38：关闭时保存几何字节；隐藏(Esc/托盘)不走这里，语义不变。"""
        self._geometry_settings.setValue("geometry", self.saveGeometry())
        self._geometry_settings.sync()
        super().closeEvent(event)

    def set_page(self, name: str) -> None:
        if name == self._page_name:
            # 同页只增量喂数据：不重载、不重置握手，避免每次复制都重建页面。
            return
        self._page_name = name
        hook = getattr(self, "on_page_change", None)

        if not self._has_sessions():
            # bare 桩（__new__ 构造的老测试）：保持旧语义——换页重载+重置握手。
            self.__dict__["_bare_libs"] = set()
            bd = self.bridge
            if bd is not None:
                bd.reset_page(name)
                _load_async(self.view, PAGE_URLS[name])
            if callable(hook):
                hook(name)
            return

        # 真会话：每页独立常驻 view。首次切到才加载并重置握手；回切已加载页
        # 只切堆叠、不重载，DOM/滚动/追问历史原样保留（三页互不干扰）。
        sess = self.current_session
        view = sess.views.get(name)
        if view is None:
            sess.libs_injected.pop(name, None)   # 新 JS 上下文，库要重新注入
            bd = self.bridge
            if bd is not None:
                bd.reset_page(name)              # 新页必须重新报到
            view = self._ensure_page_view(name)
            _load_async(view, PAGE_URLS[name])
        self._stack.setCurrentWidget(view)
        if callable(hook):
            hook(name)

    def feed(self, payload: dict) -> None:
        """票 40：页面没报到就入队；报到后由 _on_page_ready 一次性 flush。"""
        page = str(payload.get("page") or self._page_name)
        # 无框窗口里 Ctrl+滚轮会悄悄缩放 WebEngine 页面，布局视口变窄、
        # 内容被挤出窗口（用户只看到「字挤成窄列」）。每次喂数据复位到 100%。
        try:
            view = self.view
            if view is not None:
                view.setZoomFactor(1.0)
        except Exception:
            pass
        if not self.bridge.is_ready(page):
            self._waiting.setdefault(page, []).append(dict(payload))
            return
        self._deliver(payload)

    def _tabs_payload(self) -> list[dict]:
        """网页自画标签行的数据：[{id,label,active}]，顺序与 _tab_sids 一致。"""
        sids = getattr(self, "_tab_sids", None)
        sessions = getattr(self, "_sessions", None)
        if not sids or sessions is None:
            # bare 桩（__new__ 构造）：回退单会话
            return [{"id": 0, "label": "", "active": True}]
        active = getattr(self, "_active_id", 0)
        return [{"id": sid,
                 "label": (getattr(sessions.get(sid), "label", "") or f"查询 {sid + 1}"),
                 "active": (sid == active)}
                for sid in sids if sid in sessions]

    def _deliver(self, payload: dict) -> None:
        # 甲方案：每次下发都带上标签行数据，网页据此画顶栏标签（输入框与红叉同行）。
        payload = dict(payload)
        payload["tabs"] = self._tabs_payload()
        # dataFed 走 QWebChannel；JS 直调不再用 `&&` 吞数据——握手已完成，
        # qtFeed 必然存在，直接调用让异常可见。
        self.bridge.feed(payload)
        # 图表库先注入再喂图表代码；库已注入时跳过，不重复加载大文件。
        injected = self._libs_injected  # 票 A：当前会话的库注入状态（property 别名）
        # 只有真正带图表代码时才注入库：库是几 MB 的压缩 JS，
        # 复制路径每次都注入会让初判页明显卡顿；没 payload 声明就不碰。
        wanted = payload.get("chart_libraries")
        _inject_libraries(self.view.page(), library_urls(wanted) if wanted else (),
                          injected)
        # 结果页公式排版：字段正文或追问里可能含 $...$ / $$...$$，先注入 KaTeX
        # 再喂 qtFeed（qtFeed 内 renderMath 只在 window.katex 就绪时渲染）。
        if self._page_name == "result" and (
                payload.get("fields_html") or payload.get("append_turn")):
            _inject_katex(self.view.page(), injected)
        # fire-and-forget：复制路径不再开 QEventLoop 同步等 JS 返回。
        _run_js_async(self.view.page(),
                      "window.qtFeed(%s)" % json.dumps(payload, ensure_ascii=False))

    def _on_page_ready(self, page: str, session_id: int | None = None) -> None:
        """页面报到：只 flush 发信号那个会话的等待队列，再切回用户当前标签。

        票 A-6：pageReady 现在带 sid。此前不定向——B 的请求结果因 B 页面未
        加载完而进 B._waiting；用户切回 A 后 B 报到，旧的 _waiting 别名指向
        A，于是去 A 的队列里找、B 的数据永远取不出来（表现为"切走后结果为空"）。
        """
        page = str(page)
        bare = not getattr(self, "_has_sessions", lambda: True)()
        target = session_id if isinstance(session_id, int) else getattr(
            self, "_active_id", None)
        if bare:
            # 老桩用 __new__ 构造、没有会话容器：走 _waiting 别名回退路径。
            for payload in self._waiting.pop(page, []):
                self._deliver(payload)
            return
        if not isinstance(target, int) or target not in getattr(self, "_sessions", {}):
            target = self._active_id
        restore_id = getattr(self, "_active_id", None)
        try:
            if target != restore_id and hasattr(self, "switch_session"):
                self.switch_session(target)
            for payload in self._waiting.pop(page, []):
                self._deliver(payload)
        finally:
            if restore_id is not None and restore_id != target and hasattr(self, "switch_session"):
                self.switch_session(restore_id)

    def follow_mouse(self) -> None:
        """贴鼠标定位：右下 14px 偏移，越界翻到反向再夹到屏幕可用区。

        参照 window_base._follow_mouse；只移动位置，不重建窗口、不抢焦点。
        """
        cursor = QCursor.pos()
        screen = QGuiApplication.screenAt(cursor) or QGuiApplication.primaryScreen()
        if screen is None:
            return
        area = screen.availableGeometry()
        gap = 14
        x = cursor.x() + gap
        y = cursor.y() + gap
        if x + self.width() > area.right():
            x = cursor.x() - self.width() - gap
        if y + self.height() > area.bottom():
            y = cursor.y() - self.height() - gap
        x = max(area.left(), min(x, area.right() - self.width()))
        y = max(area.top(), min(y, area.bottom() - self.height()))
        self.move(x, y)

    def suppress_demands_attention(self) -> None:
        """抑制 GNOME「窗口已就绪」通知；只清 WM 状态，不碰焦点/系统层。

        与 window_base.show_without_focus 同款：WM 可能在 map 之后才置位，
        故补发一次；只捕获 winId，不捕获 self。
        """
        if QGuiApplication.platformName() == "offscreen":
            return
        wid = int(self.winId())
        x11_state.clear_demands_attention(wid)
        QTimer.singleShot(120, lambda: x11_state.clear_demands_attention(wid))

    def _flash_on_top(self) -> None:
        """新查询短暂置顶；Mutter 下单纯 raise_() 会被焦点保护无视。

        原生窗口的历史结论（07_DECISIONS.md）：不抢焦点时 ``_NET_RESTACK_WINDOW``
        被 WM 拒绝，必须发 ``_NET_WM_STATE_ABOVE`` client message。提前 400ms
        自动解除，避免用户点其它窗口时还要等 Mutter 异步撤销，造成迟滞。
        """
        if QGuiApplication.platformName() == "offscreen":
            return
        wid = int(self.winId())
        x11_state.set_above(wid, True)
        self._floated = True
        # WM 处理 _NET_WM_STATE client message 是异步的：真机探针显示刚发完
        # 的一瞬间 xprop 还看不到 ABOVE。补发一次幂等重申（与
        # suppress_demands_attention 同款），堵住这段窗口。
        QTimer.singleShot(120, lambda: x11_state.set_above(wid, True)
                          if getattr(self, "_floated", False) else None)
        self._pin_timer.start()

    def extend_flash(self, ms: int = 1500) -> None:
        """图片初判需要用户再点一次菜单时延长本次置顶。"""
        if (QGuiApplication.platformName() == "offscreen"
                or not getattr(self, "_floated", False)):
            return
        self._pin_timer.stop()
        self._pin_timer.start(ms)

    def _unfloat(self) -> None:
        """只撤销 ABOVE，窗口停在栈顶原位不动。"""
        if not getattr(self, "_floated", False):
            return
        self._floated = False
        self._pin_timer.stop()
        if QGuiApplication.platformName() != "offscreen":
            x11_state.set_above(int(self.winId()), False)

    def hideEvent(self, event) -> None:
        """隐藏时清掉 ABOVE，避免关闭后仍压在别的窗口上。"""
        self._unfloat()
        QWidget.hideEvent(self, event)

    def js(self, expr: str, timeout_ms: int = 20000):
        return _run_js(self.view.page(), expr, timeout_ms)

    def sandbox_description(self) -> dict:
        return describe(self.policy)


class RenderContainer(QWebEngineView):
    """通用渲染容器：执行模型给的 HTML+JS，加载本地白名单库。"""

    def __init__(self, *, policy=DEFAULT_POLICY, parent=None):
        super().__init__(parent)
        self.setObjectName("renderContainer")
        self.policy = policy
        apply_to_settings(self.page().settings(), policy)
        self._interceptor = QrcOnlyInterceptor(policy, self)
        self.page().setUrlRequestInterceptor(self._interceptor)
        _load(self, CONTAINER_URL)

    def render(self, code: str, libraries=()) -> None:
        urls = library_urls(libraries) if libraries else ()
        _inject_libraries(self.page(), urls)
        payload = {"code": code, "libraries": list(urls)}
        _run_js_async(self.page(),
                      "window.qtFeed(%s); true" % json.dumps(payload, ensure_ascii=False))

    def js(self, expr: str, timeout_ms: int = 20000):
        return _run_js(self.page(), expr, timeout_ms)

    def capture_dom_node(self, selector: str, path: str | Path) -> Path:
        """静态图：QWebEngine 截 DOM 节点存文件，不用库自带导出。"""
        rect = self.js(
            "(function(){var e=document.querySelector(%s);if(!e)return null;"
            "var r=e.getBoundingClientRect();"
            "return {x:r.x,y:r.y,w:r.width,h:r.height};})()"
            % json.dumps(selector))
        pixmap = self.grab()
        if rect and rect.get("w", 0) > 0 and rect.get("h", 0) > 0:
            pixmap = pixmap.copy(QRect(int(rect["x"]), int(rect["y"]),
                                       int(rect["w"]), int(rect["h"])))
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        pixmap.save(str(target))
        return target
