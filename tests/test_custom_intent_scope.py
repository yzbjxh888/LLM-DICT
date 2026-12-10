"""自定义查询方式的模板字段必须被请求读到。

场景（2026-12-09 真实 bug）：用户在提示词模板页建了「翻译」模板并设了字段，
又在查询方式里把「翻译」作为「中文词语」的子项添加（intent id=custom.翻译,
template_route=翻译）。UI 把字段写进 `query_method:翻译`（route id），但
compose_prompt 缺省按 `query_method:custom.翻译`（intent id）解析，两者对不上，
请求永远读到 default_fields 的通用八字段——用户改的字段不生效。

修复约定：compose_prompt 解析作用域时，template_route 与 intent.id 都要查，
template_route 优先（UI 写入按模板页选中的 route id）。
"""
import copy

from clipllm02 import compose_prompt, load_defaults
from clipllm02.settings import Settings
from clipllm02.template_pack import set_template_pack


def _make_custom_intent(data, *, intent_id, template_route, primary_route):
    base = next(i for i in data["intents"] if i.get("id") == "zh.legacy")
    custom = copy.deepcopy(base)
    custom.update({
        "id": intent_id, "label": template_route,
        "template_route": template_route, "primary_route": primary_route,
        "prompt_override": "", "custom": True,
    })
    data["intents"].append(custom)
    data["routes"][template_route] = {
        "id": template_route, "label": template_route, "enabled": True,
        "query_type": "free", "kind": "route", "prompt": "",
        "sections": {}, "fields": [], "derived_template_source": "user",
    }
    return custom


def test_custom_intent_reads_template_route_scope_fields():
    data = load_defaults().as_dict()
    _make_custom_intent(data, intent_id="custom.翻译",
                        template_route="翻译", primary_route="中文词语")
    # UI 写入：字段挂在模板页选中的 route id 上。
    data = set_template_pack(data, "query_method:翻译", fields=[
        {"name": "翻译", "type": "text",
         "display_instruction": "将中文翻译成英文，并举几个例子"},
    ])

    settings = Settings(data)
    intent = settings.intent("custom.翻译")
    assert intent is not None, "夹具必须命中自定义意图"
    composed = compose_prompt(intent, settings)

    assert "翻译" in composed.fields, (
        f"请求必须读到模板页设置的「翻译」字段，实际={composed.fields}")
    assert "what_is_it" not in composed.fields, (
        "不能回落到通用八字段——那正是用户报告的 bug")


def test_intent_id_scope_still_works():
    """旧约定 query_method:<intent.id> 不能破坏（兼容既有数据与测试）。"""
    data = load_defaults().as_dict()
    _make_custom_intent(data, intent_id="custom.翻译",
                        template_route="翻译", primary_route="中文词语")
    data = set_template_pack(data, "query_method:custom.翻译",
                             fields=["what_is_it", "structure"])
    settings = Settings(data)
    intent = settings.intent("custom.翻译")
    composed = compose_prompt(intent, settings)
    assert "what_is_it" in composed.fields
    assert "structure" in composed.fields
