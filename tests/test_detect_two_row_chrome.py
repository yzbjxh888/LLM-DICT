"""初判页两行顶栏 + SVG 图标 + 底部压缩自定义 + 双叉同色（locked tests）。

规格（用户 2026-12-10 定稿）：
1. 顶部分两行：#topbar 第一行（拖动条 + 标签栏 + ＋新建 + ×关窗），
   #search-row 第二行（搜索框独占一行，放大镜内嵌右侧）。
2. 🌐 保留但去掉 ▾ 三角；放大镜与🌐换成内联 SVG 线性描边图标，悬停变橙。
3. 两个叉（标签内 .tab-close 与顶栏 #topbar-close）颜色相同（同一 CSS 变量）。
4. 关窗×从 legacy-hidden 改为可见（用户要右上角×）。
5. 自定义输入从居中浮层改成底部压缩条：宽度随页面、高度约两行。
6. 页面主体：查询方式区（#angle-cards 双列，随窗口伸缩）+ 其他视角（#detect-zones 底部）。

功能桥接一律不变：switchTab/closeTab/closeWindow/dragWindow/webMenu 全部保留。
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

PAGES = Path(__file__).resolve().parents[1] / "src/clipllm02/studio/web/pages"
CSS = (PAGES / "all-styles.css").read_text(encoding="utf-8")


def block(selector, css=None):
    css = css if css is not None else CSS
    m = re.search(re.escape(selector) + r"\s*\{([^}]*)\}", css)
    return m.group(1) if m else ""


class TestTwoRowTopbar:
    @pytest.mark.parametrize("page", ["detect"])
    def test_search_row_second_line(self, page):
        html = (PAGES / f"{page}.html").read_text(encoding="utf-8")
        assert 'id="search-row"' in html, "初判页需有第二行搜索容器 #search-row"
        # 搜索框必须在 search-row 内，且 search-row 在 topbar 之后（第二行）
        sr = html.find('id="search-row"')
        tb = html.find('id="topbar"')
        assert sr > tb >= 0, "search-row 必须在 topbar 之后"
        srow = re.search(r'id="search-row".*?</div>\s*</div>', html, re.S)
        # 只要 search-box 出现在 search-row 之后、category-row 之前即可
        sb = html.find('id="search-box"')
        cr = html.find('id="category-row"')
        assert sr < sb < cr, "搜索框须在第二行、分类行之前"

    def test_css_search_row_full_width(self):
        b = block("#search-row")
        assert b, "CSS 需定义 #search-row"
        assert "width: 100%" in b or "display: flex" in b, "搜索行需占满宽度"


class TestSvgIcons:
    @pytest.mark.parametrize("page", ["detect", "result"])
    def test_no_triangle_marker_on_web_search(self, page):
        html = (PAGES / f"{page}.html").read_text(encoding="utf-8")
        # 联网搜索主按钮/右键项不带 ▾ 三角；分类菜单的“其他▾”不在此列。
        for line in html.splitlines():
            if "网页搜索" in line or "icon-web" in line or "data-action=\"web\"" in line:
                assert "▾" not in line, f"{page} 联网搜索不应有 ▾: {line.strip()}"

    def test_detect_icons_are_inline_svg(self):
        html = (PAGES / "detect.html").read_text(encoding="utf-8")
        for icon in ("icon-search", "icon-web"):
            m = re.search(r'id="%s"[^>]*>(.*?)</button>' % icon, html, re.S)
            assert m, f"{icon} 按钮不存在"
            assert "<svg" in m.group(1), f"{icon} 需内联 SVG 图标"
            assert "stroke=" in m.group(1), f"{icon} SVG 需线性描边"

    def test_svg_hover_orange(self):
        # 悬停变橙：CSS 里对图标 hover 使用橙色变量或十六进制橙
        combined = CSS
        assert ("--orange" in combined) or re.search(r"#[eE][a-fA-F0-9]{5}", combined), \
            "需定义橙色用于 SVG 悬停"
        for sel in ("#icon-search:hover", "#icon-web:hover"):
            b = block(sel)
            assert b, f"CSS 需定义 {sel}"
            assert ("orange" in b.lower() or "--orange" in b or "--warning" in b
                    or re.search(r"#[eE][a-fA-F0-9]{5}", b)), f"{sel} 需变橙"


class TestTwoClosesSameColor:
    def test_both_closes_share_color_var(self):
        tc = block(".tab-close")
        top = block(".topbar-close")
        assert tc and top, "两个叉都需有样式"
        # 共用同一个颜色变量
        m1 = re.search(r"color:\s*(var\(--[\w-]+\)|#[0-9a-fA-F]{3,8})", tc)
        m2 = re.search(r"color:\s*(var\(--[\w-]+\)|#[0-9a-fA-F]{3,8})", top)
        assert m1 and m2, "两个叉都需显式颜色"
        assert m1.group(1) == m2.group(1), \
            f"两个叉颜色须相同: {m1.group(1)} vs {m2.group(1)}"

    @pytest.mark.parametrize("page", ["detect", "result", "settings"])
    def test_topbar_close_visible(self, page):
        html = (PAGES / f"{page}.html").read_text(encoding="utf-8")
        m = re.search(r'<button id="topbar-close"[^>]*>', html)
        assert m, f"{page} 缺 topbar-close"
        assert "legacy-hidden" not in m.group(0), f"{page} 关窗×须可见"


class TestCustomBottomBar:
    def test_custom_input_is_bottom_bar(self):
        b = block("#custom_input")
        assert b, "CSS 需定义 #custom_input"
        assert "position: fixed" not in b, "自定义不再是居中浮层"
        # 底部压缩：bottom 定位 + 宽度随页面 + 高度约两行
        assert "bottom:" in b, "自定义条需贴底"
        assert ("width: 100%" in b or "left:" in b and "right:" in b), \
            "自定义条宽度随页面"

    def test_toggle_and_symbol_kept(self):
        html = (PAGES / "detect.html").read_text(encoding="utf-8")
        assert "zone.hidden = !zone.hidden" in html, "hidden 切换逻辑保留"
        m = re.search(r'<button id="send-custom"[^>]*>(.*?)</button>', html, re.S)
        assert m and m.group(1).strip() == "➤", "发送键只留符号"


class TestBridgesIntact:
    def test_all_bridge_calls_kept(self):
        # 页内调用 + tabstrip.js 共享调用合起来查（switchTab/closeTab 在 js 里）
        html = (PAGES / "detect.html").read_text(encoding="utf-8")
        js = (PAGES / "tabstrip.js").read_text(encoding="utf-8")
        allsrc = html + js
        for call in ("switchTab", "closeTab", "closeWindow", "dragWindow",
                     "webMenu", "requestWebSearch", "requestNewTab"):
            assert call in allsrc, f"功能桥接 {call} 不得丢失"
