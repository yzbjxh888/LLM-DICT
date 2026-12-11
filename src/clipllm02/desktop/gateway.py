"""可选的真实模型调用与结果渲染。

设计要点：
- **没有配置 API Key 时绝不发请求**，只把本地组装好的 prompt 渲染成预览卡片；
- 有 Key 时走 OpenAI 兼容 /chat/completions，支持超时与取消；
- 模型返回任意内容都能渲染成完整卡片（纯文本 / JSON / 代码围栏 / 空响应）；
- 不写日志、不打印原文与 Key。
"""
from __future__ import annotations

import base64
import html
import json
import os
import re
import threading
import urllib.error
import urllib.request
from dataclasses import dataclass, replace
from pathlib import Path

from ..field_descriptor import validate_value_against_schema
from ..paths import cache_root

_FENCE_RE = re.compile(r"^```(?:json|latex|tex|markdown)?\s*|\s*```$", re.I)


def _http_error_detail(exc: urllib.error.HTTPError, limit: int = 300) -> str:
    """取服务商错误正文的可读片段；绝不打印 Key，也不把整段响应塞进界面。"""
    try:
        raw = exc.read().decode("utf-8", errors="replace").strip()
    except (OSError, ValueError, AttributeError):
        return ""
    if not raw:
        return ""
    try:
        data = json.loads(raw)
    except (ValueError, TypeError):
        detail = raw
    else:
        if isinstance(data, dict):
            err = data.get("error")
            if isinstance(err, dict):
                detail = str(err.get("message") or err.get("type") or "")
            else:
                detail = str(err or data.get("message") or "")
        else:
            detail = ""
    detail = " ".join(detail.split())
    return detail[:limit]


def _decision_section(settings) -> dict:
    """Settings 与 dict 都能被 SystemOne 路径读取（测试与运行期同构）。"""
    if settings is None:
        return {}
    return dict(settings.get("decision_model_config") or {})


def decision_model_api_url(settings=None) -> str:
    return str(_decision_section(settings).get("decision_model_api_url") or "")


def decision_model_name(settings=None) -> str:
    return str(_decision_section(settings).get("decision_model_name") or "")


@dataclass(frozen=True)
class GatewayConfig:
    api_url: str = ""
    api_key: str = ""
    model: str = ""
    timeout: int = 60
    max_tokens: int = 2048
    temperature: float = 0.2

    @property
    def enabled(self) -> bool:
        return bool(self.api_url.strip() and self.api_key.strip()
                    and self.model.strip())

    @classmethod
    def from_settings(cls, settings) -> "GatewayConfig":
        main = dict(getattr(settings, "main_model_config", None) or {})
        return cls(
            api_url=str(main.get("main_model_api_url")
                        or settings.get("desktop_api_url", "")),
            api_key=str(main.get("main_model_key")
                        or settings.get("desktop_api_key", "")),
            model=str(main.get("main_model_name")
                      or settings.get("desktop_model", "")),
            timeout=int(settings.get("desktop_timeout", 60)),
            max_tokens=int(settings.get("desktop_max_tokens", 2048)),
        )


    @classmethod
    def for_desktop(cls, settings) -> "GatewayConfig":
        """真入口配置：设置页留空时回退 AGNES 环境，不写盘、不打印 Key。

        ``from_settings`` 保持纯配置语义（测试与设置页依赖它）；本方法只在
        启动/热重载处补一次环境回退。已在设置页填全的项一律优先。
        """
        cfg = cls.from_settings(settings)
        if cfg.enabled:
            return cfg
        return replace(
            cfg,
            api_url=cfg.api_url.strip() or _agnes_chat_url(),
            api_key=cfg.api_key.strip() or agnes_api_key(),
            model=cfg.model.strip()
            or os.environ.get("AGNES_CHAT_MODEL", "").strip()
            or DEFAULT_AGNES_CHAT_MODEL,
        )


@dataclass(frozen=True)
class DecisionConfig:
    """决策模型配置：URL/model/Key 只认设置页手填，不读环境变量。"""
    api_url: str = ""
    api_key: str = ""
    model: str = ""
    timeout: int = 15
    max_tokens: int = 128
    temperature: float = 0.0

    @property
    def enabled(self) -> bool:
        return bool(self.api_url.strip() and self.api_key.strip()
                    and self.model.strip())

    @classmethod
    def from_settings(cls, settings) -> "DecisionConfig":
        cfg = dict(settings.decision_model_config or {})
        return cls(
            api_url=str(cfg.get("decision_model_api_url")
                        or cfg.get("main_model_api_url") or ""),
            # api_key 两字段都是用户手填：Web 写 main_model_*, 原生写 decision_model_*
            api_key=str(cfg.get("main_model_key")
                        or cfg.get("decision_model_key") or ""),
            model=str(cfg.get("decision_model_name")
                      or cfg.get("main_model_name") or ""),
            timeout=int(cfg.get("timeout") or 15),
            max_tokens=int(cfg.get("max_tokens") or 128),
        )


@dataclass(frozen=True)
class GatewayResult:
    html: str
    ok: bool
    error: str = ""
    raw: str = ""
    preview_only: bool = False


def _extract_balanced_json(text: str) -> str:
    """从"前言+JSON+后记"里抠出那个完整 JSON 对象。

    苛刻条件，避免重蹈 json_render._extract_json 踩过的坑（自由文本里的
    ``fn(x) {}`` 被误判成空对象）：
    - 只认对象 ``{...}``，不认数组，且解析结果必须是非空 dict；
    - 首个 ``{`` 之前必须有前言文字（否则本就是裸 JSON，无需提取）；
    - ``{`` 之后必须有后记文字（否则也已 strip 干净）。
    任一条不满足就原样返回，交给下游当普通文本渲染。
    """
    start = text.find("{")
    if start <= 0:            # 没有前缀，或压根不是对象
        return text
    depth = 0
    in_str = False
    escaped = False
    end = -1
    for i in range(start, len(text)):
        ch = text[i]
        if in_str:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_str = False
            continue
        if ch == '"':
            in_str = True
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                end = i + 1
                break
    if end < 0 or end >= len(text):   # 无配对，或后面没有后记文字
        return text
    candidate = text[start:end]
    try:
        parsed = json.loads(candidate)
    except (ValueError, TypeError):
        return text
    if not isinstance(parsed, dict) or not parsed:
        return text
    return candidate


# 正文中夹的 markdown 围栏：模型常在回答前后各写一句，中间包 ```markdown。
# 只剥明确标注 markdown/md 的围栏（保留里面正文）；
# 裸 ``` 和代码/JSON/LaTeX 围栏一律不动，避免误伤无标注代码块。
_MD_FENCE_RE = re.compile(
    r"```(?:markdown|md)[ \t]*\r?\n([\s\S]*?)\r?\n?```", re.I)


def _strip_inline_markdown_fences(text: str) -> str:
    """剥掉正文中夹的 markdown 围栏标记，保留围栏内容当正文。

    只匹配 ```` ```markdown ```` / ```` ```md ````；裸 ``` 与带 python/json
    等语言的代码围栏都不匹配，因此真代码和原有无标注代码块不受影响。
    """
    def repl(m: re.Match) -> str:
        return m.group(1)
    return _MD_FENCE_RE.sub(repl, text)


def clean_output(text: str) -> str:
    trimmed = (text or "").strip()
    match = re.match(r"^```(?:json|latex|tex|markdown)?[ \t]*\r?\n([\s\S]*?)\r?\n?```$",
                     trimmed, re.I)
    if match:
        trimmed = match.group(1).strip()
    # 正文 + markdown 围栏：整段正则漏网，这里补剥（保留正文，不包 <pre>）。
    trimmed = _strip_inline_markdown_fences(trimmed).strip()
    # 代码块剥掉后仍可能是"前言+JSON+后记"，再抠一次（苛刻条件）。
    if trimmed and trimmed[0] not in "{[":
        extracted = _extract_balanced_json(trimmed)
        if extracted != trimmed:
            return extracted.strip()
    return trimmed


def render_response(text: str) -> str:
    """把模型返回的任意内容渲染成 QTextDocument 兼容 HTML。"""
    cleaned = clean_output(text)
    if not cleaned:
        return "<p><i>（模型未返回内容）</i></p>"
    try:
        data = json.loads(cleaned)
    except (ValueError, TypeError):
        return f"<pre style='white-space:pre-wrap'>{html.escape(cleaned)}</pre>"
    return render_json(data)


def render_json(data) -> str:
    if not isinstance(data, dict):
        return f"<pre style='white-space:pre-wrap'>{html.escape(json.dumps(data, ensure_ascii=False, indent=2))}</pre>"
    out: list[str] = []
    title = data.get("title") or data.get("query_type") or "解释结果"
    out.append(f"<h3>{html.escape(str(title))}</h3>")
    for key, value in data.items():
        if key in {"title", "query_type"}:
            continue
        out.append(f"<p><b>{html.escape(str(key))}</b></p>")
        out.append(_render_value(value))
    return "\n".join(out)


def _render_value(value) -> str:
    if isinstance(value, str):
        return f"<p>{html.escape(value)}</p>"
    if isinstance(value, list):
        items = []
        for item in value:
            items.append(f"<li>{html.escape(json.dumps(item, ensure_ascii=False) if isinstance(item, (dict, list)) else str(item))}</li>")
        return "<ul>" + "".join(items) + "</ul>" if items else "<p>—</p>"
    if isinstance(value, dict):
        rows = [f"<li><b>{html.escape(str(k))}</b>：{html.escape(str(v))}</li>"
                for k, v in value.items()]
        return "<ul>" + "".join(rows) + "</ul>"
    return f"<p>{html.escape(str(value))}</p>"


def build_preview_html(composed, content: str, *, reason: str = "未配置 API Key") -> str:
    """无 Key 时的本地预览：展示组装结果，明确说明没有发送网络请求。"""
    fields = "、".join(composed.fields[:12]) or "title、answer"
    return "\n".join([
        "<h3>本地请求预览</h3>",
        f"<p><b>状态</b>：{html.escape(reason)}，<b>未发送任何网络请求</b>。</p>",
        f"<p><b>query_type</b>：{html.escape(composed.query_type)}</p>",
        f"<p><b>输入</b>：{html.escape((content or '')[:120])}</p>",
        f"<p><b>输出字段</b>：{html.escape(fields)}</p>",
        f"<p><b>提示词长度</b>：{len(composed.prompt)} 字符 · "
        f"hash {html.escape(composed.prompt_hash[:16])}…</p>",
        "<p><b>提示词（前 600 字）</b></p>",
        f"<pre style='white-space:pre-wrap'>{html.escape(composed.prompt[:600])}</pre>",
        "<p><i>在「设置 → 模型」填入 API URL / Key / 模型名后，"
        "选择意图即可获得真实解释卡片。</i></p>",
    ])


class Gateway:
    def __init__(self, config: GatewayConfig):
        self.config = config

    def preview(self, composed, content: str) -> GatewayResult:
        return GatewayResult(
            html=build_preview_html(composed, content),
            ok=True, preview_only=True,
        )

    def explain(self, prompt: str, content: str, *,
                history=None,
                image: tuple[bytes, str] | None = None,
                cancel: threading.Event | None = None,
                json_schema: dict | None = None,
                _retry_without_schema: bool = False,
                _retry_without_thinking: bool = False) -> GatewayResult:
        """``history`` 是追问时的多轮上下文：``[{role, content}, ...]``。

        追问沿用上一轮的 system（输出契约已换成自由作答规则），并把
        「原问题 / 上一轮回答」作为历史消息发出去，否则就退化成一次全新的
        单轮查询。上下文靠 history，不靠 system。

        ``json_schema`` 非空时随请求发送 response_format，并在返回后按同一份
        schema 校验；服务商不支持该参数（400）时自动去掉它重发一次。
        请求默认携带 ``thinking: {"type": "disabled"}`` 禁用推理模型的思考
        通道（否则 hy4-flash 类模型会把 max_tokens 全烧在 reasoning 导致
        content 为空）；服务商不认该字段（400）时自动去掉重发。
        """
        if not self.config.enabled:
            return GatewayResult(html="", ok=False, error="未配置模型")
        messages: list[dict[str, str]] = [{"role": "system", "content": prompt}]
        for item in history or ():
            role = str(item.get("role") or "")
            text = item.get("content")
            if role in ("user", "assistant") and isinstance(text, str) and text:
                messages.append({"role": role, "content": text})
        user_content: object = content
        if image is not None:
            # 追问带原图：文本模型若是多模态（如 gemini-flash-lite），
            # 它能重新看图，不必依赖上一轮那段可能不准的答案。
            data, mime = image
            user_content = [
                {"type": "text", "text": content},
                {"type": "image_url",
                 "image_url": {"url": f"data:{mime};base64,"
                                      f"{base64.b64encode(data).decode('ascii')}"}},
            ]
        messages.append({"role": "user", "content": user_content})
        payload = {
            "model": self.config.model,
            "messages": messages,
            "temperature": self.config.temperature,
            "max_tokens": self.config.max_tokens,
        }
        # 推理模型（hy4-flash 等）会把 max_tokens 全烧在 reasoning_content，
        # content 留空导致"模型返回内容为空"。显式禁用思考让输出走正常通道；
        # 服务商若不认这个字段（400）会自动去掉重发一次，见下方 HTTP 分支。
        if not _retry_without_thinking:
            payload["thinking"] = {"type": "disabled"}
        if json_schema is not None and not _retry_without_schema:
            payload["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": "clip_llm_result", "schema": json_schema,
                                "strict": False},
            }
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self.config.api_key}",
        }
        if cancel is not None and cancel.is_set():
            return GatewayResult(html="", ok=False, error="已取消")
        try:
            request = urllib.request.Request(self.config.api_url, data=body,
                                             headers=headers)
            with urllib.request.urlopen(request, timeout=self.config.timeout) as resp:
                raw = resp.read().decode("utf-8", errors="replace")
            data = json.loads(raw)
            text = ""
            try:
                text = data["choices"][0]["message"]["content"] or ""
            except (KeyError, IndexError, TypeError):
                text = data.get("text") or data.get("content") or ""
            if isinstance(text, list):
                text = "".join(part.get("text", "") for part in text
                               if isinstance(part, dict))
            cleaned = clean_output(str(text))
            if not cleaned:
                return GatewayResult(html=render_response(""), ok=False,
                                     error="模型返回内容为空")
            if json_schema is not None:
                try:
                    parsed = json.loads(cleaned)
                except (ValueError, TypeError):
                    return GatewayResult(
                        html=render_response(cleaned), ok=False,
                        error="模型返回不是合法 JSON：" + cleaned[:300],
                        raw=cleaned)
                errors = validate_value_against_schema(parsed, json_schema)
                if errors:
                    return GatewayResult(
                        html=render_response(cleaned), ok=False,
                        error="输出契约校验失败：" + "；".join(errors)
                              + "；原始返回：" + cleaned[:300],
                        raw=cleaned)
            return GatewayResult(html=render_response(cleaned), ok=True, raw=cleaned)
        except urllib.error.HTTPError as exc:
            detail = _http_error_detail(exc)  # 只读一次，下面复用
            low = detail.lower()
            # 错误明确指向 response_format 时交给下面的 schema 分支处理，
            # 免得为一次本就不由 thinking 引起的 400 多绕一圈、破坏既有契约。
            schema_issue = any(k in low for k in
                               ("response_format", "json_schema", "schema"))
            if (exc.code == 400 and not _retry_without_thinking
                    and not schema_issue):
                # 服务商不认 thinking 参数：去掉它重发一次（换模型时的兜底）。
                # 带图请求同样先去掉 thinking、保留图片重发；若仍 400，再交给
                # 下方图片降级分支去掉图。顺序反了会把图丢掉却把 thinking 加回
                # 来，模型只看到"识别图片"一句文字，误报"未检测到图片"。
                return self.explain(prompt, content, history=history,
                                    image=image, cancel=cancel,
                                    json_schema=json_schema,
                                    _retry_without_schema=_retry_without_schema,
                                    _retry_without_thinking=True)
            if (json_schema is not None and not _retry_without_schema
                    and exc.code == 400):
                # 服务商不支持 response_format：去掉它重发一次，别让整次查询失败。
                return self.explain(prompt, content, history=history,
                                    image=image, cancel=cancel,
                                    json_schema=json_schema,
                                    _retry_without_thinking=_retry_without_thinking,
                                    _retry_without_schema=True)
            if image is not None and exc.code in (400, 404, 415, 422):
                # 文本模型不支持图片输入：去掉图重发一次，别让追问直接失败
                return self.explain(prompt, content, history=history,
                                    cancel=cancel,
                                    _retry_without_thinking=_retry_without_thinking)
            return GatewayResult(html="", ok=False,
                                 error=f"HTTP {exc.code} {exc.reason}"
                                       + (f"：{detail}" if detail else ""))
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            return GatewayResult(html="", ok=False, error=f"网络请求失败：{exc}")
        except (ValueError, TypeError) as exc:
            return GatewayResult(html="", ok=False, error=f"响应解析失败：{exc}")


# ADR-009 / FR-022：决策模型 = Agnes SystemOne，互斥单选（choice + argmax）。
SYSTEMONE_API_URL = "https://apihub.agnes-ai.com/v1/systemone"
SYSTEMONE_MODEL = "agnes-sys1-1.0"
SYSTEMONE_CATCH_ALL_ID = "通用解析"
SYSTEMONE_CATCH_ALL_DESCRIPTION = "其他无法归类的内容（兜底）"
SYSTEMONE_INSTRUCTIONS = "从候选类别中选择与输入最匹配的一个；无法确定时选 通用解析。"
IMAGE_ROUTE_ID = "图片识别"


def _env_config(name: str, default: str = "") -> str:
    """参考 agnes-sys1 MCP 的 _config()：环境变量优先，其次 ~/.env。"""
    value = os.environ.get(name, "").strip()
    if value:
        return value
    env_path = Path.home() / ".env"
    if not env_path.is_file():
        return default
    pattern = re.compile(r"^\s*" + re.escape(name) + r"\s*=\s*(.*?)\s*$")
    try:
        lines = env_path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return default
    for line in lines:
        match = pattern.match(line)
        if not match:
            continue
        value = match.group(1).strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
            value = value[1:-1]
        return value.strip() or default
    return default


def agnes_api_key() -> str:
    """Key 只从 AGNES_API_KEY 读取，绝不取工程配置、绝不写日志。"""
    return _env_config("AGNES_API_KEY")


# 2026-12-07 实测：apihub 的 /v1/models 列出该模型，/v1/chat/completions 返回正常。
DEFAULT_AGNES_CHAT_MODEL = "agnes-3.0-flash"


def _agnes_chat_url() -> str:
    """从 AGNES_BASE_URL（环境变量 + ~/.env）挑出聊天端点，跳过 systemone。"""
    values = [os.environ.get("AGNES_BASE_URL", "").strip()]
    env_path = Path.home() / ".env"
    if env_path.is_file():
        try:
            lines = env_path.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            lines = []
        pattern = re.compile(r"^\s*AGNES_BASE_URL\s*=\s*(.*?)\s*$")
        for line in lines:
            match = pattern.match(line)
            if match:
                values.append(match.group(1).strip().strip("'\""))
    urls = [v.rstrip("/") for v in values if v]
    # 2026-12-07：~/.env 可能同时存在多条 AGNES_BASE_URL（新旧域名混排）。
    # 显式写全的 .../chat/completions 可能是旧 Key 遗留、实测 401；
    # /v1 基础端点配出的 chat 路径最规范，且按出现顺序取第一条有效的。
    for url in urls:
        if url.endswith("/v1"):
            return url + "/chat/completions"
    for url in urls:
        if url.endswith("/chat/completions"):
            return url
    return ""


def systemone_categories(decision_model_categories) -> dict[str, str]:
    """ADR-010：候选类别直接来自 B（{类别id: 判别描述}），不再从路由清单派生。

    保留 通用解析 catch-all；不修改传入的 B。这是 SystemOne 请求 criteria 的
    唯一来源，判别描述由用户在「拦截」页编辑。
    """
    categories: dict[str, str] = {}
    for key, value in (decision_model_categories or {}).items():
        rid = str(key)
        if not rid or rid == IMAGE_ROUTE_ID:
            continue
        categories[rid] = str(value) if value else rid
    categories.setdefault(SYSTEMONE_CATCH_ALL_ID, SYSTEMONE_CATCH_ALL_DESCRIPTION)
    return categories


def build_systemone_request(state: str, categories, *, instructions=None,
                            model=None, settings=None) -> dict:
    """SystemOne 的 choice 原语：一个 category 问题，criteria = 类别清单。

    instructions（判别指令）优先取显式参数，其次取用户配置
    ``decision_model_instructions``，均缺省时回退内置常量。criteria 只来自 B。
    """
    configured = ""
    if settings is not None:
        configured = str(settings.get("decision_model_instructions") or "").strip()
    return {
        "state": state,
        "questions": {"category": {
            "type": "choice",
            "instructions": instructions or configured or SYSTEMONE_INSTRUCTIONS,
            "criteria": dict(categories),
        }},
        "model": model or decision_model_name(settings) or SYSTEMONE_MODEL,
    }


def decode_systemone_classify(data) -> str | None:
    """choice + argmax：概率表存在时取概率最大者，否则回退 choice。"""
    if not isinstance(data, dict):
        return None
    answers = data.get("answers")
    if not isinstance(answers, dict):
        return None
    answer = answers.get("category")
    if not isinstance(answer, dict):
        return None
    probabilities = answer.get("probabilities")
    if isinstance(probabilities, dict) and probabilities:
        try:
            return str(max(probabilities, key=lambda k: probabilities[k]))
        except (TypeError, ValueError):
            return None
    choice = answer.get("choice")
    return str(choice) if choice else None


def classify_with_systemone(state: str, categories, *, instructions=None,
                            api_url=None, api_key=None, model=None, timeout=15,
                            cancel=None, settings=None) -> str | None:
    """唯一的 SystemOne 联网实现；失败返回 None，不隐式回退本地分类器。

    Key 与端点只认调用方从设置页手填配置传入的值：既不读环境变量，也不回退
    任何内置 Key / 默认端点。缺任一项就不发请求。
    """
    key = str(api_key or "").strip()
    url = str(api_url or "").strip()
    if not key or not url:
        return None
    if cancel is not None and cancel.is_set():
        return None
    payload = build_systemone_request(state, categories,
                                      instructions=instructions, model=model,
                                      settings=settings)
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=body,
        headers={"Authorization": f"Bearer {key}",
                 "Content-Type": "application/json"},
        method="POST")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
    except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError,
            OSError, ValueError, TypeError):
        return None
    return decode_systemone_classify(data)


def request_route(settings, *, state: str, route_registry, cancel=None) -> str:
    """短段 state → SystemOne classify → 命中 B 类别清单的 JSON 字符串回复。

    ADR-010 反转 ADR-009：categories/criteria 来自「拦截」页的 B，而非路由清单。
    ``route_registry`` 仅为兼容既有调用方保留，不再作为候选类别来源；返回的 id
    必须命中 B 才被接受。URL / Key / model 只从设置页手填配置读取，缺任一项就不
    发请求、返回空串，绝不读环境变量、绝不隐式回退本地分类器。
    """
    b = settings.get("decision_model_categories") or {}
    config = DecisionConfig.from_settings(settings)
    categories = systemone_categories(b)
    selected = classify_with_systemone(
        state, categories,
        api_url=config.api_url or None, api_key=config.api_key or None,
        model=config.model or None,
        settings=settings, cancel=cancel)
    if not selected or selected not in categories:
        return ""
    return json.dumps({"selected_route_id": selected}, ensure_ascii=False)


class ResultCache:
    """轻量磁盘结果缓存；不存 API Key。

    调用方决定存渲染后的 HTML 还是模型原始结构化文本。升级渲染器时应通过
    缓存键里的 ``schema_version`` 让旧条目自动失效，避免把旧格式当新格式读。
    键由 ``ComposedPrompt.cache_key()`` 提供，涵盖 prompt / 意图 / 呈现 /
    自定义指令 / 规则集版本 / 输入摘要，改任何一项都会自动失效。
    """

    def __init__(self, path: str | Path | None = None, *, max_entries: int = 500):
        if path is None:
            path = cache_root() / "results.json"
        self.path = Path(path)
        self.max_entries = max_entries
        self._data: dict[str, str] = {}
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                self._data = {str(k): str(v) for k, v in raw.items()}
        except (OSError, ValueError):
            pass

    def get(self, key: str) -> str | None:
        return self._data.get(key)

    def put(self, key: str, html_text: str) -> None:
        if not html_text:
            return
        self._data[key] = html_text
        if len(self._data) > self.max_entries:
            for old_key in list(self._data)[:len(self._data) - self.max_entries]:
                self._data.pop(old_key, None)
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(self.path.suffix + ".tmp")
            tmp.write_text(json.dumps(self._data, ensure_ascii=False),
                           encoding="utf-8")
            os.replace(tmp, self.path)
        except OSError:
            pass
