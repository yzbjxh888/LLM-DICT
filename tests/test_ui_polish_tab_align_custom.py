"""UI 精修：标签更小且行高一致、查询视角文字左对齐、自定义框贴底无外框。

纯 CSS/DOM 呈现改动，不碰功能桥接。文本级断言，headless 可跑。
"""
import re
import unittest
from pathlib import Path

PAGES = Path(__file__).resolve().parents[1] / "src/clipllm02/studio/web/pages"
CSS = (PAGES / "all-styles.css").read_text(encoding="utf-8")
HTML = (PAGES / "detect.html").read_text(encoding="utf-8")


def block(selector):
    m = re.search(re.escape(selector) + r"\s*\{([^}]*)\}", CSS)
    return m.group(1) if m else ""


class TestSmallerConsistentTabs(unittest.TestCase):
    def test_topbar_row_height_tight(self):
        b = block("#topbar")
        self.assertIn("min-height: 18px", b)

    def test_drag_handle_matches_row(self):
        b = block("#drag-handle")
        self.assertIn("width: 16px", b)
        self.assertIn("height: 16px", b)

    def test_tab_chip_smaller(self):
        b = block(".tab-chip")
        self.assertIn("max-width: 64px", b)

    def test_tab_label_smaller(self):
        b = block(".tab-label")
        self.assertIn("max-width: 38px", b)
        self.assertIn("font-size: 10px", b)

    def test_close_buttons_smaller_and_equal(self):
        b = block(".topbar-close")
        self.assertIn("min-width: 18px", b)
        self.assertIn("height: 18px", b)


class TestQueryViewLeftAlign(unittest.TestCase):
    def test_angle_card_text_left(self):
        b = block(".angle-card")
        self.assertIn("text-align: left", b)


class TestCustomStripNoFrame(unittest.TestCase):
    def test_no_outer_frame(self):
        b = block("#custom_input")
        self.assertNotIn("border:", b)
        self.assertNotIn("border-radius:", b)
        self.assertNotIn("box-shadow:", b)

    def test_background_is_one_with_page(self):
        b = block("#custom_input")
        self.assertIn("background: transparent", b)

    def test_still_bottom_strip(self):
        b = block("#custom_input")
        self.assertIn("position: sticky", b)
        self.assertIn("bottom: 0", b)


class TestChromeNoOuterFrame(unittest.TestCase):
    """标签与顶栏按钮去掉背景块和边框，与页面背景一体。"""

    def test_tab_chip_no_border(self):
        self.assertNotIn("border:", block(".tab-chip"))

    def test_tab_chip_no_background(self):
        self.assertNotIn("background:", block(".tab-chip"))

    def test_active_chip_no_frame(self):
        b = block(".tab-chip.is-active")
        self.assertNotIn("background:", b)
        self.assertNotIn("border-color:", b)

    def test_active_chip_marked_by_text_only(self):
        # 去掉底色后，选中态靠文字颜色+加粗区分，必须保留
        b = block(".tab-chip.is-active .tab-label")
        self.assertIn("font-weight: 600", b)

    def test_icon_new_no_white_background(self):
        self.assertNotIn("background: #fff", block("#icon-new"))

    def test_icon_web_no_blue_background(self):
        self.assertNotIn("background: var(--accent-soft)", block("#icon-web"))


if __name__ == "__main__":
    unittest.main()
