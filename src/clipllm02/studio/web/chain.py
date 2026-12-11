"""票34：系统层事件 -> HTML 页面层 -> 返回内容渲染的接线层（非冻结）。

边界（票 34）：不动 app.py（冻结、且它从不创建 WebShell）；不碰系统层；
不改 prompts.py / settings.py / settings_dialog.py（票 33 可变组，本票不碰）；
不请求大模型、不读盘外文件、不联网、不读 Key。假返回值全部内置在本文件。

职责：
- build_detect_payload：把复制的原文 + input_kind 变成 detect.html 的真数据，
  三区文字逐字取自 spec/builtin_intents.json 与 builtin_settings.json。
- WebChain：持有一个 PageBridge + WebShell，连接 submitIntent /
  selectFixedTemplate 两个回传信号，分别落到票 32 的 compose_prompt 与票 31
  的 mark_selection；只记台账，不做真机 GUI 会话。
- render_structured_fields：按字段描述对象铺开假返回（object 递归、
  render_html 生效、code 显示源码）。
"""
from __future__ import annotations

import copy
import hashlib
import html
import json
import threading
from dataclasses import replace
from pathlib import Path

from PySide6.QtCore import QObject, Signal, Slot

from ..fixed_render import (build_render_plan, get_fixed_template,
                            mark_selection, render_error_html, render_fixed,
                            validate_fixed_response)
from ...desktop.gateway import build_preview_html
from ...field_descriptor import normalize_fields
from ...models import Preferences, UserSelection, new_id
from ...prompts import (ComposedPrompt, build_request_prompt,
                        followup_system)
from ...settings import (apply_decision_model_json, apply_route_template_json,
                         load_defaults)

class _SessionState:
    """票 A-2：一个标签会话的可变状态。字段与 WebChain 原单例字段一一对应。"""

    def __init__(self):
        self.last_content = ""
        self.last_input_kind = "text"
        self.last_result = None
        self.settings_draft: dict = {}
        self.settings_error = None
        self._chart_image = None
        self._active_render_target = None
        self._pending_warning = ""
        self._chat_history: list = []
        self._chat_system = ""
        self._pending_content = ""
        self._last_fields_html = ""
        self._last_fields_kind = ""
        self._last_detect_kwargs: dict = {}


def _session_field(name):
    """把 WebChain 的字段读写作业转发到当前会话的状态对象（业务代码零改动）。"""

    def _sid(self):
        # 票 A-2：真 WebShell 有 current_session_id；测试桩 FakeShell 没有，
        # 回退到 0 保证既有契约零改动（这些桩本就只模拟单会话）。
        if self._shell is None:
            return 0
        sid = getattr(self._shell, "current_session_id", 0)
        return sid if isinstance(sid, int) else 0

    def get(self):
        return getattr(self._states.setdefault(_sid(self), _SessionState()), name)

    def set(self, value):
        setattr(self._states.setdefault(_sid(self), _SessionState()), name, value)

    return property(get, set)


ROOT = Path(__file__).resolve().parents[4]
ZONE_SPECS = (
    ("query_methods", "查询方式"),
    ("other_angles", "其他角度"),
    ("custom_input", "自定义"),
)

INTERACTIVE_CODE = (
    '<div id="plotly-div" style="width:640px;height:420px;"></div>'
    "<script>Plotly.newPlot('plotly-div', "
    "[{x:[1,2,3,4],y:[2,4,3,5],z:[3,1,4,2],type:'scatter3d',"
    "mode:'markers+lines',name:'票34 交互图'}], "
    "{title:'票34 交互图（拖动旋转）'}, {responsive:true});</script>"
)
STATIC_CODE = (
    '<div id="echarts-div" style="width:640px;height:420px;"></div>'
    "<script>var c=echarts.init(document.getElementById('echarts-div'),"
    "null,{renderer:'svg'});c.setOption({animation:false,"
    "title:{text:'票34 静态图'},xAxis:{type:'category',data:['一','二','三','四']},"
    "yAxis:{type:'value'},series:[{type:'bar',data:[5,12,9,17]}]});</script>"
)

FAKE_RETURNS = {
    "structured": {
        "title": "示例：快速排序",
        "structure": {"kind": "分治", "parts": ["选主元", "分区", "递归"]},
        "formula": "def quick_sort(a):\n    return a",
        "note_html": "<b>提示：</b>平均复杂度 O(n log n)",
        "render_html": "<div class='badge'>字段自带片段</div>",
    },
    "render.interactive": {"query_type": "render.interactive", "code": INTERACTIVE_CODE},
    "render.static": {"query_type": "render.static", "code": STATIC_CODE},
}


def _intents() -> list[dict]:
    data = json.loads((ROOT / "spec/builtin_intents.json").read_text(encoding="utf-8"))
    return list(data.get("intents") or [])


def _other_views() -> list[dict]:
    data = json.loads((ROOT / "spec/builtin_settings.json").read_text(encoding="utf-8"))
    return list((data.get("other_views") or {}).get("items") or [])


def _tiles(kind: str) -> list[dict]:
    if kind == "image_screenshot":
        wanted = ("image.ocr", "image.table", "image.explain", "image.annotate")
        return [{"id": i["id"], "label": i["label"]}
                for i in _intents() if i.get("id") in wanted]
    wanted = ("zh.legacy", "zh.rewrite")
    return [{"id": i["id"], "label": i["label"]}
            for i in _intents() if i.get("id") in wanted]


def _config_intents(settings) -> list[dict]:
    """运行时配置里的意图；无用户配置时回落到出厂 spec。"""
    data = getattr(settings, "data", None) or {}
    items = data.get("intents")
    if isinstance(items, list) and items:
        return [dict(i) for i in items if isinstance(i, dict)]
    return _intents()


def _config_other_views(settings) -> list[dict]:
    data = getattr(settings, "data", None) or {}
    views = data.get("other_views")
    if isinstance(views, dict) and views.get("items"):
        return list(views["items"])
    return _other_views()


def _angle_cards(current: str, intents: list[dict], input_kind: str) -> list[dict]:
    """四角度卡：文本用当前类别的意图，图片用图片路由；文案一律取配置。"""
    if input_kind == "image_screenshot":
        selected = _tiles("image_screenshot")
    else:
        selected = [i for i in intents
                    if i.get("primary_route") == current
                    and i.get("enabled", True)]
        selected.sort(key=lambda i: (i.get("order") or 0, str(i.get("id") or "")))
    return [{"id": str(i.get("id") or ""), "label": str(i.get("label") or "")}
            for i in selected]


def _view_menu_id(vid: str | None) -> str:
    """other_views 条目的 id → 初判页可点击意图 id。

    带前缀才能让 settings.intent() 现场构造 view 意图；裸 id 会在
    submit_intent 阶段落「未知意图」。主分支（from_other_view）与 fallback
    分支统一走这里，避免两处各造一次、以后再漏前缀。
    """
    vid = str(vid or "").strip()
    if not vid:
        return ""
    return vid if vid.startswith("view.") else f"view.{vid}"


def build_detect_payload(raw_text: str, *, input_kind: str = "text",
                         settings=None, suggestion=None, menu=None,
                         category_id: str | None = None) -> dict:
    """复制事件 -> detect.html 真数据；自动路由结果直接复用，不重复判定。"""
    if input_kind not in ("text", "image_screenshot"):
        raise ValueError(f"未知 input_kind：{input_kind}")
    settings = settings or load_defaults()
    image = input_kind == "image_screenshot"
    zones = [{"id": zid, "caption": caption} for zid, caption in ZONE_SPECS]
    categories = [str(k) for k in
                  (settings.get("decision_model_categories") or {})]
    # 自动路由：菜单已带 category（决策模型/本地分类器结果），用户手动
    # 切换类别时 category_id 优先；都没有才用兜底。
    # 图片输入的兜底是「图片识别」路由本身——图片有独立的四个查询方式与
    # 视觉契约，不能落到 categories[0]（那是文本类别，如「英语单词」），
    # 否则初判页顶部标签会错误显示成某个文本类别。文本输入行为不变。
    cls = getattr(suggestion, "classification", None)
    fallback = "图片识别" if image else (categories[0] if categories else "通用解析")
    current = (str(category_id or "") or str(getattr(menu, "category", "") or "")
               or str(getattr(cls, "category", "") or "")
               or fallback)
    views = _config_other_views(settings)
    recommended = [{"id": str(getattr(o.intent, "id", "")),
                    "label": str(getattr(o.intent, "label", "")),
                    "enabled": bool(o.enabled)}
                   for o in (getattr(menu, "recommended", ()) or ())
                   if getattr(o, "enabled", True)]
    others = [{"id": _view_menu_id(getattr(o.intent, "id", "")),
               "label": str(getattr(o.intent, "label", "")),
               "enabled": bool(o.enabled)}
              for o in (getattr(menu, "others", ()) or ())
              if getattr(o, "enabled", True)]
    return {
        "page": "detect",
        "input_kind": input_kind,
        "raw_text": str(raw_text),
        "title": "图片识别" if image else "文本初判",
        "categories": categories,
        "current_category": current,
        "classification_reason": str(getattr(cls, "reason", "") or ""),
        "route_source": "menu" if menu is not None else "factory",
        "angle_cards": _angle_cards(current, _config_intents(settings),
                                    input_kind),
        # 初判页顶部查询框显示本次真实查询内容；三按钮（放大镜/地球/加号）
        # 取输入框 value 检索，所以这里必须带原文，不能再写死 "profile"。
        "search_text": str(raw_text),
        "search_placeholder": "输入要查询的内容",
        "composer_placeholder": "描述你想怎么解释...",
        "menu": {
            "recommended": recommended or _tiles(input_kind),
            "others": others or [{"id": _view_menu_id(v.get("id")),
                                  "label": v.get("label")}
                                 for v in views],
        },
        "zones": zones,
        "bridge_ready": True,
    }


def render_structured_fields(data: dict, descriptors: list[dict]) -> str:
    """按字段描述铺开：type 定形态，display_instruction 作标题，render_html 生效。"""
    parts: list[str] = []
    by_name = {str(d.get("name") or ""): d for d in descriptors}
    for key, value in data.items():
        desc = by_name.get(key, {})
        kind = str(desc.get("type") or "text")
        title = str(desc.get("display_instruction") or key)
        parts.append("<section class='field'>")
        parts.append("<h3>%s</h3>" % html.escape(title))
        if kind == "object" and isinstance(value, dict):
            parts.append("<dl>")
            for child in desc.get("children") or ():
                cname = str(child.get("name") or "")
                if cname in value:
                    parts.append("<dt>%s</dt>" % html.escape(cname))
                    parts.append("<dd>%s</dd>" % html.escape(
                        json.dumps(value[cname], ensure_ascii=False)
                        if isinstance(value[cname], (list, dict))
                        else str(value[cname])))
            parts.append("</dl>")
        elif kind == "code":
            parts.append("<pre><code>%s</code></pre>" % html.escape(str(value)))
        elif kind == "html":
            parts.append(str(value))
        else:
            parts.append("<p>%s</p>" % html.escape(
                json.dumps(value, ensure_ascii=False)
                if isinstance(value, (list, dict)) else str(value)))
        if desc.get("render_html"):
            parts.append(str(desc["render_html"]))
        parts.append("</section>")
    return "".join(parts)


def _route_descriptors(settings, intent_id: str) -> list[dict]:
    """票 32 字段描述对象的权威来源：意图指向的路由出厂 fields。"""
    intent = settings.intent(intent_id) if hasattr(settings, "intent") else None
    rid = str(getattr(intent, "template_route", "") or
              getattr(intent, "primary_route", "") or "")
    route = (dict(getattr(settings, "routes", {}) or {}).get(rid) or {})
    return normalize_fields(route.get("fields") or [])


def _response_descriptors(data: dict, descriptors, fields) -> list[dict]:
    """路由描述优先；真实返回的 object/code/html 形态据此递归展开。"""
    by_name = {str(d.get("name") or ""): dict(d) for d in descriptors}
    out: list[dict] = []
    for name, value in data.items():
        desc = dict(by_name.get(name) or {"name": name})
        desc.setdefault("name", name)
        if isinstance(value, dict):
            desc["type"] = "object"
            desc["children"] = [{"name": str(k), "type": "text"}
                                for k in value]
        elif name == "code" or str(desc.get("type") or "") == "code":
            desc["type"] = "code"
        elif name.endswith("_html") or name == "html":
            desc["type"] = "html"
            desc["render_html"] = str(value)
        out.append(desc)
    seen = {str(d.get("name") or "") for d in out}
    for name in fields or ():
        if name not in seen:
            desc = dict(by_name.get(name) or {"name": name})
            desc.setdefault("type", "text")
            out.append(desc)
    return out


class _ResultDispatcher(QObject):
    """票 37：工作线程完成请求后，把回填派回创建它的界面线程。"""

    finished = Signal(object)

    def __init__(self, deliver):
        super().__init__()
        self._deliver = deliver
        self.finished.connect(self._on_finished)

    @Slot(object)
    def _on_finished(self, box):
        self._deliver(box)


class WebChain:
    """非冻结接线层：持有页面层对象，把回传信号翻译成票 32/31 的调用。"""

    last_content = _session_field("last_content")
    last_input_kind = _session_field("last_input_kind")
    last_result = _session_field("last_result")
    settings_draft = _session_field("settings_draft")
    settings_error = _session_field("settings_error")
    _chart_image = _session_field("_chart_image")
    _active_render_target = _session_field("_active_render_target")
    _pending_warning = _session_field("_pending_warning")
    _chat_history = _session_field("_chat_history")
    _chat_system = _session_field("_chat_system")
    _pending_content = _session_field("_pending_content")
    _last_fields_html = _session_field("_last_fields_html")
    _last_fields_kind = _session_field("_last_fields_kind")
    _last_detect_kwargs = _session_field("_last_detect_kwargs")
    def __init__(self, *, settings=None, spec_dir=None, with_shell: bool = False,
                 gateway=None, prefs=None):
        self._states: dict[int, _SessionState] = {}
        self.settings = settings or load_defaults()
        self.spec_dir = spec_dir
        self.prefs = prefs or Preferences()
        self.events: list[dict] = []
        self._shell = None
        self._bridge = None
        # 票 A-4：加号新会话的路由上下文提供者，由 StudioApp 注入（可调用对象）。
        self.new_tab_context_provider: object = None
        # 设置页保存成功后由 StudioApp 注入的回调：让 app 侧 settings/gateway
        # 与已打开标签的判定/菜单按新配置重算（否则改了类别仍按旧类别判）。
        self.on_settings_saved: object = None
        # 票 35：gateway 由 StudioApp 注入；旁路探针不传，保持 0 网络。
        self.gateway = gateway
        # 票 37：必须在界面线程构造，Signal 才会把回填排队回界面线程。
        self._dispatcher = _ResultDispatcher(self._deliver)
        self.last_content = ""
        self.last_input_kind = "text"
        self.last_result = None
        # 票 38：设置页草稿与校验状态（改 -> 草稿 -> 落盘 -> 消费）。
        self.settings_draft: dict[tuple[str, str], str] = {}
        self.settings_error: dict | None = None
        # 图表第一段生成用：最近一张剪贴板图片 (bytes, mime)，只留内存。
        self._chart_image: tuple[bytes, str] | None = None
        # 方案 B：查询方式子项选中生图模板后，结果页追问也走两步出图。
        self._active_render_target: str | None = None
        # A 方案：生图配对不符时的具名警告，等 _deliver 回填正文时一起铺出。
        self._pending_warning: str = ""
        # 结果页追问：沿用原生 on_followup 的语义——第一次请求用 JSON 输出
        # 契约，追问把 system 换成自由作答规则并带 history，输入框常驻。
        self._chat_history: list[dict] = []
        self._chat_system = ""
        self._pending_content = ""
        self._last_fields_html = ""
        self._last_fields_kind = ""
        # 票 40：回喂初判页（手动切类别 / 从结果页返回）时复用最近一次事件参数。
        self._last_detect_kwargs: dict = {}
        if with_shell:                       # 真机/探针才构造 WebEngine
            from .bridge import PageBridge
            from .host import WebShell
            self._bridge = PageBridge()
            self._shell = WebShell(bridge=self._bridge)
            # 票 A-2：新建会话时由 shell 回调，把它的 bridge 也接上同一套槽。
            self._shell.on_session_created = self._on_session_created
            self._wire_bridge(self._bridge)
            # 票 38：切到设置页时回填当前配置（F3 真入口也走这条路）。
            self._shell.on_page_change = self._on_page_change
            # 票 40：真入口启动即喂一次空原文，查询方式/其他角度两区真有节点，
            # 不等剪贴板事件；握手完成前入队，报到后自动 flush。
            self._shell.feed(build_detect_payload("", settings=self.settings))

    @property
    def shell(self):
        return self._shell

    @property
    def bridge(self):
        # 票 A-2：多会话下指向当前会话的 bridge，不是固定的 session 0。
        if self._shell is not None:
            return self._shell.bridge
        return self._bridge

    def _wire_bridge(self, bridge) -> None:
        """票 A-2：把一个 PageBridge 接上 chain 的全部槽（新会话也会调用）。"""
        bridge.settings_provider = lambda: self.settings
        bridge.intentSubmitted.connect(self._on_intent)
        bridge.fixedTemplateSelected.connect(self._on_fixed)
        bridge.customSubmitted.connect(self._on_custom)
        bridge.followupSubmitted.connect(self._on_followup)
        bridge.settingsControlChanged.connect(self._on_setting_change)
        bridge.settingsSaveRequested.connect(self._on_settings_save)
        bridge.settingItemAdded.connect(self._on_setting_item_add)
        bridge.settingItemRemoved.connect(self._on_setting_item_remove)
        bridge.settingItemUpdated.connect(self._on_setting_item_update)
        bridge.settingItemMoved.connect(self._on_setting_item_move)
        bridge.settingsRefreshRequested.connect(self._refresh_settings_page)
        bridge.settingActionTriggered.connect(self._on_setting_action)
        bridge.categorySelected.connect(self._on_category_selected)
        bridge.backToDetectRequested.connect(self._back_to_detect)
        bridge.decisionJsonApplied.connect(self._on_decision_json)
        bridge.routeJsonApplied.connect(self._on_route_json)
        bridge.settingsCancelRequested.connect(self._on_settings_cancel)
        bridge.settingsConfirmRequested.connect(self._on_settings_confirm)
        # 票 A-4：加号在新会话也要能开新标签；回调由 app 注入（不新增后端耦合）。
        bridge.newTabRequested.connect(self._on_new_tab_request)
        # 甲方案：网页自画标签行的切/关 → shell 会话切换/关闭（用 lambda 延迟取
        # 当前 shell，避免闭包捕获旧引用；bare 桩无 shell 时静默）。
        bridge.switchTabRequested.connect(
            lambda sid: self._shell.switch_session(int(sid)) if self._shell else None)
        bridge.closeTabRequested.connect(
            lambda sid: self._shell.close_session(int(sid)) if self._shell else None)
        # 票 38：关闭只隐藏窗口、进程常驻。
        bridge.closeRequested.connect(self._shell.hide if self._shell else lambda: None)
        # 无框顶栏：网页拖动条 → Qt 原生窗口移动（lambda 延迟取当前 shell）。
        bridge.dragWindowRequested.connect(
            lambda: self._shell.start_drag() if self._shell else None)
        # 无框窗口：网页四边/四角 → Qt 原生窗口缩放（edge 名）。
        bridge.resizeWindowRequested.connect(
            lambda edge: self._shell.start_resize(edge) if self._shell else None)

    def _on_session_created(self, sid: int, bridge) -> None:
        """票 A-2：shell 新建会话后回调——接线 bridge、初始化该会话空状态。"""
        self._states.setdefault(sid, _SessionState())
        self._wire_bridge(bridge)

    # ---- 票 A-4：可见多标签 —— 新标签装选中文字并独立组装 ----

    def new_session_with_text(self, text: str) -> int | None:
        """开一个新会话并把文本作为新查询喂进它的初判页，返回新会话 id。

        和复制新内容的语义一致：新会话从 detect 页开始、状态全空（追问历史、
        图表不继承），用户可在新旧标签间切换对照。无 shell 的测试桩返回 None。
        """
        if self._shell is None:
            return None
        sid = self._shell.new_session()
        routed = None
        cb = getattr(self, "new_tab_context_provider", None)
        if callable(cb):
            try:
                routed = cb(text)
            except Exception:
                routed = None
        suggestion = menu = None
        if isinstance(routed, tuple) and len(routed) == 2:
            suggestion, menu = routed
        self.feed_clipboard(text, input_kind="text",
                            suggestion=suggestion, menu=menu)
        self.events.append({"type": "new_tab", "sid": sid, "text": text})
        return sid

    def _on_new_tab_request(self, text: str) -> None:
        """加号：由 app 注入上下文提供者时用它算路由，否则本地直接开会话。"""
        self.new_session_with_text(str(text or ""))

    def set_chart_image(self, image) -> None:
        """图片进入初判页时同步记一份，供固定模板第一段（视觉转换）使用。"""
        if isinstance(image, (tuple, list)) and len(image) == 2 and image[0]:
            self._chart_image = (bytes(image[0]), str(image[1]))
        else:
            self._chart_image = None

    def feed_clipboard(self, raw_text: str, *, input_kind: str = "text",
                       suggestion=None, menu=None):
        # 票 46：设置页是同一 WebShell 里的一个 page。设置页开着时复制
        # 不打断设置、不记录本次内容（原生设置是独立窗口，互不干扰）。
        shell = self._shell
        if shell is not None and shell.current_page == "settings":
            self.events.append({"type": "feed_skipped", "reason": "settings_open"})
            return None
        payload = build_detect_payload(raw_text, input_kind=input_kind,
                                       settings=self.settings,
                                       suggestion=suggestion, menu=menu)
        self.last_content = str(raw_text)
        self.last_input_kind = input_kind
        # 票 A-6：用查询文本给当前标签命名；图片查询没有文字用兜底名。
        if self._shell is not None and hasattr(self._shell, "set_session_label"):
            label_text = (raw_text if input_kind != "image_screenshot"
                          else "图片查询")
            self._shell.set_session_label(
                getattr(self._shell, "current_session_id", 0), label_text)
        # 新内容 = 新会话：上一轮结果页的追问历史与 system 不再适用。
        self._chat_history = []
        self._chat_system = ""
        self._active_render_target = None
        self._pending_warning = ""
        self._pending_content = self.last_content
        self._last_fields_html = ""
        self._last_fields_kind = ""
        # 文本事件进入时清掉上一张图，避免普通文本查询误带图片、也释放内存。
        # 图片事件在 app.py 里是先 set_chart_image 再 feed_clipboard，这里不动。
        if input_kind != "image_screenshot":
            self._chart_image = None
        self._last_detect_kwargs = {
            "input_kind": input_kind, "suggestion": suggestion, "menu": menu}
        self.events.append({"type": "feed", "payload": payload})
        if self._shell is not None:
            self._shell.set_page("detect")
            self._shell.feed(payload)
        return payload

    def _rebuild_menu_for_category(self, category_id: str):
        """按选中的决策模型类别重建查询方式，和原生 on_category 对齐。

        有本次路由结果就直接用；没有（比如启动时空原文喂页）则本地合成
        一个 Suggestion，只读本地特征/规则，不联网、不读 Key。
        """
        from ...models import AssetRef, InputEnvelope, PolicyResult
        from ...suggest import build_menu, suggest

        kwargs = self._last_detect_kwargs
        suggestion = kwargs.get("suggestion")
        if suggestion is None:
            text = self.last_content or ""
            if kwargs.get("input_kind") == "image_screenshot" and self._chart_image:
                raw, mime = self._chart_image
                asset = AssetRef(asset_id="web-shot", mime=mime,
                                 sha256=hashlib.sha256(raw).hexdigest(),
                                 local_path="", width=0, height=0)
                env = InputEnvelope.for_image(asset, source="screenshot",
                                              text=text)
            else:
                env = InputEnvelope.for_text(text)
            suggestion = suggest(env, PolicyResult(level="ALLOW"), self.settings)
        return build_menu(suggestion, self.settings, self.prefs,
                          category_id=category_id)

    def _on_category_selected(self, name: str):
        """HTML 初判页手动切换类别：重建菜单后重喂初判页，不重发模型请求。"""
        selected = str(name or "")
        self.events.append({"type": "category_selected", "name": selected})
        if self._shell is None:
            return None
        call_kwargs = dict(self._last_detect_kwargs)
        try:
            menu = self._rebuild_menu_for_category(selected)
            call_kwargs["menu"] = menu
            # 后续「返回初判」也延续用户选中的类别，不被旧菜单拉回去。
            self._last_detect_kwargs["menu"] = menu
            self._last_detect_kwargs["category_id"] = selected
        except Exception:
            # 菜单重建失败时退回原菜单，至少类别名和四角度卡仍随选择更新。
            pass
        payload = build_detect_payload(
            self.last_content, settings=self.settings,
            category_id=selected, **call_kwargs)
        self._shell.feed(payload)
        return payload

    def _back_to_detect(self):
        """结果页返回初判：切回 detect 页并重喂最近一次原文。"""
        self.events.append({"type": "back_to_detect"})
        if self._shell is None:
            return None
        self._shell.set_page("detect")
        payload = build_detect_payload(
            self.last_content, settings=self.settings,
            **self._last_detect_kwargs)
        self._shell.feed(payload)
        return payload

    def _on_intent(self, intent_id: str):
        return self.submit_intent(intent_id, content=self.last_content)

    def _on_fixed(self, template_id: str):
        self.select_fixed("text", template_id=template_id)
        return self._request(template_id=template_id)

    def _on_custom(self, instruction: str):
        """票 38：底部描述框走票 32 通用组装；指令挂在原文上，不覆盖查询对象。"""
        selection = self._selection("general.freeform", self.last_content)
        selection = replace(selection, custom_instruction=str(instruction))
        composed = build_request_prompt(selection, self.settings,
                                        content=self.last_content)
        rec: dict = {"path": "compose_prompt", "intent_id": "general.freeform",
                     "prompt": composed.prompt, "query_type": composed.query_type}
        self.events.append({"type": "intent", "record": rec})
        rec["request"] = self._request(intent_id="general.freeform",
                                       composed=composed,
                                       content=self.last_content,
                                       display_content=(
                                           self.last_content
                                           + "\n用户要求：" + str(instruction)))
        return rec

    def _on_followup(self, text: str):
        """结果页追问：自由作答 + 历史，不再套第一次的 JSON 输出契约。

        与原生 app.on_followup 同语义：system 保留上一轮的领域/角色/角度，
        只把末尾「严格 JSON」契约换成自由作答规则；「原问题 / 上轮回答」
        通过 gateway 的 history 传递，所以可以连续追问。
        """
        question = str(text or "").strip()
        if not question:
            return None
        if self._active_render_target is not None:
            # 选了生图模板的查询方式：追问改写图表，不再走自由作答。
            from .render_routes import fixed_id_for
            target = self._active_render_target
            fixed_id = fixed_id_for(target) or target
            content = (question + "\n" + self.last_content).strip()
            from .render_routes import GENERIC_RENDER_ROUTES
            route = next((r for r, f in GENERIC_RENDER_ROUTES.items()
                          if f == fixed_id), None)
            return self._start_chart_request(
                fixed_id, content=content, render_route=route,
                trigger="followup")
        history = list(self._chat_history[-6:])
        system = followup_system(self._chat_system)
        rec = {"type": "followup", "question": question,
               "prompt": system, "history": history}
        self.events.append(rec)
        rec["request"] = self._request(
            content=question, system_override=system,
            history=history, followup=True)
        return rec

    def _on_page_change(self, name: str) -> None:
        """票 38：切到设置页时把当前配置回填到九页控件。"""
        if name != "settings" or self._shell is None:
            return
        from .settings_io import build_settings_payload
        self._shell.feed(build_settings_payload(
            self.settings, selected_route=self._selected_item_id()))

    def _on_setting_change(self, page: str, name: str, value: str) -> None:
        self.settings_draft[(str(page), str(name))] = str(value)
        self.events.append({"type": "settings_draft", "page": page,
                            "name": name, "value": value})

    def _on_settings_save(self):
        """改->草稿->落盘->消费；校验失败只回错误页，不写盘。"""
        from .settings_io import save_draft
        fresh, errors = save_draft(self.settings, self.settings_draft)
        if errors:
            self.settings_error = errors[0]
            if self._shell is not None:
                self._shell.feed({"page": "settings", "status": "invalid",
                                  "error": errors[0]["message"],
                                  "jump_page": errors[0]["page"]})
            return None
        self.settings_error = None
        self.settings = fresh
        self.settings_draft = {}
        # 票 46：模型配置（端点/Key/模型名）保存后必须重建网关，否则
        # HTML 请求路径仍用启动时的旧配置——改了像没改。
        self._rebuild_gateway()
        self._notify_settings_saved()
        self.events.append({"type": "settings_saved"})
        if self._shell is not None:
            self._shell.feed({"page": "settings", "status": "saved"})
        return fresh

    def _notify_settings_saved(self) -> None:
        """两条保存路径统一回调 StudioApp：让判定/菜单按新配置重算。

        WebShell 保存只更新 chain 自己的 settings/gateway；app 侧 self.settings
        和已打开标签的判定仍是启动时的旧配置。回调由 StudioApp 注入（缺省为空，
        旁路探针不受影响）。传 data dict 给 reload_settings 复用现成逻辑。
        """
        cb = getattr(self, "on_settings_saved", None)
        if callable(cb):
            cb(getattr(self.settings, "data", {}) or {})

    def _rebuild_gateway(self) -> None:
        """设置落盘后按新配置重建网关，让端点/Key/模型名立即生效。

        真网关原地换配置：StudioApp 持有同一实例引用，原生路径也跟着生效。
        单独成方法便于测试替换。
        """
        from ...desktop.gateway import Gateway, GatewayConfig
        cfg = GatewayConfig.for_desktop(self.settings)
        if isinstance(self.gateway, Gateway):
            self.gateway.config = cfg
        else:
            self.gateway = Gateway(cfg)

    def _selected_item_id(self) -> str:
        # 字段操作只关心「提示词模板」页选中的模板。draft 里可能同时有
        # 「查询方式」「其他视角」等页写入的同名 __selected_item_id
        # （draft 现在跨 commit 保留），必须优先取提示词模板页那条，
        # 否则字段卡会按查询方式子项 id 去解析，导致刷新后字段错乱。
        explicit = self.settings_draft.get(("提示词模板", "__selected_item_id"))
        if explicit:
            return str(explicit)
        for (_page, name), value in self.settings_draft.items():
            if name == "__selected_item_id":
                return str(value)
        return ""

    def _commit_settings_data(self, data: dict, label: str) -> None:
        from .settings_actions import commit
        # 提交会清空 settings_draft（抹掉前端 emitChange 写入的
        # __selected_item_id）。清空前记住选中 id，刷新时回传给 combo，
        # 否则新建模板/类别后下拉框被冲回「请选择模板」，字段按钮失效。
        selected_route = self._selected_item_id()
        self.settings = commit(self.settings, data)
        self.settings_draft = {}
        if selected_route:
            self.settings_draft[("提示词模板", "__selected_item_id")] = selected_route
        self.events.append({"type": "settings_item", "action": label})
        self._refresh_settings_page()

    def _on_setting_item_add(self, kind: str, payload_json: str) -> None:
        from .settings_actions import add_item, parse_payload
        from ...cards import CardValidationError
        base = copy.deepcopy(getattr(self.settings, "data", {}) or {})
        try:
            data = add_item(base, kind, parse_payload(payload_json),
                            selected_id=self._selected_item_id())
        except (CardValidationError, ValueError, TypeError) as exc:
            self._feed_settings_error(str(exc), "settings")
            return
        self._commit_settings_data(data, f"add:{kind}")

    def _on_setting_item_remove(self, kind: str, item_id: str) -> None:
        from .settings_actions import remove_item
        from ...cards import CardValidationError
        base = copy.deepcopy(getattr(self.settings, "data", {}) or {})
        try:
            data = remove_item(base, kind, item_id)
        except (CardValidationError, ValueError, TypeError) as exc:
            self._feed_settings_error(str(exc), "settings")
            return
        self._commit_settings_data(data, f"remove:{kind}")

    def _on_setting_item_update(self, kind: str, item_id: str,
                                payload_json: str) -> None:
        from .settings_actions import parse_payload, update_item
        from ...cards import CardValidationError
        base = copy.deepcopy(getattr(self.settings, "data", {}) or {})
        try:
            data = update_item(base, kind, item_id, parse_payload(payload_json))
        except (CardValidationError, ValueError, TypeError) as exc:
            self._feed_settings_error(str(exc), "settings")
            return
        self._commit_settings_data(data, f"update:{kind}")

    def _on_setting_item_move(self, kind: str, item_id: str, delta: int) -> None:
        from .settings_actions import move_item
        from ...cards import CardValidationError
        base = copy.deepcopy(getattr(self.settings, "data", {}) or {})
        try:
            data = move_item(base, str(kind), str(item_id), int(delta))
        except (CardValidationError, ValueError, TypeError) as exc:
            self._feed_settings_error(str(exc), "settings")
            return
        self._commit_settings_data(data, f"move:{kind}")

    def _refresh_settings_page(self) -> None:
        if self._shell is None or self._shell.current_page != "settings":
            return
        from .settings_io import build_settings_payload
        self._shell.feed(build_settings_payload(
            self.settings, selected_route=self._selected_item_id()))

    def _on_setting_action(self, page: str, name: str) -> None:
        """无配置键按钮：浏览/打开/刷新/整理/恢复默认。"""
        data = copy.deepcopy(getattr(self.settings, "data", {}) or {})
        if name == "library_browse":
            from PySide6.QtWidgets import QFileDialog
            chosen = QFileDialog.getExistingDirectory(
                self._shell, "选择知识库目录",
                str(data.get("desktop_library_dir") or ""))
            if chosen:
                data["desktop_library_dir"] = chosen
                self._commit_settings_data(data, "library_browse")
            return
        if name == "library_open":
            from PySide6.QtCore import QUrl
            from PySide6.QtGui import QDesktopServices
            target = str(data.get("desktop_library_dir") or "")
            if target and Path(target).is_dir():
                QDesktopServices.openUrl(QUrl.fromLocalFile(target))
            return
        if name == "reset":
            # 票 45：恢复出厂保留密钥/端点，与原生 _reset_to_baseline 同语义。
            self._on_settings_reset()
            return
        if name in ("library_refresh", "library_tidy"):
            self.events.append({"type": "settings_action", "name": name})
            self._refresh_settings_page()
            return
        if self._shell is not None:
            self._shell.feed({"page": "settings", "status": "invalid",
                              "error": f"未实现的动作：{name}"})

    # --- 票 45：高级设置 JSON 应用 / 四按钮语义 -------------------------
    def _apply_settings_data(self, data: dict, label: str, *, keep_draft=False):
        """结构化变更统一落盘入口；keep_draft 用于「应用不关闭」保留草稿。"""
        from .settings_actions import commit
        self.settings = commit(self.settings, data)
        if not keep_draft:
            self.settings_draft = {}
        self.events.append({"type": "settings_item", "action": label})
        self._refresh_settings_page()
        self._notify_settings_saved()
        return self.settings

    def _on_decision_json(self, json_text: str) -> None:
        """决策配置 JSON：拆 _instructions + 类别，派生模板，写错给具名错误。"""
        from ...desktop.gateway import SYSTEMONE_INSTRUCTIONS
        try:
            payload = json.loads(str(json_text or "{}"))
        except (ValueError, TypeError) as exc:
            self._feed_settings_error("JSON 解析失败：" + str(exc), "拦截")
            return
        if not isinstance(payload, dict):
            self._feed_settings_error("JSON 顶层必须是对象", "拦截")
            return
        payload = dict(payload)
        instructions = payload.pop("_instructions", "")
        current = copy.deepcopy(getattr(self.settings, "data", {}) or {})
        data, errors = apply_decision_model_json(
            current,
            json.dumps(payload, ensure_ascii=False))
        if errors:
            self._feed_settings_error("；".join(errors), "拦截")
            return
        if not str(instructions or "").strip() or instructions == SYSTEMONE_INSTRUCTIONS:
            data["decision_model_instructions"] = ""
        else:
            data["decision_model_instructions"] = str(instructions)
        self._apply_settings_data(data, "decision_json")
        if self._shell is not None:
            self._shell.feed({"page": "settings", "status": "applied",
                              "error": "已应用并派生模板"})

    def _on_route_json(self, route_id: str, json_text: str) -> None:
        """模板 JSON：整包写回一条路由，校验失败给具名错误。"""
        data = copy.deepcopy(getattr(self.settings, "data", {}) or {})
        route_id = str(route_id or "")
        if route_id not in (data.get("routes") or {}):
            # 可编辑生图路由首次编辑：先按需落一份出厂副本，再走 settings
            # 的通用校验/写回，不碰固定只读模板本身。
            from .render_routes import default_route_pack
            seed = default_route_pack(route_id)
            if seed is not None:
                data.setdefault("routes", {})[route_id] = seed
        data, errors = apply_route_template_json(
            data, route_id, str(json_text or ""))
        if errors:
            self._feed_settings_error("；".join(errors), "提示词模板")
            return
        self._apply_settings_data(data, "route_json")
        if self._shell is not None:
            self._shell.feed({"page": "settings", "status": "applied",
                              "error": "已应用模板 JSON"})

    def _feed_settings_error(self, message: str, page: str) -> None:
        self.settings_error = {"page": page, "message": message}
        self.events.append({"type": "settings_error", "page": page,
                            "message": message})
        if self._shell is not None:
            self._shell.feed({"page": "settings", "status": "invalid",
                              "error": message, "jump_page": page})

    def _on_settings_cancel(self) -> None:
        """取消：丢弃未保存草稿，按当前落盘配置回填，不关闭窗口。"""
        self.settings_draft = {}
        self.settings_error = None
        self.events.append({"type": "settings_cancel"})
        self._refresh_settings_page()

    def _on_settings_confirm(self) -> None:
        """确认＝保存并关闭：先落盘草稿，成功则隐藏设置页。"""
        self._on_settings_save()
        if self.settings_error is None and self._shell is not None:
            self.events.append({"type": "settings_confirm"})
            # 票 47：隐藏前必须切回 detect。否则 current_page 永远停在
            # settings，票 46 的 A 方案守卫会把之后每一次复制都吞掉——
            # 用户看到的现象就是"确认设置后复制不再弹初判"。ESC 路径走
            # _back_to_detect 会切页，只有「确认」这条关闭路径漏了。
            self._shell.set_page("detect")
            self._shell.hide()

    def _on_settings_reset(self) -> None:
        """恢复最初设置：保留密钥与端点，清自定义，二次确认由 HTML 承担。"""
        baseline = copy.deepcopy(getattr(load_defaults(), "data", {}) or {})
        current = copy.deepcopy(getattr(self.settings, "data", {}) or {})
        keep = (
            ("main_model_key", "main_model_config"),
            ("main_model_api_url", "main_model_config"),
            ("main_model_name", "main_model_config"),
            ("main_model_key", "decision_model_config"),
            ("main_model_api_url", "decision_model_config"),
            ("main_model_name", "decision_model_config"),
            ("desktop_api_key", None), ("desktop_api_url", None),
            ("desktop_vision_api_key", None), ("desktop_vision_api_url", None),
        )
        for key, section in keep:
            src = current.get(section) if section else current
            value = (src or {}).get(key) if isinstance(src, dict) else None
            if not value:
                src2 = getattr(self.settings, "get", None)
                value = (src2(key, "") if callable(src2) else "")
            if value:
                if section:
                    baseline.setdefault(section, {})[key] = value
                else:
                    baseline[key] = value
        self._apply_settings_data(baseline, "reset")
        self.events.append({"type": "settings_reset"})

    def _selection(self, intent_id: str, content: str):
        if hasattr(self.settings, "selection"):
            found = self.settings.selection(intent_id=intent_id,
                                            content=content)
            if found is not None:
                return found
        return UserSelection(
            request_id=new_id("req"), envelope_id=new_id("env"),
            domain_id="general", intent_id=intent_id, format_id="static")

    def _render_target_for_intent(self, intent_id: str):
        """查询方式子项的 render_route / followup_route 是否指向生图模板。

        返回 ``(可编辑路由 id, 固定渲染器 id, 来源字段)``；普通查询方式返回 None。
        """
        from .render_routes import fixed_id_for
        data = getattr(self.settings, "data", {}) or {}
        for item in data.get("intents") or []:
            if not isinstance(item, dict) or str(item.get("id") or "") != str(intent_id):
                continue
            for key in ("render_route", "followup_route"):
                route = str(item.get(key) or "")
                fixed = fixed_id_for(route)
                if fixed:
                    return route, fixed, key
        return None

    def _render_pair_warning(self, intent_id: str, route: str) -> str:
        """A 方案配对校验：生图模板与提示词模板没对齐时返回具名提示。

        两段链路靠 render_route 触发，但提示词模板位（template_route）若停在
        别的普通模板，用户会以为在用生图模板，实际却发出那个模板的 JSON 契约
        ——这正是「生图请求带着明显 JSON 结构、组装没成功」的来源。设置页的
        change 联动会把两位自动对齐；这里是后端兜底，提示用户回去配对。
        """
        from .render_routes import fixed_id_for
        if not fixed_id_for(route):
            return ""
        data = getattr(self.settings, "data", {}) or {}
        for item in data.get("intents") or []:
            if not isinstance(item, dict) or str(item.get("id") or "") != str(intent_id):
                continue
            tpl = str(item.get("template_route") or "")
            if tpl and tpl != route and not fixed_id_for(tpl):
                return ("生图模板「%s」与提示词模板「%s」不匹配：本次改用普通查询，"
                        "请到设置页→查询方式把该子项的提示词模板也选成同一生图模板。"
                        % (route, tpl))
        return ""

    def _editable_prompt_for_first_stage(self, intent_id: str,
                                          content: str = "") -> str:
        """票 47 D3：第一段用「唯一事实源 + 输出契约」真请求模型。

        用户 2026-12-07 最终拍板：FREEFORM_TEMPLATE（提示词页那张可增删字段的
        卡）是全部提示词的唯一事实源；"固定契约"就是这张卡的字段描述渲染出的
        CONTRACT_TEMPLATE。生图两段链路的第一段也是一次普通自由查询——用这张
        卡的正文 + 字段契约请求模型，模型按字段返回 JSON，第二段把它转成图表
        数据简报后喂固定生图模板。不再用自由文本骨架，也不再刻意剥契约。

        生图子项若把 template_route 指向 gen.*（派生 id，未落盘），直连
        build_request_prompt 会抛"主路由不存在"——这里走 freeform_prompt 自由
        路径，正文与字段都取 freeform_template 权威，天然绕开悬空引用。用户为
        生图子项写的专属要求放 prompt_override，作为 custom_instruction 注入。
        """
        from ...prompts import freeform_prompt
        data = getattr(self.settings, "data", {}) or {}
        item = None
        for it in data.get("intents") or []:
            if isinstance(it, dict) and str(it.get("id") or "") == str(intent_id):
                item = it
                break
        custom = ""
        if item is not None:
            custom = str(item.get("prompt_override") or "").strip()
        if not custom:
            custom = ("把输入内容整理成适合生成图表的数据描述："
                      "列出主题、维度或类别、数值与单位、以及它们之间的相互关系")
        try:
            composed = freeform_prompt(
                custom, settings=self.settings,
                scope=f"query_method:{intent_id}",
                content=content or self.last_content or "（见随请求附带的输入内容）")
            return composed.prompt
        except Exception:
            return ""

    def _start_chart_request(self, fixed_id: str, *, content: str,
                             intent_id: str = "", render_route: str | None = None,
                             trigger: str = "intent"):
        """方案 B 两步链路：先 to_chart_brief，再走固定渲染器出图。

        第一段在工作线程做（图片视觉请求不阻塞界面线程），拿到简报后以
        ``brief_override`` 交给 ``_request`` 做第二段，避免把简报再当原文
        抽一遍。结果仍由 ``_render_fixed_result`` 铺进 HTML 结果页。
        """
        from .chart_conversion import first_stage_prompt, to_chart_brief
        self.select_fixed("text", template_id=fixed_id)
        self._active_render_target = render_route or fixed_id
        rec: dict[str, object] = {"path": "two_stage", "template_id": fixed_id,
                     "render_route": render_route or "", "trigger": trigger,
                     "content": content}
        self.events.append({"type": "two_stage", "record": rec})

        # 票 47 D3：第一段用「唯一事实源 + 输出契约」真发模型，模型按字段返回
        # JSON；convert() 里再 json_to_brief 把字段 JSON 展平成图表数据简报。
        # 模板位在主线程外备好，避免工作线程期间配置串扰。
        first_prompt = ""
        try:
            if intent_id:
                first_prompt = self._editable_prompt_for_first_stage(
                    intent_id, content or self.last_content)
        except Exception as exc:
            rec["first_stage_error"] = str(exc)

        def convert():
            from .chart_conversion import json_to_brief
            image = (self._chart_image
                     if self.last_input_kind == "image_screenshot" else None)
            brief, stage = "", ""
            if first_prompt:
                raw, raw_stage = first_stage_prompt(
                    first_prompt, content or self.last_content,
                    gateway=self.gateway, image=image)
                rec["first_stage_raw"] = raw[:4000]
                if raw:
                    # 模型按字段 JSON 契约返回；展平成简报喂第二段固定模板。
                    # 展平失败（模型没按 JSON 答）时直接用原文兜底，不虚构。
                    flat, flat_stage = json_to_brief(raw)
                    if flat:
                        brief, stage = flat, flat_stage
                    else:
                        brief, stage = raw, raw_stage + ":raw"
            rec["brief_stage"] = stage
            if not brief:
                # 网关不可用/第一段失败：回落零 token 本地简报，保证能出图。
                brief, stage = to_chart_brief(
                    content or self.last_content, input_kind=self.last_input_kind,
                    settings=self.settings, gateway=self.gateway, image=image)
                rec["brief_stage"] = "local_fallback:" + stage
            rec["brief"] = brief
            rec["request"] = self._request(
                template_id=fixed_id, render_route=render_route,
                intent_id=intent_id, content=brief,
                brief_override=(brief, stage))

        threading.Thread(target=convert, daemon=True).start()
        return rec

    def _vision_intent_meta(self, intent_id: str) -> dict | None:
        """图片方式在配置里的原始 dict（含 prompt_override / followup_route）。"""
        data = getattr(self.settings, "data", {}) or {}
        for item in data.get("intents") or []:
            if isinstance(item, dict) and str(item.get("id") or "") == str(intent_id):
                return item
        return None

    def _pinned_followup_intent(self, followup: str) -> str:
        """followup_route 指向的下游模板 → 该模板第一条可用查询方式 id。

        与原生 app.py:641 _pinned_intent 同语义；配置层离线实现，不依赖 app.py
        （冻结、且 WebShell 不创建它）。空串表示这条方式本就不续跑；auto 已
        废弃（老配置由 migrate_vision_routes 迁到具体模板），这里不特判。
        """
        if not followup:
            return ""
        data = getattr(self.settings, "data", {}) or {}
        routes = data.get("routes") or {}
        candidates = [i for i in data.get("intents") or []
                      if isinstance(i, dict) and i.get("enabled")
                      and str(i.get("primary_route") or "") == followup
                      and followup in routes]
        if not candidates:
            return ""
        candidates.sort(key=lambda i: int(i.get("order") or 0))
        return str(candidates[0].get("id") or "")

    def _start_followup_two_stage(self, intent_id: str, followup: str,
                                  content: str, meta: dict, *, image_mode: bool):
        """「指定模板」两段式（图片和文本通用）：第一段结果 → 按模板组装二次查询。

        第一段随输入类型分流：
          - 图片模式：用图片方式的 prompt_override 让主模型多模态识别成文字（带图、
            不带输出契约）——这是 OCR「提取文字与公式」的识别步骤。
          - 文本模式：用本查询方式自己的提示词正常查一次，拿到第一段结果。

        第二段完全相同：把第一段结果当 content，按 followup 目标模板的输出契约
        组装（不带图）再请求一次；``box["intent_id"]`` 指向目标方式，_deliver
        据此按第二次查询的模板渲染，所以页面显示的是二次查询的结果。

        ``followup_route=""``（直接呈现）不进这里，走单次查询原样显示。
        两步都在同一工作线程顺序执行，复用 _dispatcher.finished → _deliver，
        UI 不卡、无线程嵌套。
        """
        gw = self.gateway
        if gw is None or not gw.config.enabled:
            self.events.append({"type": "vision_two_stage_skipped",
                                "reason": "no_gateway"})
            return {"path": "preview"}
        image = None
        if image_mode:
            get = getattr(self.settings, "get", lambda *_a, **_k: False)
            follow_image = bool(get("desktop_followup_image", True)) \
                if callable(get) else True
            image = self._chart_image if follow_image else None
        pinned = self._pinned_followup_intent(followup)
        # 票 A-3：主线程捕获发起会话 id，回填时定向；worker 线程不写会话状态。
        origin_session = (getattr(self._shell, "current_session_id", None)
                          if self._shell is not None else None)

        def work():
            target_intent = pinned or intent_id
            box = {"template_id": None, "intent_id": target_intent,
                   "composed": None, "content": content, "followup": False,
                   "question": content, "render_route": "", "history": (),
                   "session_id": origin_session}
            try:
                # 第一段：图片→识别文字 / 文本→本方式查询结果
                if image_mode:
                    first_prompt = str(meta.get("prompt_override") or "").strip() \
                        or "识别图片中的文字与公式，公式用 LaTeX 表示，只返回识别结果。"
                    first = gw.explain(first_prompt, content, image=image)
                else:
                    first_composed = build_request_prompt(
                        self._selection(intent_id, content), self.settings,
                        content=content)
                    first = gw.explain(first_composed.prompt, content)
                first_text = str(getattr(first, "raw", "") or "").strip()
                if not first.ok or not first_text:
                    box["error"] = (str(getattr(first, "error", "") or "")
                                    or ("图片识别没有返回文字" if image_mode
                                        else "第一次查询没有返回内容"))
                    self._dispatcher.finished.emit(box)
                    return
                # 第二段：第一段结果 → 按目标模板组装（不带图）
                composed = build_request_prompt(
                    self._selection(target_intent, first_text), self.settings,
                    content=first_text)
                box["composed"] = composed
                box["content"] = first_text
                # 票 A-3：system 随 box 回主线程写，工作线程不直接改会话状态。
                box["chat_system"] = composed.prompt
                box["result"] = gw.explain(composed.prompt, first_text)
            except BaseException as exc:
                box["error"] = exc
            self._dispatcher.finished.emit(box)

        threading.Thread(target=work, daemon=True).start()
        self.events.append({"type": "vision_two_stage", "intent_id": intent_id,
                            "followup": followup, "pinned": pinned,
                            "image_mode": image_mode})
        return {"path": "pending", "two_stage": True}

    def _start_vision_two_stage(self, intent_id: str, followup: str,
                                content: str, meta: dict):
        """图片识别两步组装的兼容入口（保留方法名与调用点）。"""
        return self._start_followup_two_stage(
            intent_id, followup, content, meta, image_mode=True)

    def submit_intent(self, intent_id: str, *, content: str = ""):
        content = content or self.last_content
        # 「指定模板」两段式：本方式配了 followup_route 就先查一次、再把结果
        # 按目标模板组装二次查询，页面显示第二次结果（图片和文本都生效）。
        # followup 为空（直接呈现）保持单次查询原样；生图方式优先走自己的
        # 两段生图链路，不被这里接管。
        meta = self._vision_intent_meta(intent_id)
        followup = str((meta or {}).get("followup_route") or "")
        if followup and self._render_target_for_intent(intent_id) is None:
            if self.last_input_kind == "image_screenshot" and self._chart_image:
                return self._start_vision_two_stage(
                    intent_id, followup, content, meta or {})
            return self._start_followup_two_stage(
                intent_id, followup, content, meta or {}, image_mode=False)
        target = self._render_target_for_intent(intent_id)
        if target is not None:
            route, fixed_id, source = target
            # A 方案：第一段用任意可编辑提示词模板（template_route），第二段用
            # 固定生图模板；两者本就不同名，不再做 B 方案的"必须配对"校验
            # （那个校验会把正常的两段配置误判成错误，退回带 JSON 契约的普通查询）。
            return self._start_chart_request(
                fixed_id, content=content, intent_id=intent_id,
                render_route=route, trigger=source)
        selection = self._selection(intent_id, content)
        try:
            composed = build_request_prompt(selection, self.settings, content=content)
        except ValueError as exc:
            # 配置里可能存在不 belong 意图集的 id（如视图 id 'debate' 被当成
            # 查询方式提交）。绝不把 ValueError 冒泡到 UI——返回具名错误记录，
            # 让界面显示原因而不是把 traceback 塞进搜索框。
            err = {"path": "error", "intent_id": intent_id,
                   "error": str(exc),
                   "message": f"无法识别的查询方式：{intent_id}"}
            self.events.append({"type": "intent_error", "record": err})
            return err
        rec = {"path": "compose_prompt", "intent_id": intent_id,
               "prompt": composed.prompt, "query_type": composed.query_type}
        self.events.append({"type": "intent", "record": rec})
        # 票 34 的调用方仍从返回值读 compose_prompt 记录；真请求结果挂在 request。
        rec["request"] = self._request(intent_id=intent_id, composed=composed,
                                       content=content)
        return rec

    def _feed_render_warning(self, message: str) -> None:
        """记下生图配对警告，正文由 _deliver 回填时一起铺到结果页顶部。

        请求是异步的，这里只暂存 + 台账留痕；_deliver 拼好正文 HTML 后会把
        警告放在最前面，用户与测试都能看到具名提示，而不是静默退回。
        """
        self._pending_warning = str(message)
        self.events.append({"type": "render_warning", "message": message})

    def _feed_result(self, payload: dict, *, first: bool = True):
        """结果铺到 HTML 结果页；无壳时只记台账（旁挂探针路径）。"""
        if first:
            # 追问只往轮次区追加，第一次结果的字段/图表必须原样留着。
            self._last_fields_html = str(payload.get("fields_html") or "")
            self._last_fields_kind = str(payload.get("fields_kind") or "")
            payload = dict(payload)
            payload["result_kind"] = "first"
            payload["reset_thread"] = True
        # 结果页顶栏搜索框显示本次查询内容（与初判页一致）；放大镜/🌐/加号
        # 取它的 value 检索，所以这里必须带原文，不能让搜索框空着。
        payload = dict(payload)
        payload.setdefault("search_text", str(self.last_content or ""))
        payload.setdefault("search_placeholder", "输入要查询的内容")
        self.events.append({"type": "result", "payload": payload})
        if self._shell is not None:
            self._shell.set_page("result")
            self._shell.feed(payload)

    def _feed_followup(self, question: str, answer_html: str,
                       *, error: bool = False) -> dict:
        """追问回填：保留首次结果，把一个问答轮次追加到结果页底部。"""
        payload = {
            "page": "result",
            "result_kind": "followup",
            "reset_thread": False,
            "append_turn": True,
            "turn": {"question": question, "answer_html": answer_html,
                     "error": bool(error)},
            # 同页增量喂数据：这些字段让 qtFeed 不把第一次结果清掉。
            "fields_html": self._last_fields_html,
            "fields_kind": self._last_fields_kind,
        }
        self.events.append({"type": "result_followup", "payload": payload})
        if self._shell is not None:
            self._shell.set_page("result")
            self._shell.feed(payload)
        return payload

    def _request(self, *, intent_id: str = "", template_id: str | None = None,
                 composed=None, content: str = "", display_content: str = "",
                 system_override: str | None = None,
                 history: list[dict] | None = None,
                 followup: bool = False,
                 render_route: str | None = None,
                 brief_override: tuple[str, str] | None = None):
        gw = self.gateway
        if composed is None and not template_id and system_override is None:
            composed = build_request_prompt(
                self._selection(intent_id, content), self.settings,
                content=content)
        # 票 46：硬拦截接回 HTML 请求路径。原生 process_text 用
        # preflight(envelope, settings)，这里对齐：BLOCK 完全静默——不发
        # 请求、不弹结果页、不切页，只留诊断台账。
        from ...models import AssetRef, InputEnvelope
        from ...policy import preflight
        image = None
        if self.last_input_kind == "image_screenshot":
            _followup_image = getattr(self.settings, "get", None)
            if (not followup
                    or bool(_followup_image("desktop_followup_image", True)
                            if callable(_followup_image) else True)):
                image = self._chart_image
        asset = None
        if image:
            raw, mime = image
            asset = AssetRef(asset_id="web-shot", mime=mime,
                             sha256=hashlib.sha256(raw).hexdigest(),
                             local_path="", width=0, height=0)
        # 固定模板路径（_on_fixed）不传 content，实际查询对象是 last_content；
        # 用空串会被 text_is_blank 误判成硬拦截。
        check_text = content or self.last_content
        env = (InputEnvelope.for_image(asset, source="screenshot", text=check_text)
               if asset is not None else InputEnvelope.for_text(check_text))
        policy = preflight(env, self.settings)
        if not policy.allowed:
            reasons = list(policy.block_reasons)
            self.events.append({"type": "blocked", "reasons": reasons})
            return {"path": "blocked", "reasons": reasons}
        if gw is None or not gw.config.enabled:
            # 无 Key 保持基准行为：只出本地预览，绝不发网络请求。
            preview_composed = composed
            if preview_composed is None and system_override is not None:
                preview_composed = ComposedPrompt(
                    prompt=system_override,
                    composition_hash=hashlib.sha256(
                        system_override.encode("utf-8")).hexdigest(),
                    query_type="freeform", fields=("answer",), warnings=())
            if preview_composed is None:
                preview_composed = build_request_prompt(
                    self._selection(intent_id, content), self.settings,
                    content=content)
            if followup:
                self._feed_followup(
                    content, build_preview_html(preview_composed, content))
            else:
                self._feed_result({
                    "fields_html": build_preview_html(preview_composed, content),
                    "fields_kind": "preview",
                })
            return {"path": "preview"}
        template = (get_fixed_template(template_id, spec_dir=self.spec_dir)
                    if template_id else None)
        # A 方案：第二段生图模板固定不可改，prompt 只取出厂 template.prompt。
        # 不再读 gen.* 可编辑路由的正文——提示词是唯一可修改的内容，且只作用
        # 于第一段；生图样式由固定模板声明决定（ADR-011 决定 3）。
        template_prompt = template.prompt if template is not None else ""
        prompt = (system_override if system_override is not None else
                  template_prompt if template is not None else
                  composed.prompt if composed is not None else "")
        if not followup:
            # 第一次请求记住 system 与用户问题，供后续追问带 history。
            self._chat_system = prompt
            self._pending_content = display_content or content
        # 票 A-3：在主线程（切走之前）捕获发起会话 id，随 box 带回主线程回填，
        # 避免用户在请求进行中切到别的标签时，结果串台写到当前会话。
        origin_session = (getattr(self._shell, "current_session_id", None)
                          if self._shell is not None else None)
        # 图片快照已在 preflight 之前于主线程取好（工作线程期间可能换图）。
        def work():
            # 票 37：照搬基准 app.py 的 threading.Thread(target=work, daemon=True)，
            # 只把阻塞的模型请求放工作线程；UI 更新由 _deliver 回主线程。
            box = {"template_id": template_id, "intent_id": intent_id,
                   "composed": composed, "content": content,
                   "followup": followup, "question": content,
                   "render_route": render_route or "",
                   "history": history or (),
                   "session_id": origin_session}
            try:
                if template is not None:
                    # 两段生成：先转换输入，再请求生图模板提示词。
                    # brief_override 供显式「先简报再请求」的调用方传入，
                    # 避免对已经转换过的简报再抽一次数字。
                    if brief_override is not None:
                        brief, stage = brief_override
                    else:
                        from .chart_conversion import to_chart_brief
                        brief, stage = to_chart_brief(
                            content, input_kind=self.last_input_kind,
                            settings=self.settings, gateway=gw,
                            image=image)
                    box["brief"] = brief
                    box["brief_stage"] = stage
                    box["result"] = gw.explain(template_prompt + "\n\n" + brief,
                                               brief)
                else:
                    # 普通图片查询（含自定义输入）：必须把图片一起发给多模态
                    # 模型，否则请求体里只有字面量「[图片]」，模型答非所问。
                    # 追问走自由作答：system 已换掉 JSON 契约，history 带上下文。
                    box["result"] = gw.explain(
                        prompt, content, image=image, history=history or ())
            except BaseException as exc:  # 工作线程异常必须带回主线程
                box["error"] = exc
            self._dispatcher.finished.emit(box)

        threading.Thread(target=work, daemon=True).start()
        return {"path": "pending"}

    def _record_chat(self, box, result) -> None:
        """记录问答轮次：第一次开会话，追问追加（最多最近 4 轮）。"""
        raw = str(getattr(result, "raw", "") or "")
        if not raw.strip():
            return
        if box.get("followup"):
            self._chat_history.append({"role": "user",
                                       "content": str(box.get("question") or "")})
            self._chat_history.append({"role": "assistant",
                                       "content": raw[:6000]})
        else:
            self._chat_history = [
                {"role": "user", "content": self._pending_content or str(
                    box.get("content") or "")},
                {"role": "assistant", "content": raw[:6000]},
            ]
            self._pending_content = ""
        self._chat_history = self._chat_history[-8:]

    def _save_library(self, raw: str, intent_id: str, *, is_followup: bool) -> None:
        """票 45：结果自动存 md（复用原生 library.save_entry，不另写一套）。

        缓存命中/新结果/追问三条路径都调；任何异常只记台账，不影响结果展示。
        """
        try:
            if not getattr(self.settings, "get", lambda *_a, **_k: False)(
                    "desktop_library_enabled", True):
                return
            from ..library import save_entry
            data = getattr(self.settings, "data", {}) or {}
            intents = data.get("intents") or []
            routes = data.get("routes") or {}
            found = next((i for i in intents if isinstance(i, dict)
                          and str(i.get("id")) == str(intent_id)), None) or {}
            primary = str(found.get("primary_route") or "")
            pack = routes.get(primary) or {}
            route_label = str((pack or {}).get("label") or primary or "通用")
            intent_label = str(found.get("label") or "")
            query_type = str((pack or {}).get("query_type") or primary)
            session_id = getattr(self, "_session_id", "")
            followup = "" if is_followup else ""
            descriptors = (pack or {}).get("fields") or []
            path = save_entry(
                self.settings,
                query=self.last_content or str(getattr(self, "_pending_content", "") or ""),
                query_type=query_type, route_label=route_label,
                intent_label=intent_label, followup=followup, raw=raw,
                is_followup=is_followup, session_id=session_id,
                descriptors=descriptors)
            if path is not None:
                self.events.append({"type": "library_saved", "file": str(path.name)})
        except Exception as exc:
            self.events.append({"type": "library_error", "error": str(exc)})

    def _deliver(self, box):
        """票 37：只在界面线程跑——所有 UI 更新切回主线程（基准语义）。

        票 A-3：按 box 的 origin session_id 定向回填。请求在工作线程发起，
        用户可能 meantime 切到别的标签；这里临时把 active 会话指回发起者，
        回填状态与页面注入后再切回用户当前看的会话，避免串台、不打断视线。
        """
        shell = self._shell
        sid = box.get("session_id")
        restore_id = None
        if (shell is not None and isinstance(sid, int)
                and hasattr(shell, "switch_session")
                and sid in getattr(shell, "_sessions", {})):
            restore_id = getattr(shell, "current_session_id", None)
            if restore_id != sid:
                shell.switch_session(sid)
            else:
                restore_id = None
        try:
            return self._deliver_in_session(box)
        finally:
            if restore_id is not None and shell is not None:
                shell.switch_session(restore_id)

    def _deliver_in_session(self, box):
        """在已经定向到目标会话的上下文中执行真正的回填。"""
        # 两步组装把 system 放 box 带回（worker 线程不写会话状态）。
        chat_system = box.get("chat_system")
        if chat_system is not None:
            self._chat_system = str(chat_system)
        followup = bool(box.get("followup"))
        question = str(box.get("question") or "")
        if "error" in box:
            if followup:
                self._feed_followup(question, "<p class='error'>%s</p>" % html.escape(
                    str(box["error"])), error=True)
            else:
                self._feed_result({"fields_html": "", "fields_kind": "error",
                                   "error": str(box["error"])})
            return {"path": "gateway", "ok": False, "fields_kind": "error"}
        result = box["result"]
        self.last_result = result
        # 网络失败/超时会让 raw 为空且 ok=False：必须把错误铺到结果页，
        # 否则用户看到的是空白结果页，误以为请求根本没发出去。
        if not result.ok and not str(result.raw or "").strip():
            text = str(result.error or "模型请求失败")
            if followup:
                self._feed_followup(
                    question, "<p class='error'>%s</p>" % html.escape(text),
                    error=True)
            else:
                self._feed_result({
                    "fields_html": "<p class='error'>%s</p>" % html.escape(text),
                    "fields_kind": "error",
                })
            return {"path": "gateway", "ok": False, "fields_kind": "error"}
        self._record_chat(box, result)
        # 票 45：知识库缓存——成功结果自动落 md（追问走追加同篇）。
        self._save_library(str(result.raw or ""), str(box.get("intent_id") or ""),
                           is_followup=followup)
        template_id = box.get("template_id")
        if template_id:
            return self._render_fixed_result(template_id, result, box)
        if followup:
            # 票 53：追问 markdown 必须和首次结果走同一套渲染，不能直接取
            # result.html——那是 gateway.render_response 把 markdown 包进 <pre>
            # 的产物，result.html 的 renderMath 跳过 PRE 节点 → 公式全不渲染，
            # ###/** 字面显示成 RAW。改走 _render_response_html：合法 JSON 走
            # 字段卡、markdown/纯文本走保公式渲染（含 \[..\] 归一化）。
            answer_html = self._render_response_html(str(result.raw or ""), box)
            self._feed_followup(question, answer_html)
            return {"path": "gateway", "ok": result.ok,
                    "fields_kind": "followup"}
        try:
            data = json.loads(str(result.raw or ""))
        except (ValueError, TypeError):
            data = None
        # 票 48：结果页统一走原生 render_json_result，与 app.py 同一套排版。
        # 旧的 render_structured_fields 把 display_instruction（发给大模型的
        # 💡【读者问…】字段说明）当 <h3> 标题显示，既泄漏提示词又把 JSON 转义
        # 成一坨字符串；render_json_result 只渲染标题+层级、自动清洗前言后记，
        # 是唯一事实源。bad JSON（带说明文字）也由它内部的 _extract_json 救回。
        # 票 53：砍掉"raw 为空保留 gateway html"分支——result.html 是
        # gateway.render_response 的 <pre>/本地卡片产物，让它进 Web 结果页就是
        # RAW 格式内容残留的后门。Web 页只认 _render_response_html 自己渲染的
        # 内容；raw 为空时它返回空壳，由 result.html 的空态处理。
        html_text = self._render_response_html(str(result.raw or ""), box)
        if self._pending_warning:
            warn_html = ("<p style=\"background-color:#fff4ce;color:#7a5b00;"
                         "padding:6px 9px;\">%s</p>"
                         % html.escape(self._pending_warning))
            html_text = warn_html + html_text
            self._pending_warning = ""
        fields_kind = "structured" if isinstance(data, dict) else "text"
        self._feed_result({"fields_html": html_text,
                           "fields_kind": fields_kind})
        return {"path": "gateway", "ok": result.ok,
                "fields_kind": fields_kind}

    def _render_response_html(self, raw: str, box: dict) -> str:
        """用原生渲染器把模型返回铺成标题+层级；参数与 app.py 对齐。

        与 app.py:1001 的 render_json_result 调用同源：font_size/dark 取自
        当前设置，query_text 用本次查询原文（去双标题），section_labels 从
        命中路由的 sections派生（用户在设置页自定义的【标题】仍能生效）。
        """
        from ..json_render import section_label_map
        get = getattr(self.settings, "get", lambda *_a, **_k: None)
        font_size = get("desktop_font_size", 14) if callable(get) else 14
        dark = bool(get("desktop_dark_theme", False)) if callable(get) else False
        try:
            font_size = int(str(font_size))
        except (ValueError, TypeError):
            font_size = 14
        data = getattr(self.settings, "data", {}) or {}
        intents = data.get("intents") or []
        routes = data.get("routes") or {}
        intent_id = str(box.get("intent_id") or "")
        found = next((i for i in intents if isinstance(i, dict)
                      and str(i.get("id") or "") == intent_id), None) or {}
        route_id = str(found.get("template_route") or
                       found.get("primary_route") or "")
        pack = routes.get(route_id) or {}
        labels = section_label_map(pack.get("sections"))

        # 票47 阶段C：按字段 type 呈现优先；无描述符/解析失败时回退冻结渲染器。
        from ..field_presenter import render_fields
        parsed = None
        try:
            parsed = json.loads(str(raw or ""))
        except (ValueError, TypeError):
            parsed = None
        if isinstance(parsed, dict):
            fragment = render_fields(parsed, pack.get("fields") or [], labels=labels)
            if fragment:
                return fragment
        # 票 51（甲方案）：模型返回 markdown/纯文本（json.loads 失败）时，
        # 不再直接回退冻结渲染器——它内部的 latex_to_unicode 会把公式转成
        # Unicode 近似、定界符消失，KaTeX 无从渲染（真实场景：文本查询高斯
        # 积分返回带**读法**的 markdown，公式全变 ∫/√ 且不排版）。
        # 用保公式渲染：占位符保护公式 → 冻结渲染器只做 markdown 结构 → 还原
        # 成 $...$/$$...$$ 交给 Web 结果页 KaTeX。桌面弹窗不走本分支，不变。
        from .markdown_latex import render_markdown_preserving_latex
        return render_markdown_preserving_latex(
            str(raw or ""), font_size=font_size, dark=dark)

    def _render_fixed_result(self, template_id: str, result, box=None):
        """固定模板成功时把图直接铺进 HTML 结果页，不另开系统窗口。

        2026-12-09 决策：砍掉 D 方案"数据不足随机赋值＋说明"示意图兜底。
        校验失败一律显示明确错误原因，不编造示意数值——避免用户把示意
        当成真实数据，也让两段链路的对齐问题暴露出来而不是被兜底掩盖。
        """
        template = get_fixed_template(template_id, spec_dir=self.spec_dir)
        validation = validate_fixed_response(template, result.raw)
        if not validation.ok:
            self._feed_result({
                "fields_html": "",
                "fields_kind": "fixed_error",
                "fixed_error_html": render_error_html(validation.error),
                "fixed_stage": "validate",
                "brief_stage": str((box or {}).get("brief_stage") or ""),
            })
            self.events.append({"type": "fixed_validation_failed",
                                "error": validation.error})
            return {"path": "fixed", "ok": False, "error": validation.error}
        self._feed_result({
            "fields_html": "",
            "fields_kind": "chart",
            "chart_code": validation.code,
            "chart_libraries": [template.library],
            "fixed_stage": "done",
            "brief_stage": str((box or {}).get("brief_stage") or ""),
        })
        return {"path": "fixed", "ok": True,
                "template_id": template_id, "library": template.library}

    def select_fixed(self, entry: str, *, template_id: str | None = None,
                     followup_route: str | None = None):
        class _Tab:
            pass
        tab = _Tab()
        template = mark_selection(tab, entry, template_id=template_id,
                                  followup_route=followup_route,
                                  spec_dir=self.spec_dir)
        # 用票 31 的同一 build_render_plan 校验三入口收敛（不渲染，探针才渲染）。
        plan = build_render_plan(template, "")
        rec = {"path": "mark_selection", "entry": entry,
               "template_id": template.template_id, "plan": plan,
               "tab_template_id": tab.fixed_template_id}
        self.events.append({"type": "fixed", "record": rec})
        return rec

    def inject_fake(self, which: str):
        fake = FAKE_RETURNS[which]
        self.events.append({"type": "fake_inject", "which": which})
        return dict(fake)
