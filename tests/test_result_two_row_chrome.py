"""结果页与初判页一致的顶栏/搜索行/贴底追问条（locked tests）。

规格（用户 2026-12-10 定稿，甲方案）：
1. 结果页顶栏补齐成两行，与初判页一致：
   - #topbar 第一行：拖动条 + 标签栏 + ＋新建(#icon-new) + ×关窗(#topbar-close)
   - #search-row 第二行：搜索框独占，放大镜(#icon-search)内嵌右侧 + 🌐(#icon-web)
2. 搜索框显示本次查询内容：chain._feed_result 下发 search_text，
   result.html 的 qtFeed 写进 #search-input.value；放大镜/🌐 走 webMenu。
3. 结果页 .actions 那一排功能按钮从视图隐藏（DOM 保留供回归契约）。
4. 追问条 #followup-composer 改成与初判页 #custom_input 一致的常驻贴底条：
   宽度随页面、两行高、无外框（去掉 border-top / 半透明背景）。

功能桥接一律不变：showWebMenu/searchProviders/requestWebSearch/requestNewTab/
submitFollowup/closeWindow/closeTab/switchTab 全部保留。
"""
from __future__ import annotations

import os
import re
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parents[1]
PAGES = ROOT / "src/clipllm02/studio/web/pages"
RESULT_HTML = (PAGES / "result.html").read_text(encoding="utf-8")
CSS = (PAGES / "all-styles.css").read_text(encoding="utf-8")


def block(selector, css=None):
    css = css if css is not None else CSS
    m = re.search(re.escape(selector) + r"\s*\{([^}]*)\}", css)
    return m.group(1) if m else ""


class TestResultTwoRowTopbar:
    def test_result_has_icon_new_in_topbar(self):
        assert 'id="icon-new"' in RESULT_HTML, "结果页顶栏缺新建标签按钮 #icon-new"
        assert 'id="topbar"' in RESULT_HTML
        tb = RESULT_HTML.find('id="topbar"')
        new = RESULT_HTML.find('id="icon-new"')
        close = RESULT_HTML.find('id="topbar-close"')
        assert tb < new < close, "icon-new 须在顶栏内、关窗×之前"

    def test_result_has_search_row(self):
        assert 'id="search-row"' in RESULT_HTML, "结果页缺第二行搜索容器"
        sr = RESULT_HTML.find('id="search-row"')
        tb = RESULT_HTML.find('id="topbar"')
        assert sr > tb >= 0, "search-row 须在 topbar 之后"
        for cid in ("search-box", "search-input", "icon-search", "icon-web"):
            assert f'id="{cid}"' in RESULT_HTML, f"结果页搜索行缺 #{cid}"

    def test_result_search_icons_are_inline_svg(self):
        for icon in ("icon-search", "icon-web"):
            m = re.search(r'id="%s"[^>]*>(.*?)</button>' % icon, RESULT_HTML, re.S)
            assert m, f"{icon} 不存在"
            assert "<svg" in m.group(1) and "stroke=" in m.group(1), \
                f"{icon} 需内联 SVG 线性描边"

    def test_result_webmenu_wrapper_kept(self):
        # 放大镜/🌐 取搜索框 value 走引擎下拉
        assert "window.webMenu" in RESULT_HTML, "结果页缺 webMenu 包装函数"
        assert "showWebMenu" in RESULT_HTML


class TestResultSearchTextFeed:
    def test_feed_result_payload_carries_search_text(self):
        from clipllm02.studio.web.chain import WebChain
        from clipllm02 import load_defaults
        chain = WebChain(settings=load_defaults(), gateway=None)
        chain.feed_clipboard("高斯积分公式")
        # 直接调内部回填，断言 payload 带 search_text = 当前查询内容
        chain._feed_result({"fields_html": "<p>x</p>", "fields_kind": "structured"})
        result_events = [e for e in chain.events if e.get("type") == "result"]
        assert result_events, "未产生 result 事件"
        payload = result_events[-1]["payload"]
        assert payload.get("search_text") == "高斯积分公式", \
            "结果页 payload 须带本次查询内容 search_text"

    def test_result_qt_feed_sets_search_value(self):
        assert "search.value" in RESULT_HTML, "结果页未把 search_text 写入输入框 value"
        assert "data.search_text" in RESULT_HTML, "结果页未消费 payload 的 search_text"


class TestResultChromeHidden:
    def test_actions_hidden_but_dom_kept(self):
        m = re.search(r'<div class="actions[^"]*"', RESULT_HTML)
        assert m, ".actions DOM 须保留（回归契约）"
        assert "legacy-hidden" in m.group(0), ".actions 须从视图隐藏"
        # 桥接入口 DOM 仍在
        for cid in ("result-web", "result-newtab", "back-to-detect"):
            assert f'id="{cid}"' in RESULT_HTML, f"{cid} DOM 须保留"

    def test_bridges_intact(self):
        # closeTab/switchTab 在共享 tabstrip.js 里，页面内联 + js 合起来查。
        js = (PAGES / "tabstrip.js").read_text(encoding="utf-8")
        allsrc = RESULT_HTML + js
        for call in ("showWebMenu", "searchProviders", "requestWebSearch",
                     "requestNewTab", "submitFollowup", "closeWindow",
                     "closeTab", "switchTab"):
            assert call in allsrc, f"功能桥接 {call} 不得丢失"


class TestResultFollowupBottomBar:
    def test_followup_floats_at_bottom(self):
        b = block("#followup-composer")
        assert b, "CSS 需定义 #followup-composer"
        assert "border-top" not in b, "追问条不得有上边框（与背景一体）"
        assert "background:" not in b or "transparent" in b, \
            "追问条不得有半透明背景块"
        assert "position: sticky" in b and "bottom: 0" in b, \
            "追问条须常驻贴底悬浮；改成 flex+margin:auto 会让它随内容流走、失去悬浮"
        assert "margin-top: auto" not in b, \
            "不得单独写 margin-top:auto——后面的 margin shorthand 会静默覆盖它"
        assert ("width: 100%" in b or "max-width" not in b), \
            "追问条宽度须随页面"
        t = block("#followup-thread")
        assert "padding-bottom: 52px" in t, \
            "追问区须为贴底条预留空间，否则滚到底时最后一条回答被盖住"

    def test_injected_card_not_flex(self):
        # 渲染器用 <div class='card'> 作结构容器；设置页的 .card{flex} 若泄漏
        # 到结果页追问，<li>/<p> 会被压成单字宽竖列（实测 28px×940px）。
        c = block(".followup-turn .answer .card, #fixed-render .card, #render-host .card")
        assert c and "display: block" in c, \
            "结果页注入卡片须强制 block，覆盖设置页 .card 的 flex 行布局"
        css = CSS
        scoping = [ln for ln in css.splitlines()
                   if ln.strip().startswith(".card, .tree-item")
                   or ln.strip().startswith(".card:hover")]
        assert not scoping, \
            "设置页 .card/.tree-item 规则须限定 body[data-page=settings]，禁止全局 flex"
        assert 'body[data-page="settings"] .card' in css, \
            "设置页卡片规则须带 settings 页作用域"
        assert "dropInjectedStyle" in RESULT_HTML, \
            "渲染片段自带的 <style> 须剥离，禁止全局规则泄漏到结果页"

    def test_followup_textarea_two_lines(self):
        b = block("#followup-input")
        assert b
        assert "height: 44px" in b or "min-height: 44px" in b, \
            "追问输入框高度须与初判页自定义条一致（44px）"

    def test_followup_keeps_viewport(self):
        # 发送后必须停留在输入区域，不得把本轮问题顶到阅读区顶部——问题在
        # thread 末尾，顶到顶部会让 scrollY 每轮增长、最终停到文档底，
        # 用户想回看就得从下往上翻。做法：记下发送前 scrollY，追加后恢复。
        assert "scrollTo" in RESULT_HTML and "keepY" in RESULT_HTML, \
            "追问追加后须恢复发送前的视口位置（keepY），停留在输入区域"
        assert "chromeBottom" not in RESULT_HTML, \
            "不得再把本轮问题顶到阅读区顶部（chromeBottom 定位已废弃）"
        assert "requestAnimationFrame" not in RESULT_HTML, \
            "恢复须同步执行：隐藏/无头窗口里 rAF 会被节流"


class TestResultWidthConstraint:
    """结果页内容必须留在自定义窗口宽度内（2026-12-10 实测回归）。

    _table()/markdown 渲染器生成的 <table> 默认是 auto 布局：模型返回长
    token 时列宽被撑开，整表比容器宽，页面级出现横向滚动条、文字被挤出
    窗口——实测 600px 窗口下 8 列表格把文档撑到 962px。CSS 必须把表格
    固定进容器并允许单元格任意处换行；代码块同理。
    """

    def test_tables_fit_container(self):
        b = block("#result-fields table, .followup-turn table, #fixed-render table, #render-host table")
        assert b, "CSS 须约束结果区/追问区/错误区/图表区的表格宽度"
        assert "table-layout: fixed" in b, \
            "表格须固定布局，不能让长 token 撑宽整表"
        assert "width: 100%" in b and "max-width: 100%" in b, \
            "表格宽度须收进容器"

    def test_table_cells_wrap_anywhere(self):
        b = block("#result-fields th, #result-fields td, #result-fields p, #result-fields li,\n"
                  ".followup-turn th, .followup-turn td, .followup-turn p, .followup-turn li,\n"
                  "#fixed-render th, #fixed-render td, #fixed-render p, #fixed-render li")
        assert b, "CSS 须约束表格单元格"
        assert "overflow-wrap: anywhere" in b and "word-break: break-word" in b, \
            "单元格须能在任意处断行，英文连写/URL 才不会撑破窗口"

    def test_global_overflow_guard(self):
        # 不能用 overflow-x:hidden 掩盖溢出：它会把 body 变成滚动容器，
        # 让追问条的 position:sticky 相对 body 而非视口计算，悬浮失效。
        # 宽度靠表格/单元格/图片的逐项约束 + 运行时收口保证。
        h = block("html")
        assert "max-width: 100%" in h, "文档根节点须锁最大宽度"
        assert "overflow-x: hidden" not in h, \
            "html 不得设 overflow-x:hidden——会破坏追问条 sticky 悬浮"
        b = block("body")
        assert "overflow-x: hidden" not in b, \
            "body 不得设 overflow-x:hidden——会变成滚动容器，使 sticky 失效"

    def test_runtime_width_invariant(self):
        # 最后一道闸：每次 qtFeed 后用内联样式再钉一遍，任何内联 style /
        # 特异性 / 窗口缩放都绕不过去。
        assert "enforceFitWidth" in RESULT_HTML, "结果页须有运行时宽度收口函数"
        assert "window.enforceFitWidth();" in RESULT_HTML, \
            "每次喂数据后须调用宽度收口"
        assert "addEventListener('resize'" in RESULT_HTML, \
            "窗口缩放时须重新收口"
        for sel in ("tableLayout = 'fixed'", "width = '100%'", "overflowWrap = 'anywhere'"):
            assert sel in RESULT_HTML, f"宽度收口须设置 {sel}"

    def test_images_katex_fit(self):
        b = block("#result-fields img, .followup-turn img, #render-host img,\n"
                  "#result-fields svg, .followup-turn svg, #render-host svg,\n"
                  "#result-fields .katex-display, .followup-turn .katex-display")
        assert "max-width: 100%" in b, "图片/KaTeX 展示公式不得越过窗口宽度"
        assert ".katex-display" in CSS, "CSS 须包含 KaTeX 展示公式宽度约束"

    def test_code_blocks_fit_container(self):
        b = block("#result-fields pre, #result-fields code,\n"
                  ".followup-turn pre, .followup-turn code,\n"
                  "#fixed-render pre, #fixed-render code")
        assert b, "CSS 须约束代码块宽度"
        assert "white-space: pre-wrap" in b and "overflow-wrap: anywhere" in b, \
            "代码块须换行且长 token 可断"


class TestThinScrollbar:
    def test_scrollbar_is_hairline_and_blends_with_background(self):
        assert "scrollbar-width: thin" in CSS, "滚动条须为标准 thin"
        assert "scrollbar-color: var(--line) var(--surface)" in CSS, \
            "thumb/track 颜色须贴近背景"
        b = block("::-webkit-scrollbar")
        assert "width: 2px" in b and "height: 2px" in b, \
            "WebKit 滚动条须压成 2px 极细线（比上一版 3px 更细）"
        assert "background: var(--surface)" in block("::-webkit-scrollbar-track")
        assert "var(--line)" in block("::-webkit-scrollbar-thumb")
        assert "::-webkit-scrollbar-thumb:hover" in CSS
        assert "scroll-behavior: smooth" not in CSS, \
            "不得用全局平滑滚动：WebEngine 下与 sticky/JS 叠加会抖动卡顿"

    def test_tabstrip_scrollbar_stays_hidden(self):
        assert "#tabstrip::-webkit-scrollbar { display: none; }" in CSS, \
            "标签栏仍完全隐藏滚动条（特异性高于通用细线）"
        assert "scrollbar-width: none" in block("#tabstrip")

    def test_topbar_not_dimmed(self):
        assert "opacity" not in block("#topbar"), \
            "顶栏不得被误加 opacity 弱化（用户澄清说的是滚动条）"


if __name__ == "__main__":
    pytest.main([__file__, "-q"])
