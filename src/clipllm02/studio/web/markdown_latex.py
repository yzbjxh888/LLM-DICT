"""票 51（甲方案）：markdown 回退路径保留公式定界符，交给 Web 结果页 KaTeX。

问题：chain 回退分支此前直接调冻结 render_json_result，它内部 latex_to_unicode
把 markdown 里的裸 LaTeX / $...$ 转成 Unicode 近似（∫、√），定界符消失，
result.html 的 renderMath 无从渲染。冻结主干不能改（哈希锁死 + 桌面弹窗依赖
其 Unicode 近似）。

方案（占位符保护）：渲染前把公式片段替换成不含 $、反斜杠、中文的占位符；
冻结渲染器只做 markdown 结构渲染（标题/表格/列表/加粗），碰不到占位符；
渲染后再把占位符还原成 $...$ / $$...$$ 的公式片段。KaTeX 拿到真 LaTeX。

判据与 bare_latex / latex_unicode 对齐：反斜杠命令即公式；价格 $5、纯中文、
代码块不动。桌面弹窗不经过本模块，Unicode 近似保持原样。
"""
from __future__ import annotations

import html
import re

# 已有定界符：$$...$$（跨行）或 $...$（单行）。
_DELIM = re.compile(r"\$\$([\s\S]+?)\$\$|\$([^$\n]+?)\$")
# 反斜杠命令起点：\int \sqrt \frac \pi ...
_CMD = re.compile(r"\\[A-Za-z]+")
# 中文 / 中文标点 / markdown 表格分隔符 = 公式边界。
# '|' 必须是边界：否则表格行里的公式会吃掉 ' | ' 破坏列解析。
_BOUNDARY = re.compile(r"[\u3000-\u303f\u4e00-\u9fff\uff00-\uffef，。；：！？、（）|]")
# 公式数学特征（用于定界符内容的 looksMath 判定，与 result.html 对齐）。
_MATHY = re.compile(r"[A-Za-z0-9=+\-*/^_()\[\]{}<>|]")
# 占位符：纯 ASCII，冻结渲染器的 latex_to_unicode / _apply_math 都不会碰。
_PH_PREFIX = "@@KATEXPH"
_PH_RE = re.compile(r"@@KATEXPH(\d+)@@")
def _looks_math(tex: str) -> bool:
    tex = tex.strip()
    if not tex:
        return False
    if "\\" in tex:
        return True
    # 纯中文（无反斜杠）不是公式。
    if re.search(r"[\u4e00-\u9fff\u3040-\u30ff]", tex) and not "\\" in tex:
        return False
    return bool(_MATHY.search(tex))


def _escape_latex(seg: str) -> str:
    """还原到 HTML 时对公式内容做文本转义（< > &），不转引号。"""
    return html.escape(seg, quote=False)


def render_markdown_preserving_latex(text: str, *, font_size: int = 14,
                                     dark: bool = False) -> str:
    """把 markdown 渲染成 HTML，公式片段以 $...$/$$...$$ 原样保留给 KaTeX。"""
    from ..json_render import render_json_result
    from ..bare_latex import normalize_tex_delimiters

    # 票 54：与字段路径共用同一套 \(..\)/\[..\] 归一化，杜绝两链分叉。
    text = normalize_tex_delimiters(text)
    store: list[str] = []

    def protect(m: re.Match[str]) -> str:
        body = next((g for g in m.groups() if g is not None), "")
        display = m.group(1) is not None
        if not _looks_math(body):
            return m.group(0)  # 价格 $5 / 纯文本：原样，不保护
        delim = "$$" if display else "$"
        ph = f"{_PH_PREFIX}{len(store)}@@"
        store.append(delim + body + delim)
        return ph

    # 1) 先保护已有定界符（$$...$$ 优先，长模式在前）。
    protected = _DELIM.sub(protect, text)

    # 2) 再保护裸 LaTeX（反斜杠命令）——扫描命令，向右吃到中文/标点边界。
    spans: list[list[int]] = []
    for m in _CMD.finditer(protected):
        start = m.start()
        right = m.end()
        while right < len(protected) and not _BOUNDARY.match(protected[right]):
            right += 1
        seg = protected[start:right]
        # 去掉尾部的中文/标点（循环 stop 在前一个字符，seg 末字符应非边界，
        # 这里防御性再剥一次全角/中文标点）。
        while seg and _BOUNDARY.match(seg[-1]):
            seg = seg[:-1]
            right -= 1
        if seg.strip():
            spans.append([start, start + len(seg)])

    # 合并重叠跨度，避免一个公式（含多个命令）被包两次。
    merged: list[list[int]] = []
    for s, e in sorted(spans):
        if merged and s <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], e)
        else:
            merged.append([s, e])

    # 从右往左替换，避免位移。
    for s, e in reversed(merged):
        seg = protected[s:e]
        # 整行几乎只有公式 → display；否则行内。
        line_start = protected.rfind("\n", 0, s) + 1
        line_end = protected.find("\n", e)
        if line_end < 0:
            line_end = len(protected)
        before = protected[line_start:s].strip()
        after = protected[e:line_end].strip()
        # 剥掉 markdown 结构标记后再判 display：# 标题、> 引用、列表符号、
        # ** 加粗等都算"行的结构"而非"公式前正文"，标题整行公式应 display。
        before = before.lstrip("#>*-+ ").strip()
        after = after.rstrip("#>*-+ ").strip()
        display = not before and not after
        delim = "$$" if display else "$"
        ph = f"{_PH_PREFIX}{len(store)}@@"
        store.append(delim + seg + delim)
        protected = protected[:s] + ph + protected[e:]

    # 3.5 冻结主干 render_json_result 的 data 为 list 时会 .get("title") 崩溃
    # （票 52：markdown 正文里的 "[0, 1]" 被 _extract_json 误判成 JSON 数组）。
    # 这些 [...]/{...} 片段不是公式也不是结构，先占位保护再还原，绕开误判。
    def stash_bracket(m: re.Match[str]) -> str:
        ph = f"{_PH_PREFIX}{len(store)}@@"
        store.append(m.group(0))
        return ph
    # 只保护 [...]：它是 list 误判的根源。{...} 不能保护——冻结主干靠它
    # 把"正文 + JSON 对象"救回成结构化卡片（票 39/旧回归测试依赖此行为）。
    protected = re.sub(r"\[[^\]\n]{1,60}\]", stash_bracket, protected)

    # 3) 冻结渲染器只做 markdown 结构渲染；占位符不含公式字符，不会被转 Unicode。
    rendered = render_json_result(protected, font_size=font_size, dark=dark)

    # 4) 还原占位符：公式项还原成带定界符的 LaTeX；bracket 项原样转义。
    def restore(m: re.Match[str]) -> str:
        idx = int(m.group(1))
        raw = store[idx]
        if not raw.startswith("$"):
            # bracket 占位符（[0, 1] 等）：不是公式，原样转义返回。
            return _escape_latex(raw)
        display = raw.startswith("$$")
        body = raw[2:-2] if display else raw[1:-1]
        delim = "$$" if display else "$"
        return delim + _escape_latex(body) + delim

    return _PH_RE.sub(restore, rendered)
