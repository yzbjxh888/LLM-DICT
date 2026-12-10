"""生图第一段提示词（票 47 D3 定稿语义）。

用户 2026-12-07 最终拍板：FREEFORM_TEMPLATE（提示词页那张可增删字段的卡）
是全部提示词的唯一事实源；"固定契约"就是该卡字段渲染出的 CONTRACT_TEMPLATE。
生图两段链路的第一段也是一次普通自由查询——用唯一事实源的正文 + 输出契约
请求模型，模型按字段返回 JSON；第二段把 JSON 展平成简报后喂固定生图模板。

因此本文件早期锁的"prompt_override / route_prompts / BOOTSTRAP 三级取值、
第一段不套契约"语义已作废（见计划 D3）。新语义下：
- 正文来自 freeform_template["prompt"]（用户编辑正文的原样去处）；
- 子项 prompt_override 作为 custom_instruction 注入正文，不再单独成为整段；
- 第一段一定带【输出契约】；两级都空时用默认写作要求，不改回 BOOTSTRAP；
- 出厂 routes["中文词语"].prompt 那段专属契约文字不再泄漏到第一段。
"""
import os
import unittest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication  # noqa: E402

_APP = QApplication.instance() or QApplication([])

from clipllm02 import load_defaults  # noqa: E402
from clipllm02.models import IntentOption  # noqa: E402
from clipllm02.studio.web.chain import WebChain  # noqa: E402


def _settings(override="", body=""):
    s = load_defaults()
    data = s.data
    intents = [i for i in (data.get("intents") or [])
               if i.get("id") != "custom.生图"]
    intents.append({
        "id": "custom.生图", "label": "生图", "primary_route": "中文词语",
        "template_route": "", "render_route": "gen.static",
        "prompt_override": override, "enabled": True, "order": 110,
        "default_format": "static", "supported_formats": ["static"],
        "modalities": ["text", "image"],
    })
    data["intents"] = intents
    if body:
        data["freeform_template"]["prompt"] = body
    s.intents = tuple(IntentOption.from_dict(i) for i in intents)
    return s


class TestChartFirstStagePrompt(unittest.TestCase):
    def test_override_is_injected_as_custom_instruction(self):
        """新语义：子项 prompt_override 注入正文的"用户想要"，不再是整段。"""
        s = _settings(override="【子项专属】按我的方式画图")
        chain = WebChain(settings=s)
        got = chain._editable_prompt_for_first_stage("custom.生图")
        self.assertIn("【子项专属】按我的方式画图", got)
        self.assertIn("【输出契约", got)

    def test_edited_template_body_is_used(self):
        """新语义：用户编辑的正文存在 freeform_template["prompt"]。"""
        s = _settings(body="【我改过】整理成图表：{custom_instruction}")
        chain = WebChain(settings=s)
        got = chain._editable_prompt_for_first_stage("custom.生图")
        self.assertIn("【我改过】整理成图表", got)
        self.assertIn("【输出契约", got)

    def test_override_and_template_body_coexist(self):
        """新语义：正文与 custom_instruction 共存，不再二选一。"""
        s = _settings(override="【子项】", body="【模板正文】{custom_instruction}")
        chain = WebChain(settings=s)
        got = chain._editable_prompt_for_first_stage("custom.生图")
        self.assertIn("【子项】", got)
        self.assertIn("【模板正文】", got)

    def test_empty_uses_default_writing_requirement_with_contract(self):
        """两级都空：用默认写作要求 + 输出契约，不改回 BOOTSTRAP 骨架。"""
        s = _settings()
        chain = WebChain(settings=s)
        got = chain._editable_prompt_for_first_stage("custom.生图")
        self.assertIn("【输出契约", got)
        self.assertIn("适合生成图表", got)
        self.assertNotIn("不要输出 JSON", got)

    def test_builtin_json_template_not_leaked_to_first_stage(self):
        """出厂"中文词语"模板的专属契约文字不泄漏（第一段只认唯一事实源）。"""
        s = load_defaults()
        builtin = (s.data.get("routes") or {}).get("中文词语", {}).get("prompt", "")
        self.assertIn("严格按 JSON", builtin)  # 前提：出厂模板确实带契约
        chain = WebChain(settings=_settings())
        got = chain._editable_prompt_for_first_stage("custom.生图")
        self.assertNotIn(builtin[:40], got)


if __name__ == "__main__":
    unittest.main()
