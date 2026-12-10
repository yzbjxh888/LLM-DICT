"""图表输入转换：把复制的文本或图片转成适合图表代码消费的数据简报。

两段生成的分工（用户 2026-12-07 拍板）：
- 第一段（本模块）：文本本地抽取数字/标签；图片走设置里的视觉提示词
  ``desktop_vision_prompt``，由视觉模型识别成文字数据简报。
- 第二段（固定模板）：简报 + 出厂固定出图模板提示词 -> 模型返回
  ``{"query_type": ..., "code": ...}``，再由 fixed_render 校验并渲染。

本模块不发普通文本请求，不读 Key 明文，不写日志。
"""
from __future__ import annotations

import hashlib
import html
import json
import re

_NUMBER = re.compile(r"-?\d+(?:\.\d+)?\s*%?")
_LATEX = re.compile(r"\\[a-zA-Z]{2,}|[=∫∑√∮∂≤≥≈]|\\frac|\\sum|\\int")
_WORD = re.compile(r"[A-Za-z][A-Za-z0-9_]{1,}|[\u4e00-\u9fff]{2,8}")

# 生图第一段兜底骨架：当用户没有为生图子项写专属提示词、也没在提示词页编辑
# 模板正文时，用它替代出厂模板的 JSON 字段契约。要求模型输出"适合画图的
# 文字简报"——结构化的主题/数据/关系描述，而不是字段 JSON。第二段固定模板
# 拿到这段自由文本后自行产出 {"query_type","code"} 出图代码。
CHART_FIRST_STAGE_BOOTSTRAP = (
    "请分析下面的内容，把它整理成一段清晰、具体、适合用来生成图表的文字简报。"
    "提取其中的主题、关键概念、数值、单位、类别与相互关系；若原文没有数值，"
    "就描述概念的结构、层次与可对比的维度。只输出简报正文，不要输出 JSON、"
    "不要代码块标记、不要解释你是怎么分析的。"
)


def text_brief(text: str) -> str:
    """纯本地转换：抽数字行与标签，零网络、零 token。"""
    lines = [line.strip() for line in str(text or "").splitlines() if line.strip()]
    if not lines:
        return ("【图表数据简报｜来源：文本（本地转换）】\n"
                "输入为空。请按通用示例画一张可说明问题的图，数据自行拟定并标注为示意。")
    numbered = [line for line in lines if _NUMBER.search(line)][:40]
    if not numbered:
        numbered = lines[:40]
    body = "\n".join(f"- {line[:200]}" for line in numbered)
    return "\n".join([
        "【图表数据简报｜来源：文本（本地转换）】",
        "主题：" + lines[0][:120],
        "数据行（保留原始数字、单位与标签，不要编造）：",
        body,
        "要求：只使用上面的数据作图；缺失的坐标或系列名用原文标签，不要臆造数值。",
    ])


def vision_brief(gateway, settings, image: tuple[bytes, str]) -> tuple[str, str]:
    """第一段生成：调用视觉模型把图片转成文字数据简报。

    返回 ``(brief, stage)``；任何失败都返回空 brief，由调用方回落到本地简报。
    """
    if gateway is None or not getattr(getattr(gateway, "config", None),
                                      "enabled", False):
        return "", ""
    prompt = ""
    if settings is not None:
        prompt = str(settings.get("desktop_vision_prompt") or "").strip()
    if not prompt:
        from ...settings import load_defaults
        prompt = str(load_defaults().get("desktop_vision_prompt") or "").strip()
    if not prompt:
        prompt = "请识别图片中的文字、表格与公式，按原有行列结构输出为文本。"
    try:
        result = gateway.explain(
            prompt,
            "请把图片里的数据、坐标、系列名与单位整理成结构化的文字简报，"
            "按行列输出，不要解释过程。",
            image=(bytes(image[0]), str(image[1])))
    except Exception:
        return "", ""
    raw = str(getattr(result, "raw", "") or "").strip()
    if not raw:
        return "", ""
    return ("【图表数据简报｜来源：图片（视觉模型转换）】\n"
            + raw[:4000]), "vision"


def to_chart_brief(text: str, *, input_kind: str = "text", settings=None,
                   gateway=None, image: tuple[bytes, str] | None = None) -> tuple[str, str]:
    """统一入口。返回 ``(brief, stage)``，stage 为 local 或 vision。"""
    if input_kind == "image_screenshot" and image and image[0]:
        brief, stage = vision_brief(gateway, settings, image)
        if brief:
            return brief, stage
    return text_brief(text), "local"


def json_to_brief(raw: str) -> tuple[str, str]:
    """把第一段返回的字段 JSON 展平成图表数据简报。

    票 47 D3：第一段走唯一事实源 + 字段契约，模型按字段返回 JSON。这里把
    每个字段（含 object 子字段、list 元素）逐项展开成带标签的行，交给第二段
    固定生图模板。不虚构数值——原文的数字逐字保留。解析失败返回 ("", "")，
    由调用方回落到 raw 原文或本地简报。stage 记为 "template:freeform"。
    """
    text = str(raw or "").strip()
    # 容忍模型套了 ```json 围栏或前后解释。
    if "```" in text:
        block = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
        if block:
            text = block.group(1).strip()
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end <= start:
        return "", ""
    try:
        obj = json.loads(text[start:end + 1])
    except (ValueError, TypeError):
        return "", ""
    if not isinstance(obj, dict):
        return "", ""
    lines = ["【图表数据简报｜来源：通用模板字段 JSON】"]

    def walk(prefix: str, value) -> None:
        if isinstance(value, dict):
            for key, val in value.items():
                walk(f"{prefix}·{key}" if prefix else str(key), val)
        elif isinstance(value, list):
            if not value:
                return
            if all(not isinstance(x, (dict, list)) for x in value):
                lines.append(f"- {prefix}：" + "、".join(str(x) for x in value[:40]))
            else:
                for idx, item in enumerate(value[:40]):
                    walk(f"{prefix}[{idx + 1}]", item)
        else:
            scalar = str(value).strip()
            if scalar:
                lines.append(f"- {prefix}：{scalar[:300]}")

    for key, val in obj.items():
        if key == "query_type":
            continue
        walk(str(key), val)
    if len(lines) <= 1:
        return "", ""
    return "\n".join(lines), "template:freeform"


def first_stage_prompt(prompt: str, content: str, *, gateway=None,
                       image: tuple[bytes, str] | None = None) -> tuple[str, str]:
    """A 方案第一段：用用户可编辑的提示词模板真发一次模型请求。

    ``prompt`` 是 compose_prompt 组装好的 system（含用户在设置页编辑的模板
    文案）；返回模型原文，任意形态都作为第二段输入。stage 记为 "template"，
    供结果页台账、诊断区分于旧的 local/vision 本地转换。网关不可用时返回
    空串，由调用方回落到 to_chart_brief 的零 token 基准行为。
    """
    if gateway is None or not getattr(getattr(gateway, "config", None),
                                      "enabled", False):
        return "", ""
    try:
        kwargs = {}
        if image and image[0]:
            kwargs["image"] = (bytes(image[0]), str(image[1]))
        result = gateway.explain(prompt, content, **kwargs)
        raw = str(getattr(result, "raw", "") or "").strip()
        return (raw, "template") if raw else ("", "")
    except Exception:
        return "", ""


# ---------------------------------------------------------------------------
# D 方案（用户 2026-12-07 拍板）：第二段固定模板校验失败时的本地示意图兜底。
#
# 模型对"欧式空间""一个公式"这类无真实数值的输入，常按模板【数据纪律】回一句
# "没有具体数值"的说明文字，导致第二段的严格 JSON 校验失败、结果页空白。D 方案
# 不再铺错误页，而是本地按内容生成一张示意图 + 一段说明：
#   - 有数值就逐字用数值；纯概念/公式则按内容哈希做确定性伪随机赋值（同一输入
#     每次出图一致，不像 random 那样刷新就变）；
#   - 代码满足固定格式校验（query_type / required_marker / dom_id / 无禁用 URL），
#     走的仍是同一套 validate_fixed_response + 结果页渲染，不另开窗口；
#   - 说明文字明确标注"示意图、数值为示意"，绝不冒充真实数据。
# ---------------------------------------------------------------------------


def _labels_and_values(brief: str) -> tuple[list[str], list[float], str]:
    """从简报抽标签与数值；返回 (labels, values, kind)。

    kind: numeric（用了原文数值）/ synthetic_concept / synthetic_formula。
    """
    lines = [l.strip() for l in str(brief or "").splitlines() if l.strip()]
    # 数值行：抽带数字的短行，标签取数字前的部分。
    pairs: list[tuple[str, float]] = []
    for line in lines:
        m = _NUMBER.search(line)
        if not m:
            continue
        raw = m.group(0)
        label = line[:m.start()].strip(" -:：、·,.，。")
        if not label or len(label) > 30:
            label = line[:18]
        try:
            value = float(raw.rstrip("%"))
        except ValueError:
            continue
        pairs.append((label or "数据", value))
    if pairs:
        pairs = pairs[:8]
        return ([p[0] for p in pairs], [p[1] for p in pairs], "numeric")

    kind = "synthetic_formula" if _LATEX.search(str(brief or "")) else "synthetic_concept"
    words = _WORD.findall(str(brief or ""))
    seen: list[str] = []
    for w in words:
        if w not in seen:
            seen.append(w)
        if len(seen) >= 6:
            break
    labels = seen[:6] or ["维度一", "维度二", "维度三", "维度四"]
    # 确定性伪随机：种子只取内容哈希，同一输入每次得到同一张图。
    seed = int(hashlib.sha256((str(brief or "") + "|" + kind).encode("utf-8")
                              ).hexdigest()[:12], 16)
    import random
    rng = random.Random(seed)
    values = [round(rng.uniform(1, 10), 1) for _ in labels]
    return labels, values, kind


def _js_array(items) -> str:
    """生成 JS 数组字面量；用 json.dumps 保证引号/转义安全。"""
    return json.dumps(list(items), ensure_ascii=False).replace("<", "\\u003c")


def synthetic_chart(brief: str, template) -> dict:
    """为校验失败的第二段生成一张本地示意图 + 说明。

    返回 ``{"code", "note_html", "labels", "values", "kind"}``；code 是完整
    HTML+JS 片段，满足 ``validate_fixed_response`` 的全部硬约束。
    """
    labels, values, kind = _labels_and_values(brief)
    lib = str(getattr(template, "library", "") or "")
    dom = str(getattr(template, "dom_id", "") or "")
    if "plotly" in lib.lower():
        code = (
            '<div id="plotly-div" style="width:100%;height:480px;"></div>'
            '<script>Plotly.newPlot(\'plotly-div\', '
            '[{x:' + _js_array(labels) + ',y:' + _js_array(values)
            + ",type:'bar'}], {title:'示意图',paper_bgcolor:'#ffffff'},"
            "{responsive:true});</script>"
        )
    else:
        code = (
            '<div id="echarts-div" style="width:100%;height:420px;"></div>'
            '<script>var c=echarts.init(document.getElementById('
            "'echarts-div'),null,{renderer:'svg'});c.setOption({animation:false,"
            "title:{text:'示意图',left:'center'},"
            "xAxis:{type:'category',data:" + _js_array(labels) + "},"
            "yAxis:{type:'value'},"
            "series:[{type:'bar',data:" + _js_array(values) + "}]});</script>"
        )
    kind_cn = {
        "numeric": "已按原文中的数值作图。",
        "synthetic_formula": "公式/表达式没有可直接作图的数值，图中的量为示意赋值。",
        "synthetic_concept": "原文是概念描述、没有可量化的数值，图中的量为示意赋值。",
    }[kind]
    note_html = (
        '<div class="chart-note">'
        "<h3>关于这张图</h3>"
        "<p>大模型本次没有返回合法的图表代码，已由程序根据查询内容本地生成一张示意图。</p>"
        "<p>" + html.escape(kind_cn) + "</p>"
        "<p><strong>图中数值为示意，并非原始资料中的真实数据</strong>，"
        "仅用于展示结构与对比关系，请勿据此做定量判断。</p>"
        "</div>"
    )
    return {"code": code, "note_html": note_html,
            "labels": labels, "values": values, "kind": kind, "dom_id": dom}
