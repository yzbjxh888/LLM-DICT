"""顶栏整合（甲方案精修）locked tests.

- 放大镜内嵌在搜索框内右侧（浏览器式 🔍），不占新一行；id=icon-search。
- 搜索框随窗口伸缩（flex 1 1 / min-width 0），窄窗口下所有顶栏功能仍可见
  （按钮 flex:0 0 auto，不被挤出）。
- 查询视角双列：#angle-cards 用两列网格。
- 四周 resize：host.start_resize(edge)→startSystemResize；bridge 有信号；
  chain 接线；三页有 resize-edge 手柄。
- 未知意图（如配置里的 debate）不把 ValueError 冒泡到 UI，返回友好错误 record。
"""
import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import re
import unittest
from pathlib import Path
from unittest.mock import patch

from PySide6.QtWidgets import QApplication

from clipllm02.studio.web.host import WebShell
from clipllm02.studio.web.bridge import PageBridge
from clipllm02.studio.web.chain import WebChain
from clipllm02.settings import load_defaults

_APP = QApplication.instance() or QApplication([])
_PAGES = Path(__file__).resolve().parents[1] / "src/clipllm02/studio/web/pages"
_CSS = (_PAGES / "all-styles.css").read_text(encoding="utf-8")


class TestInlineSearchIcon(unittest.TestCase):
    def test_detect_has_inline_search_wrapper_and_icon(self):
        html = (_PAGES / "detect.html").read_text(encoding="utf-8")
        self.assertIn('id="search-box"', html, "搜索框需包一层 search-box 容器")
        self.assertIn('id="icon-search"', html, "放大镜需内嵌在搜索框内")
        # 放大镜必须在 search-box 容器内部，且不新起一行。
        box = re.search(r'id="search-box".*?</div>', html, re.S)
        self.assertIsNotNone(box, "search-box 需是包含放大镜的闭合容器")
        self.assertIn('id="icon-search"', box.group(0), "放大镜须在 search-box 内")

    def test_css_search_box_relative_and_icon_absolute_right(self):
        self.assertIn("#search-box", _CSS, "CSS 需定义 search-box 容器")
        block = re.search(r"#search-box\s*\{([^}]*)\}", _CSS)
        self.assertIsNotNone(block)
        self.assertIn("relative", block.group(1), "search-box 需 relative 定位")
        icon = re.search(r"#icon-search\s*\{([^}]*)\}", _CSS)
        self.assertIsNotNone(icon, "CSS 需定义 icon-search")
        self.assertIn("absolute", icon.group(1), "放大镜需绝对定位")
        self.assertIn("right", icon.group(1), "放大镜需贴在搜索框右侧")


class TestElasticAndNoOverflow(unittest.TestCase):
    def test_search_input_flexes_with_window(self):
        block = re.search(r"#search-box\s*\{([^}]*)\}", _CSS)
        self.assertIsNotNone(block, "search-box 需有弹性布局规则")
        self.assertRegex(block.group(1), r"flex:\s*1", "搜索框需 flex:1 随窗口伸缩")
        self.assertIn("min-width: 0", block.group(1), "搜索框需 min-width:0 可收缩")

    def test_topbar_buttons_never_squeezed_out(self):
        # 顶栏功能按钮固定尺寸 flex:0 0 auto，窄窗口不被挤出。
        # drag/close 单独声明；icon-web/icon-new 用组合选择器声明。
        self.assertIn("flex: 0 0 auto",
                      re.search(r"#drag-handle\s*\{([^}]*)\}", _CSS).group(1))
        self.assertIn("flex: 0 0 auto",
                      re.search(r"\.topbar-close\s*\{([^}]*)\}", _CSS).group(1))
        combo = re.search(r"#icon-web,\s*#icon-new\s*\{([^}]*)\}", _CSS)
        self.assertIsNotNone(combo, "icon-web/icon-new 需有组合样式规则")
        self.assertIn("flex: 0 0 auto", combo.group(1),
                      "icon-web/icon-new 需 flex:0 0 auto 保证不被挤出")


class TestTwoColumnAngles(unittest.TestCase):
    def test_angle_cards_two_columns(self):
        # 可能有多个 #angle-cards 规则（布局 flex + 网格），找含 grid 的那个块。
        blocks = re.findall(r"#angle-cards\s*\{([^}]*)\}", _CSS)
        self.assertTrue(any("grid" in b for b in blocks), "查询视角需网格布局")
        self.assertTrue(any("repeat(2" in b for b in blocks), "查询视角需双列")


class TestResizeEdges(unittest.TestCase):
    def test_bridge_has_resize_signal_and_slot(self):
        b = PageBridge()
        self.assertTrue(hasattr(b, "resizeWindowRequested"))
        self.assertTrue(hasattr(b, "resizeWindow"))
        seen = []
        b.resizeWindowRequested.connect(lambda e: seen.append(e))
        b.resizeWindow("right")
        self.assertEqual(seen, ["right"])

    def test_shell_has_start_resize(self):
        shell = WebShell()
        self.assertTrue(hasattr(shell, "start_resize"))
        shell.start_resize("bottom-right")  # offscreen 下不得抛异常
        shell.close()

    def test_chain_wires_resize_to_shell(self):
        chain = WebChain(settings=load_defaults(), with_shell=True)
        shell = chain.shell
        with patch.object(shell, "start_resize") as sr:
            chain._bridge.resizeWindow("left")
            self.assertTrue(sr.called, "resizeWindow 必须触发 shell.start_resize")

    def test_all_pages_have_resize_edges(self):
        for name in ("detect", "result", "settings"):
            html = (_PAGES / f"{name}.html").read_text(encoding="utf-8")
            self.assertIn('data-resize-edge', html, f"{name} 需有 resize 手柄")

    def test_css_no_scrollbar_gutter(self):
        # scrollbar-gutter:stable 在真机 WebEngine 下让最右侧三个缩放手柄
        # 命中失效（elementFromPoint=null），四边缩放整体报废。
        self.assertNotIn("scrollbar-gutter", _CSS,
                         "scrollbar-gutter 会击穿缩放手柄命中，禁止使用")
        self.assertIn("html { scrollbar-width: none; overflow-y: scroll; }", _CSS,
                      "html 滚动条须不占布局宽，否则右侧三手柄点不到")

    def test_tabstrip_js_binds_resize(self):
        js = (_PAGES / "tabstrip.js").read_text(encoding="utf-8")
        self.assertIn("data-resize-edge", js, "resize 手柄的 mousedown 需在共享 JS 里绑定")


class TestUnknownIntentNoCrash(unittest.TestCase):
    def test_unknown_intent_returns_error_record(self):
        chain = WebChain(settings=load_defaults(), with_shell=False)
        rec = chain.submit_intent("debate", content="x")
        self.assertIsInstance(rec, dict)
        self.assertIn("error", rec, "未知意图需返回 error record，不抛 ValueError")


if __name__ == "__main__":
    unittest.main()
