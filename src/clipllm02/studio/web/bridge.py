"""票30 页面层：Qt <-> 网页双向数据通道。

只传数据（feed / intent / config / followup），不传系统级行为；
剪贴板、Esc、输入法、窗口、托盘全留在系统层（基准一行不改）。
"""
from __future__ import annotations

import json

from PySide6.QtCore import QObject, Signal, Slot


class PageBridge(QObject):
    dataFed = Signal(object)            # Qt -> 网页：页面渲染 / 字段 / 配置
    intentSubmitted = Signal(str)       # 网页 -> Qt：选查询方式
    configChanged = Signal(str, str)    # 网页 -> Qt：填配置（key, JSON value）
    followupSubmitted = Signal(str)     # 网页 -> Qt：提交追问
    renderRequested = Signal(str)       # 网页 -> Qt：请求渲染模型代码
    fixedTemplateSelected = Signal(str)  # 网页 -> Qt：选定固定出图模板
    # 票 38：初判页顶栏三图标、类别行、底部描述框的回传（不传系统级行为）。
    searchRequested = Signal(str)        # 放大镜：在当前内容里检索
    webSearchRequested = Signal(str, str)  # 地球：provider_id + 查询词
    newTabRequested = Signal(str)        # 加号：新标签打开文本
    # 甲方案：网页自画标签行 → 切/关会话（区别于 closeRequested 的隐藏窗口）。
    switchTabRequested = Signal(int)     # 网页 → Qt：切到指定会话 id
    closeTabRequested = Signal(int)      # 网页 → Qt：关掉指定会话 id
    closeRequested = Signal()            # 关闭：只隐藏窗口，进程常驻
    dragWindowRequested = Signal()       # 网页拖动条 → Qt 原生窗口移动
    resizeWindowRequested = Signal(str)  # 网页四边/四角 → Qt 原生窗口缩放（edge 名）
    customSubmitted = Signal(str)        # 自定义描述（custom_instruction）
    settingsControlChanged = Signal(str, str, str)  # 页 / 控件名 / 新值
    settingsSaveRequested = Signal()     # 网页 -> Qt：设置页保存（草稿落盘）
    # 票 40：页面主动报到信号。规则借 RustGIS：页面没报到就攒着，报到才 flush。
    pageReady = Signal(str)              # 网页 -> Qt：hostReady(page)
    # 设置页动态容器：网页 -> Qt：增 / 删 / 改 / 刷新 / 无配置键动作。
    settingItemAdded = Signal(str, str)        # kind, payload_json
    settingItemRemoved = Signal(str, str)      # kind, item_id
    settingItemUpdated = Signal(str, str, str)  # kind, item_id, payload_json
    settingItemMoved = Signal(str, str, int)    # kind, item_id, delta（字段卡上下移）
    settingsRefreshRequested = Signal()
    settingActionTriggered = Signal(str, str)   # page, name
    # HTML 初判页：切换类别 / 结果页回初判（都是页面层动作，不碰系统层）。
    categorySelected = Signal(str)
    backToDetectRequested = Signal()
    # 票 45：设置页“彻底桥接”——返回值槽 + 专用动作槽。
    decisionJsonApplied = Signal(str)       # 决策配置 JSON（含 _instructions）
    routeJsonApplied = Signal(str, str)     # route_id, 完整模板 JSON
    settingsCancelRequested = Signal()
    settingsConfirmRequested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._last_feed: dict = {}
        self._ready: dict[str, bool] = {}
        self.settings_provider = None   # chain 注入：callable -> Settings

    @Slot(str)
    def hostReady(self, page: str) -> None:
        """页面在 QWebChannel 回调成功后主动报到一次（重载后重新报到）。"""
        key = str(page)
        self._ready[key] = True
        self.pageReady.emit(key)

    def is_ready(self, page: str) -> bool:
        return bool(self._ready.get(str(page)))

    def reset_page(self, page: str) -> None:
        """切页/重载：本页握手状态清零，必须重新报到。"""
        self._ready[str(page)] = False

    @Slot(object)
    def feed(self, payload) -> None:
        self._last_feed = dict(payload) if isinstance(payload, dict) else {"value": payload}
        self.dataFed.emit(self._last_feed)

    @Slot(str)
    def submitIntent(self, intent_id: str) -> None:
        self.intentSubmitted.emit(intent_id)

    @Slot(str, str)
    def setConfig(self, key: str, value: str) -> None:
        self.configChanged.emit(key, value)

    @Slot(str)
    def submitFollowup(self, text: str) -> None:
        self.followupSubmitted.emit(text)

    @Slot(str)
    def requestRender(self, code: str) -> None:
        self.renderRequested.emit(code)

    @Slot(str)
    def selectFixedTemplate(self, template_id: str) -> None:
        self.fixedTemplateSelected.emit(template_id)

    @Slot(str)
    def requestSearch(self, text: str) -> None:
        self.searchRequested.emit(text)

    @Slot(str, str)
    def requestWebSearch(self, provider_id: str, text: str) -> None:
        self.webSearchRequested.emit(provider_id, text)

    @Slot(str)
    def requestNewTab(self, text: str) -> None:
        self.newTabRequested.emit(text)

    @Slot(int)
    def switchTab(self, sid: int) -> None:
        """甲方案：网页点标签行某项 → 切到该会话。"""
        self.switchTabRequested.emit(int(sid))

    @Slot(int)
    def closeTab(self, sid: int) -> None:
        """甲方案：网页点标签行红叉 → 关掉该会话。"""
        self.closeTabRequested.emit(int(sid))

    @Slot()
    def closeWindow(self) -> None:
        self.closeRequested.emit()

    @Slot()
    def dragWindow(self) -> None:
        """网页顶栏拖动条 mousedown → Qt 原生 startSystemMove。"""
        self.dragWindowRequested.emit()

    @Slot(str)
    def resizeWindow(self, edge: str) -> None:
        """网页四边/四角 mousedown → Qt 原生 startSystemResize(edge)。"""
        self.resizeWindowRequested.emit(str(edge))

    @Slot(str)
    def submitCustom(self, text: str) -> None:
        self.customSubmitted.emit(text)

    @Slot(str, str, str)
    def changeSetting(self, page: str, name: str, value: str) -> None:
        self.settingsControlChanged.emit(page, name, value)

    @Slot()
    def saveSettings(self) -> None:
        self.settingsSaveRequested.emit()

    @Slot(str, str)
    def addSettingItem(self, kind: str, payload_json: str) -> None:
        self.settingItemAdded.emit(str(kind), str(payload_json))

    @Slot(str, str)
    def removeSettingItem(self, kind: str, item_id: str) -> None:
        self.settingItemRemoved.emit(str(kind), str(item_id))

    @Slot(str, str, str)
    def updateSettingItem(self, kind: str, item_id: str, payload_json: str) -> None:
        self.settingItemUpdated.emit(str(kind), str(item_id), str(payload_json))

    @Slot(str, str, int)
    def moveSettingItem(self, kind: str, item_id: str, delta: int) -> None:
        self.settingItemMoved.emit(str(kind), str(item_id), int(delta))

    @Slot()
    def requestSettingsRefresh(self) -> None:
        self.settingsRefreshRequested.emit()

    @Slot(str, str)
    def triggerSettingAction(self, page: str, name: str) -> None:
        self.settingActionTriggered.emit(str(page), str(name))

    @Slot(str)
    def selectCategory(self, name: str) -> None:
        self.categorySelected.emit(str(name))

    @Slot()
    def backToDetect(self) -> None:
        self.backToDetectRequested.emit()

    # --- 票 45 返回值槽：QWebChannel 自动 promise 化，JS 可 await 直接取 ---
    def _settings_data(self) -> dict:
        provider = getattr(self, "settings_provider", None)
        if not callable(provider):
            return {}
        try:
            return dict(getattr(provider(), "data", {}) or {})
        except Exception:
            return {}

    @Slot(result=str)
    def snapshotSettings(self) -> str:
        """整个配置快照；JS: await bridge.snapshotSettings() 拿 JSON 字符串。"""
        return json.dumps(self._settings_data(), ensure_ascii=False)

    @Slot(result=str)
    def searchProviders(self) -> str:
        """启用的搜索引擎列表（id+label）供初判/结果页🌐下拉；实时读设置。

        设置页增删改引擎后下一次调用即反映——前端不缓存，避免数量对不上。
        contexts 用 ("*",) 与 app.py 原生 fill_search_menu 同口径。
        """
        provider = getattr(self, "settings_provider", None)
        if not callable(provider):
            return "[]"
        try:
            settings = provider()
            out = [{"id": str(p.id), "label": str(p.label)}
                   for p in settings.enabled_search_providers(("*",))]
        except Exception:
            return "[]"
        return json.dumps(out, ensure_ascii=False)

    @Slot(str, str, result=str)
    def getSettingItem(self, kind: str, item_id: str) -> str:
        """按 kind/id 取一条完整配置；替代 window.prompt 单字符串。"""
        data = self._settings_data()
        ident = str(item_id or "")
        found = None
        if kind == "category":
            cats = data.get("decision_model_categories") or {}
            if ident in cats:
                found = {"id": ident, "name": ident, "description": str(cats[ident])}
        elif kind == "rule":
            rule = ((data.get("policy") or {}).get("rules") or {}).get(ident)
            if isinstance(rule, dict):
                found = dict(rule)
                found["id"] = ident
        elif kind in ("intent", "route"):
            items = data.get("intents") or [] if kind == "intent" else []
            if kind == "intent":
                for it in items:
                    if isinstance(it, dict) and str(it.get("id")) == ident:
                        found = dict(it)
                        break
            else:
                pack = (data.get("routes") or {}).get(ident)
                if isinstance(pack, dict):
                    found = dict(pack)
                    found["id"] = ident
        elif kind == "view":
            # 「其他视角」条目：设置页点卡片后回填 名称/说明/提示词。
            # 存的是裸 id（如 origin），不做 view. 前缀转换。
            views = (data.get("other_views") or {}).get("items") or []
            for view in views:
                if isinstance(view, dict) and str(view.get("id")) == ident:
                    found = dict(view)
                    break
        return json.dumps(found or {}, ensure_ascii=False)

    @Slot(str, result=str)
    def getRouteJson(self, route_id: str) -> str:
        """一条路由的完整 JSON（编辑区回填）。"""
        from .settings_io import route_json_for
        try:
            return route_json_for(self._settings_data(), str(route_id or ""))
        except Exception:
            return "{}"

    @Slot(str, result=str)
    def getEffectiveTemplate(self, scope: str) -> str:
        """给定作用域的解析后有效模板（只读排错视图，不写盘、不改背景）。"""
        from .settings_io import effective_template_for_scope
        try:
            return effective_template_for_scope(
                self._settings_data(), str(scope or ""))
        except Exception:
            return "{}"

    @Slot(result=str)
    def getDecisionJson(self) -> str:
        """拦截页高级设置的平铺决策 JSON。"""
        from .settings_io import flat_decision_json
        try:
            data = self._settings_data()
            if not data:
                return "{}"
            return json.dumps(flat_decision_json(data),
                              ensure_ascii=False, indent=2)
        except Exception:
            return "{}"

    @Slot(str)
    def applyDecisionJson(self, json_text: str) -> None:
        self.decisionJsonApplied.emit(str(json_text))

    @Slot(str, str)
    def applyRouteJson(self, route_id: str, json_text: str) -> None:
        self.routeJsonApplied.emit(str(route_id), str(json_text))

    @Slot()
    def cancelSettings(self) -> None:
        self.settingsCancelRequested.emit()

    @Slot()
    def confirmSettings(self) -> None:
        self.settingsConfirmRequested.emit()

    def snapshot(self) -> dict:
        return dict(self._last_feed)
