"""裸 LaTeX 自动补定界符（Web 结果页路径 A）。

模型常返回不带 $ 的裸 LaTeX（如 ``\\int_a^b f(x) dx``），field_presenter 路径 A
原样 html.escape，result.html 的 renderMath 只认 $...$，公式因此不渲染。
本模块在文本值渲染出口把裸公式片段补上定界符，交给现成 KaTeX。

判据（保守，宁可漏不可误伤）：
- 反斜杠命令：\\int \\sqrt \\pi ...
- LaTeX 间距命令：\\, \\; \\! \\: （后跟标点，非字母）
- 数学上下标：紧跟字母数字后的 ^ / _，且 ^ 或 _ 之后是 { 或数字。
  这样 x^2 / e^{-x^2} / x_1 / x_{i} 认作公式，
  而 my_var / data_set（下划线后跟字母的变量名）不认。
- 已有 $...$ / $$...$$ / \\[..\\] / \\(..\\)：原样，不重复包。
- 价格 $5、纯中文、纯英文、纯数字：不动。
"""
from __future__ import annotations

import re

# 已有定界符（含 $$、$、\[ \]、\( \)）——命中即整段跳过，不重复包。
_EXISTING_DELIM = re.compile(r"\$\$|(?<!\$)\$(?!\$)|\\\[|\\\]|\\\(")
# 反斜杠命令起点：\int \sqrt \approx \sum \pi ...
_CMD_START = re.compile(r"\\[A-Za-z]+")
# LaTeX 间距命令：\, \; \! \: —— 反斜杠后是标点（非字母），也是公式的一部分。
_SPACING_CMD = re.compile(r"\\[,;!:]")
# 数学上下标起点：字母数字后紧跟 ^ 或 _，其后是 { 或数字。
# 用 lookbehind 固定底数字符，避免单独一个 ^ 或变量名 my_var（_ 后是字母）被误认。
_SUBSUP_START = re.compile(r"(?<=[A-Za-z0-9])(?:\^|_)(?=[{\d])")
_SPACING_ONLY = re.compile(r"^\\[,;!:]$")
# TeX 定界符 \(..\) / \[..\] → KaTeX 的 $..$ / $$..$$（票 54）。模型常输出
# 这两种定界符（图像识别结果、追问），而 KaTeX 只认 $。必须在裸命令扫描前
# 归一化：否则 \(..\) 内的 \rho/\frac 被逐个补定界符、结尾 \) 被吃进公式段，
# 产生 $\rho...\right)$ 括号错配 → KaTeX 报错 → 结果页红色源码。
_BRACKET_DISPLAY = re.compile(r"\\\[([\s\S]+?)\\\]")
_BRACKET_INLINE = re.compile(r"\\\(([^\n$]+?)\\\)")


def normalize_tex_delimiters(text: str) -> str:
    r"""\[..\] → $$..$$、\(..\) → $..$，统一成 KaTeX 定界符。

    由字段路径（wrap_bare_latex）与 markdown 路径（markdown_latex）共用，
    杜绝两条渲染链各自归一化导致的行为分叉。
    """
    text = _BRACKET_DISPLAY.sub(lambda m: "$$" + m.group(1) + "$$", text)
    text = _BRACKET_INLINE.sub(lambda m: "$" + m.group(1) + "$", text)
    return text
# 中文字符、全角/中文标点、以及 NUL 占位符 = 公式边界。
# NUL 必须算边界：否则裸公式向右扫描会把 \x00N\x00 占位符吃进公式段，
# 还原后出现 $...$...$ 嵌套错乱（票 52）。
_BOUNDARY = re.compile(r"[\x00\u3000-\u303f\u4e00-\u9fff\uff00-\uffef，。；：！？、（）]")


def _is_boundary(ch: str) -> bool:
    return bool(_BOUNDARY.match(ch))


# 占位符：纯 ASCII，不会被后续正则当成公式起点或边界。
_PH = "\x00"  # NUL 作为占位标记，正文不会出现


def _protect_existing(text: str) -> tuple[str, list[str]]:
    """把已带 $ 的片段（定界符公式、价格）换成占位符，避免整段被跳过。

    票 52：原有实现见任意 $ 就 return，导致一段里"$x\\to0$时，\\frac{...}"
    的裸公式永远补不上。这里先占位保护含 $ 的合法片段，只给剩下的裸公式
    补定界符；价格 $5 也占位保护，交给 result.html 的 looksMath 过滤（它
    不会把 $5 渲染成公式），因此不会误伤。
    """
    store: list[str] = []

    def stash(m: re.Match[str]) -> str:
        store.append(m.group(0))
        return f"{_PH}{len(store) - 1}\x00"

    # $$...$$ 优先（跨行非贪婪），再 $...$（同行；价格 $5 无闭合 $ 不会被匹配）。
    protected = re.sub(r"\$\$[\s\S]+?\$\$|\$[^$\n]+\$", stash, text)
    # 孤立的价格 $5 / $10（单个 $ 后紧跟数字，无闭合）——单独占位，
    # 免得它的 $ 干扰裸公式扫描后的定界符配对。
    protected = re.sub(r"\$\d+(?:\.\d+)?", stash, protected)
    return protected, store


def _restore(text: str, store: list[str]) -> str:
    def pop(m: re.Match[str]) -> str:
        return store[int(m.group(1))]
    return re.sub(r"\x00(\d+)\x00", pop, text)


def wrap_bare_latex(text: str) -> str:
    """把裸 LaTeX 片段补上 $...$ / $$...$$；无裸公式时原样返回。

    已有定界符与价格先占位保护（票 52），因此一段里既有 $...$ 又有裸公式时，
    两者都能正确呈现，不再因为出现一个 $ 就整段放弃。
    """
    if not text:
        return text
    # 票54：先把 \(..\)/\[..\] 归一化成 $/$$（与 markdown 路径共用）。
    # 否则裸命令扫描会把结尾 \) 吃进公式段，KaTeX 括号错配报错。
    text = normalize_tex_delimiters(text)
    protected, store = _protect_existing(text)
    # 早退：三类起点都没有时不必扫描。
    if not (_CMD_START.search(protected) or _SPACING_CMD.search(protected)
            or _SUBSUP_START.search(protected)):
        return text

    # 三类起点：反斜杠命令、间距命令、数学上下标。
    # 上下标起点是 ^/_ 本身，需把紧邻的底数字符（lookbehind 那位）纳入公式。
    starts: list[int] = []
    for pattern in (_CMD_START, _SPACING_CMD, _SUBSUP_START):
        for m in pattern.finditer(protected):
            s = m.start()
            if pattern is _SUBSUP_START:
                s = max(0, s - 1)  # 带上底数：x^2 从 x 起，不是从 ^ 起
            starts.append(s)

    spans: list[list[int]] = []
    for start in sorted(set(starts)):
        # 向左：不吃（中文前的空格留在中文侧），只从命令本身起。
        # 向右：吃到中文/中文标点/占位符为止，整段 ASCII 数学内容都算公式的一部分。
        right = start
        while right < len(protected) and not _is_boundary(protected[right]):
            right += 1
        seg = protected[start:right]
        if seg and _is_boundary(seg[-1:]):
            seg = seg[:-1]
        if seg.strip():
            spans.append([start, start + len(seg)])

    if not spans:
        return text

    # 合并重叠跨度，避免一个公式被包两次。
    merged: list[list[int]] = []
    for s, e in sorted(spans):
        if merged and s <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], e)
        else:
            merged.append([s, e])

    out: list[str] = []
    pos = 0
    for s, e in merged:
        out.append(protected[pos:s])
        seg = protected[s:e].rstrip()
        # 整段几乎就是公式（前后只剩空白/占位符）→ display。
        display = not protected[:s].strip("\x00 \t") and not protected[e:].strip("\x00 \t")
        out.append(("$$" + seg + "$$") if display else ("$" + seg + "$"))
        pos = e
    out.append(protected[pos:])
    return _restore("".join(out), store)
