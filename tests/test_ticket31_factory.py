"""票31 Gate 1：出厂数据里必须有两个锁死的固定出图模板。

先写测试看它 RED，再建出厂数据。presentation 挂在模板级（spec.md:179 的口子），
库绑定写死，提示词正文由后续会话补齐（本票只建出厂数据与结构）。
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "spec" / "builtin_render_templates.json"


def _templates():
    assert DATA.is_file(), f"缺出厂数据：{DATA}"
    payload = json.loads(DATA.read_text(encoding="utf-8"))
    templates = payload.get("templates")
    assert isinstance(templates, list) and len(templates) == 2, templates
    return {str(t["template_id"]): t for t in templates}


def test_two_fixed_render_templates_exist_in_factory_data():
    by_id = _templates()
    assert set(by_id) == {"render.static", "render.interactive"}, set(by_id)


def test_template_level_presentation_is_the_authority_and_libraries_are_hardcoded():
    by_id = _templates()
    static = by_id["render.static"]
    interactive = by_id["render.interactive"]
    # spec.md:179 说模板自声明呈现方式；schema TemplateDeclaration 没有该字段。
    # 本票只在出厂数据层补上，不改 spec/schema/GLOSSARY 文件。
    assert static["presentation"] == "static", static
    assert interactive["presentation"] == "interactive", interactive
    # 库绑定写死，不交给模型在白名单挑。
    assert static["library"] == "ECharts", static
    assert interactive["library"] == "plotly.js", interactive
    assert static["capture"] == "dom", static
    assert interactive["dragmode"] == "turntable", interactive


def test_fixed_templates_carry_prompt_text_and_followup_route():
    by_id = _templates()
    for template_id, item in by_id.items():
        # 第一轮由用户提供两段生成提示词后已补正文，模型据此产出图表代码。
        assert isinstance(item["prompt"], str) and item["prompt"].strip(), template_id
        assert item["followup_route"] == template_id, template_id  # 图片识别后指定
        assert item["enabled"] is True, template_id
