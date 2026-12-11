"""结果页顶栏+搜索框成组吸顶（locked tests）。

规格：与底部追问框同款 sticky，滚动时始终留在窗口顶部；
顶栏与搜索框包在同一个 #top-sticky 里一次吸顶，不能各写 top:0 互相重叠。
"""
from __future__ import annotations

import os
import re
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parents[1]
PAGES = ROOT / "src/clipllm02/studio/web/pages"
RESULT_HTML = (PAGES / "result.html").read_text(encoding="utf-8")
CSS = (PAGES / "all-styles.css").read_text(encoding="utf-8")


def block(selector: str) -> str:
    m = re.search(re.escape(selector) + r"\s*\{([^}]*)\}", CSS)
    return m.group(1) if m else ""


class TestResultTopSticky:
    def test_topbar_and_search_row_wrapped_together(self):
        wrap = RESULT_HTML.find('id="top-sticky"')
        assert wrap >= 0, "结果页缺 #top-sticky 包裹层"
        end = RESULT_HTML.find("/#top-sticky", wrap)
        assert end > wrap, "#top-sticky 包裹层未闭合"
        topbar = RESULT_HTML.find('id="topbar"', wrap)
        search = RESULT_HTML.find('id="search-row"', topbar)
        assert wrap < topbar < search < end, \
            "顶栏与搜索框必须都在 #top-sticky 内，且顶栏在前"

    def test_group_sticks_to_top(self):
        b = block('body[data-page="result"] #top-sticky')
        assert b, "CSS 缺结果页 #top-sticky 规则"
        assert "position: sticky" in b and "top: 0" in b, \
            "顶栏组须 sticky 贴在视口顶部"
        assert "background: var(--surface)" in b, \
            "顶栏组须不透明背景，防止结果内容滚动时从底下透上来"

    def test_z_index_above_composer_below_resize_handle(self):
        top = block('body[data-page="result"] #top-sticky')
        composer = block("#followup-composer")
        m_top = re.search(r"z-index:\s*(\d+)", top)
        m_com = re.search(r"z-index:\s*(\d+)", composer)
        assert m_top and m_com, "顶栏组与追问条都须显式 z-index"
        assert int(m_top.group(1)) > int(m_com.group(1)), \
            "顶栏组 z-index 须高于追问条(10)，滚动时才压得住内容"
        assert int(m_top.group(1)) < 9999, \
            "顶栏组 z-index 须低于缩放手柄(9999)，否则挡住边缘拖拽"

    def test_margin_top_compat_after_wrapping(self):
        # 包一层后 #app > #topbar 不再匹配，需给包裹层内的顶栏补回 margin-top:0
        assert block('body[data-page="result"] #top-sticky > #topbar'), \
            "包裹后顶栏缺 margin-top:0 兼容规则，可能与页面默认 margin 叠加"
