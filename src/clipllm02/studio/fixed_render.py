"""票31：固定出图模板（静态图 / 交互图）的出厂加载、格式校验与唯一渲染入口。

设计约束（ADR-012 / 票31）：
- 两个模板出厂内置、锁死不可改；渲染声明挂在模板结构层，提示词正文为空。
- 三入口（文本一步 / 图片直接 / 图片识别后 followup_route）共用同一渲染计划。
- 库绑定写死：交互图 plotly.js，静态图 ECharts + QWebEngine 截 DOM 节点。
- 先按固定格式校验，过了才交本地库画；固定模板失败显示原因，不静默回退。
- 普通结构化结果仍走 json_render.render_json_result 的既有静默回退，本模块不改它。

三个开放项按票面"显式留口"实现，不自行拍板：
C-001 error_scope='fixed_only'；C-002 presentation_authority='template_declaration'；
C-003 settings_visibility='readonly_visible'。
"""
from __future__ import annotations

import html
import json
import os
import re
import time
from dataclasses import dataclass, field
from pathlib import Path

from ..desktop.gateway import clean_output
from ..settings import DEFAULT_SPEC_DIR

FACTORY_FILE = "builtin_render_templates.json"

ENTRY_TEXT = "text"
ENTRY_IMAGE_DIRECT = "image_direct"
ENTRY_IMAGE_FOLLOWUP = "image_followup"
ENTRIES = (ENTRY_TEXT, ENTRY_IMAGE_DIRECT, ENTRY_IMAGE_FOLLOWUP)

# C-001 / C-002 / C-003 的显式留口：用户日后改这几处即可扩大/收窄范围。
ERROR_SCOPE = "fixed_only"
PRESENTATION_AUTHORITY = "template_declaration"
SETTINGS_VISIBILITY = "readonly_visible"


class UnknownTemplateError(ValueError):
    """指定的 id 不是出厂内置的固定出图模板。"""


@dataclass(frozen=True)
class FixedTemplate:
    template_id: str
    label: str
    prompt: str
    presentation: str
    query_type: str
    library: str
    capture: str
    dom_id: str
    selector: str
    required_marker: str
    dragmode: str
    followup_route: str
    enabled: bool
    order: int
    includes: str
    vision: bool
    source_from_decision_model: bool
    display_instructions: dict = field(default_factory=dict)
    storage: dict = field(default_factory=dict)
    fixed_format: dict = field(default_factory=dict)
    settings: dict = field(default_factory=dict)

    @property
    def screenshot_suffix(self) -> str:
        return str(self.storage.get("screenshot_suffix") or ".png")

    @property
    def required_keys(self) -> tuple[str, ...]:
        return tuple(self.fixed_format.get("required_keys")
                     or ("query_type", "code"))

    @property
    def forbidden_urls(self) -> tuple[str, ...]:
        return tuple(self.fixed_format.get("forbidden_urls") or ())


@dataclass(frozen=True)
class Validation:
    ok: bool
    error: str
    code: str
    data: dict | None = None


@dataclass(frozen=True)
class RenderPlan:
    template_id: str
    presentation: str
    library: str
    libraries: tuple[str, ...]
    code: str
    selector: str
    dom_id: str
    capture: str
    dragmode: str
    screenshot_suffix: str


def _factory_path(spec_dir=None) -> Path:
    root = Path(spec_dir) if spec_dir else Path(
        os.environ.get("CLIPLLM02_SPEC_DIR") or DEFAULT_SPEC_DIR)
    return root / FACTORY_FILE


def load_fixed_templates(spec_dir=None) -> tuple[FixedTemplate, ...]:
    """只读出厂数据；没有用户可写路径，改模板必须改代码发版。"""
    path = _factory_path(spec_dir)
    payload = json.loads(path.read_text(encoding="utf-8"))
    return tuple(FixedTemplate(**item) for item in payload["templates"])


def get_fixed_template(template_id: str, *, spec_dir=None) -> FixedTemplate:
    for template in load_fixed_templates(spec_dir):
        if template.template_id == template_id:
            return template
    raise UnknownTemplateError(template_id)


def resolve_template(entry: str, *, template_id: str | None = None,
                     followup_route: str | None = None,
                     spec_dir=None) -> FixedTemplate:
    """三个入口都收敛到同一个出厂模板声明。

    - 文本一步指定：template_id
    - 图片直接输入指定：template_id
    - 图片识别后指定：followup_route（由图片方式的 followup_route 传入）
    """
    if entry not in ENTRIES:
        raise UnknownTemplateError(f"未知入口：{entry}")
    wanted = followup_route if entry == ENTRY_IMAGE_FOLLOWUP else template_id
    if not wanted:
        raise UnknownTemplateError(f"{entry} 未指定固定模板")
    return get_fixed_template(str(wanted), spec_dir=spec_dir)


def validate_fixed_response(template: FixedTemplate, raw: str) -> Validation:
    """先按固定格式校验；不合法时给出可直接显示给用户的具名原因。"""
    prefix = "固定格式校验失败："
    cleaned = clean_output(raw or "")
    if not cleaned:
        return Validation(False, prefix + "模型未返回内容", "")
    try:
        data = json.loads(cleaned)
    except (ValueError, TypeError) as exc:
        return Validation(False, prefix + f"返回不是合法 JSON（{exc}）", "")
    if not isinstance(data, dict):
        return Validation(False, prefix + "返回必须是 JSON 对象", "")

    keys = set(data)
    required = set(template.required_keys)
    missing = sorted(required - keys)
    if missing:
        return Validation(False, prefix + "缺少字段 " + "、".join(missing),
                          "", data)
    extra = sorted(keys - required)
    if extra:
        return Validation(False, prefix + "固定格式不允许字段 "
                          + "、".join(extra), "", data)
    if str(data.get("query_type") or "") != template.query_type:
        return Validation(
            False, prefix + f"query_type 必须是 {template.query_type}，"
            f"实际为 {data.get('query_type')!r}", "", data)
    code = data.get("code")
    if not isinstance(code, str) or not code.strip():
        return Validation(False, prefix + "code 必须是非空字符串", "", data)
    for bad in template.forbidden_urls:
        # `data:` 只在后面跟 MIME 类型时才是 URL；ECharts 的 `data:[1,2]`
        # 是普通字段名，不能误判成违规链接。
        hit = (re.search(r"data:[A-Za-z]", code)
               if bad == "data:" else bad in code)
        if hit:
            return Validation(False, prefix + f"code 含被禁止的 URL {bad}"
                              "（沙箱只允许 qrc）", "", data)
    if template.required_marker not in code:
        return Validation(False, prefix + "code 未调用绑定的库 "
                          + template.required_marker, "", data)
    if template.dom_id not in code:
        return Validation(False, prefix + "code 缺少 DOM 挂载点 #"
                          + template.dom_id, "", data)
    return Validation(True, "", code, data)


def build_render_plan(template: FixedTemplate, code: str) -> RenderPlan:
    """库绑定只来自模板出厂数据；模型无法在白名单里挑库。"""
    return RenderPlan(
        template_id=template.template_id,
        presentation=template.presentation,
        library=template.library,
        libraries=(template.library,),
        code=code,
        selector=template.selector,
        dom_id=template.dom_id,
        capture=template.capture,
        dragmode=template.dragmode,
        screenshot_suffix=template.screenshot_suffix,
    )


def mark_selection(tab, entry: str, *, template_id: str | None = None,
                   followup_route: str | None = None,
                   spec_dir=None) -> FixedTemplate:
    """三入口选择固定模板后，只在 tab 上记一个字段；不改提示词正文。"""
    template = resolve_template(entry, template_id=template_id,
                                followup_route=followup_route,
                                spec_dir=spec_dir)
    tab.fixed_template_id = template.template_id
    return template


def _default_fixed_viewer(tab):
    """真机：把唯一渲染入口的容器挂到一个独立窗口，图能拖能转。"""
    from PySide6.QtWidgets import QDialog, QVBoxLayout
    from .web.host import RenderContainer

    dialog = QDialog(getattr(tab, "window", None) or None)
    dialog.setWindowTitle("固定出图模板")
    layout = QVBoxLayout(dialog)
    container = RenderContainer(parent=dialog)
    layout.addWidget(container)
    dialog.resize(860, 620)
    tab._fixed_viewer = (dialog, container)
    dialog.show()
    return container


def handle_fixed_result(tab, template_id: str, raw: str, *,
                        shot_dir=None, viewer=None, spec_dir=None) -> dict:
    """结果到达时的固定模板分支：先校验，失败显示原因；成功交唯一渲染入口。

    普通结构化结果不调用本函数，仍走 json_render 的静默回退（C-001）。
    """
    template = get_fixed_template(template_id, spec_dir=spec_dir)
    validation = validate_fixed_response(template, raw)
    if not validation.ok:
        tab.show_result(render_error_html(validation.error),
                        title="固定出图模板失败", error=validation.error)
        return {"ok": False, "stage": "validate",
                "error": validation.error, "html": render_error_html(
                    validation.error), "plan": None}
    shot_path = None
    if shot_dir is not None:
        shot_path = Path(shot_dir) / (
            template.template_id + template.screenshot_suffix)
    result = render_fixed(viewer or _default_fixed_viewer(tab), template, raw,
                          shot_path)
    if not result["ok"]:
        tab.show_result(render_error_html(result["error"]),
                        title="固定出图模板失败", error=result["error"])
    return result


def render_error_html(reason: str) -> str:
    """C-001：仅固定出图模板失败时在屏幕上显示原因，不静默回退、不重试。"""
    return (
        "<h3>固定出图模板渲染失败</h3>"
        "<div class='card'><p style='background-color:#fdecea;color:#b3261e;"
        "padding:8px 10px;'>"
        + html.escape(str(reason), quote=False)
        + "</p><p style='color:#666;'>本次未渲染、未重试、未回退为纯文字。"
        "</p></div>")


def _wait_dom(container, selector: str, timeout_ms: int = 30000):
    """轮询 DOM 节点：库脚本与图表渲染都是异步的，不能只读一次。"""
    from PySide6.QtCore import QEventLoop, QTimer
    deadline = time.monotonic() + timeout_ms / 1000.0
    last = None
    while time.monotonic() < deadline:
        box: dict = {}
        loop = QEventLoop()

        def done(value):
            box["value"] = value
            loop.quit()

        container.page().runJavaScript(
            f"document.querySelectorAll({json.dumps(selector)}).length >= 1",
            done)
        QTimer.singleShot(3000, loop.quit)
        loop.exec()
        last = box.get("value")
        if last:
            return True
        time.sleep(0.2)
    return bool(last)


def render_fixed(container, template: FixedTemplate, raw: str,
                 shot_path=None, *, wait_fn=None, timeout_ms: int = 30000) -> dict:
    """唯一渲染入口：校验 → 绑定本地库 → 画 → 截 DOM 节点存文件。

    返回 dict 必有 ok / stage / error / html / plan；失败时绝不调用
    container.render，也绝不回退到普通结构化结果。
    """
    validation = validate_fixed_response(template, raw)
    if not validation.ok:
        return {"ok": False, "stage": "validate", "error": validation.error,
                "html": render_error_html(validation.error), "plan": None}
    plan = build_render_plan(template, validation.code)
    container.render(plan.code, libraries=plan.libraries)
    ready = (wait_fn or _wait_dom)(container, plan.selector, timeout_ms)
    if not ready:
        error = f"本地库渲染失败：等待 DOM 节点 {plan.selector} 超时"
        return {"ok": False, "stage": "render", "error": error,
                "html": render_error_html(error), "plan": plan}
    shot = ""
    if shot_path is not None and plan.capture == "dom":
        # 等 Chromium 合成器把新一帧画出来，否则 grab() 拿到的是空白/旧帧。
        try:
            from PySide6.QtWidgets import QApplication
            app = QApplication.instance()
            if app is not None:
                app.processEvents()
            time.sleep(1.0)
            if app is not None:
                app.processEvents()
        except ImportError:     # pragma: no cover - 无 Qt 的纯逻辑调用方
            pass
        target = container.capture_dom_node(plan.selector, shot_path)
        shot = str(target)
    dragmode = ""
    if plan.presentation == "interactive":
        dragmode = str(container.js(
            "(function(){try{return window.Plotly && "
            "document.getElementById(%s) && "
            "document.getElementById(%s)._fullLayout && "
            "document.getElementById(%s)._fullLayout.scene.dragmode || '';"
            "}catch(e){return '';}})()"
            % ((json.dumps(plan.dom_id),) * 3)) or "")
    return {"ok": True, "stage": "done", "error": "", "html": "",
            "plan": plan, "ready": True, "shot": shot, "dragmode": dragmode}
