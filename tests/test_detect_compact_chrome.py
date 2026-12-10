"""票 57 + 两行顶栏精修：初判页紧凑顶栏 + 底部压缩自定义 + 标签做窄。

改的是控件呈现（CSS/DOM 类），不碰功能桥接。
本测试锁定：
  1. 顶栏尺寸收紧（拖动条/搜索框/图标比旧值小）
  2. 标签 chip 做窄（能并排放下 2-3 个）
  3. 底部 fixed-render/send-config 视觉隐藏（DOM 保留给契约）
  4. 自定义输入变成底部压缩条（sticky 贴底 + 宽度随页面），发送键只留符号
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


class TestCompactTopbar(unittest.TestCase):
    def test_drag_handle_smaller(self):
        b = block("#drag-handle")
        self.assertIn("width: 16px", b)
        self.assertIn("height: 16px", b)

    def test_search_input_shorter(self):
        # 搜索框在第二行，选择器为组合式
        b = block("#topbar #search-input, #search-row #search-input")
        self.assertIn("min-height: 32px", b)

    def test_action_icons_smaller(self):
        b = block("#icon-web, #icon-new")
        self.assertIn("width: 24px", b)
        self.assertIn("height: 24px", b)

    def test_search_icon_smaller(self):
        b = block("#icon-search")
        self.assertIn("width: 24px", b)
        self.assertIn("height: 24px", b)


class TestNarrowTabs(unittest.TestCase):
    def test_tab_chip_narrow(self):
        b = block(".tab-chip")
        self.assertIn("max-width: 64px", b)

    def test_tab_label_narrow(self):
        b = block(".tab-label")
        self.assertIn("max-width: 38px", b)
        self.assertIn("font-size: 10px", b)


class TestHiddenBottom(unittest.TestCase):
    def test_fixed_render_has_legacy_class(self):
        self.assertIn('id="fixed-render"', HTML)
        m = re.search(r'<div id="fixed-render"[^>]*>', HTML)
        self.assertIsNotNone(m)
        self.assertIn("legacy-hidden", m.group(0))

    def test_send_config_has_legacy_class(self):
        m = re.search(r'<button id="send-config"[^>]*>', HTML)
        self.assertIsNotNone(m)
        self.assertIn("legacy-hidden", m.group(0))


class TestCustomBottomBar(unittest.TestCase):
    def test_custom_input_is_bottom_bar(self):
        b = block("#custom_input")
        self.assertIn("position: sticky", b)
        self.assertIn("bottom: 0", b)
        self.assertIn("width: 100%", b)
        self.assertNotIn("position: fixed", b)

    def test_send_button_symbol_only(self):
        m = re.search(r'<button id="send-custom"[^>]*>(.*?)</button>', HTML, re.S)
        self.assertIsNotNone(m)
        label = m.group(1).strip()
        self.assertEqual(label, "➤", "发送键只留符号，不留文字")

    def test_toggle_logic_kept(self):
        self.assertIn("zone.hidden = !zone.hidden", HTML)
        self.assertIn('aria-expanded', HTML)
