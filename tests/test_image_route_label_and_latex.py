"""图片初判路由标签 + 全局输出契约 LaTeX 规则。

背景：
- 图片输入时 build_detect_payload 的 current 三级优先（category_id /
  menu.category / cls.category）全空，兜底到 categories[0]="英语单词"，
  导致图片初判页顶部类别标签错误显示为「英语单词」。
  正解：图片输入且用户未手动选类别时，current 取图片路由「图片识别」；
  文本输入行为完全不变；用户手动 category_id 始终最高优先（视角切换有效）。
- 第一轮查询（含 general.freeform 自定义输入）走全局 CONTRACT_TEMPLATE，
  必须要求模型把公式一律用 LaTeX 命令表示，避免返回 ∫/√ 等 Unicode 近似。

不碰冻结主干：新增独立测试文件，不修改任何账本受控测试。
"""
import copy
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from clipllm02.prompts import CONTRACT_TEMPLATE, build_request_prompt  # noqa: E402
from clipllm02.settings import load_defaults  # noqa: E402
from clipllm02.studio.config import settings_from_data  # noqa: E402
from clipllm02.models import UserSelection  # noqa: E402
from clipllm02.studio.web.chain import build_detect_payload  # noqa: E402


class TestImageRouteLabel(unittest.TestCase):
    def test_image_current_category_is_image_route(self):
        """图片输入、用户未选类别 → 顶部标签为「图片识别」。"""
        payload = build_detect_payload("图片内容", input_kind="image_screenshot",
                                       settings=load_defaults())
        self.assertEqual(payload.get("current_category"), "图片识别")

    def test_text_current_category_unchanged(self):
        """文本输入行为完全不变：仍按出厂第一个类别兜底。"""
        payload = build_detect_payload("profile", input_kind="text",
                                       settings=load_defaults())
        self.assertEqual(payload.get("current_category"), "英语单词")

    def test_manual_category_wins_on_image(self):
        """图片输入下用户手动选类别最高优先——保证视角/类别切换有效。"""
        payload = build_detect_payload(
            "图片内容", input_kind="image_screenshot",
            settings=load_defaults(), category_id="LaTeX 公式")
        self.assertEqual(payload.get("current_category"), "LaTeX 公式")

    def test_image_subroutes_and_views_intact(self):
        """改标签不得破坏 4 个图片子项与其它视角。"""
        settings = load_defaults()
        payload = build_detect_payload("图片内容", input_kind="image_screenshot",
                                       settings=settings)
        cards = [c.get("id") for c in payload.get("angle_cards") or []]
        for wanted in ("image.ocr", "image.table", "image.explain", "image.annotate"):
            self.assertIn(wanted, cards, f"图片子项 {wanted} 不得丢失")
        self.assertEqual(len(cards), 4)
        self.assertTrue(payload["menu"]["recommended"], "推荐视角不得为空")
        self.assertTrue(payload["menu"]["others"], "其它视角不得为空")


class TestGlobalContractLatexRule(unittest.TestCase):
    def test_contract_requires_latex_for_formulas(self):
        """全局契约必须要求公式用 LaTeX 命令、禁止 Unicode 符号。"""
        self.assertIn("LaTeX", CONTRACT_TEMPLATE)
        self.assertTrue(
            ("公式" in CONTRACT_TEMPLATE and "Unicode" in CONTRACT_TEMPLATE)
            or "根号" in CONTRACT_TEMPLATE,
            "契约须明确公式书写规则（LaTeX + 禁 Unicode 近似）")

    def test_freeform_first_round_carries_latex_rule(self):
        """第一轮通用自由输入（自定义）提示词带上公式 LaTeX 规则。"""
        settings = settings_from_data(copy.deepcopy(load_defaults().data))
        sel = UserSelection(request_id="r", envelope_id="e", domain_id="d",
                            intent_id=None, format_id="f",
                            custom_instruction="这是什么", free_input_mode="instruction")
        composed = build_request_prompt(sel, settings, content="一段含公式的截图文字")
        self.assertIn("LaTeX", composed.prompt)
