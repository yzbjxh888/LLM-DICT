"""出厂类别的专用字段必须迁进 variants，否则提示词正文与输出契约打架。

场景（2026-12-09 真实 bug）：文本查询 `$$\\int...$$` 与图片识别后自动续跑
都返回通用八字段。根因是 12-08 背景模板改造后 compose_prompt 从有效模板
取字段，但出厂 10 个类别的 fields/sections 一直只在 routes[rid] 投影里，
variants 为空 → 回落到 default_fields 通用八字段。

于是组装出的 prompt 自相矛盾：正文是公式专属 8 字段（read_aloud/meaning/
derivation/...），末尾「输出契约（不可修改）」却列通用八字段
（what_is_it/core_meaning/...，还带着"查的是哪个词"这种词语写作要求）。
模型按靠后且语气更强的契约输出，用户自然看到通用结构。

修复约定：出厂 routes[rid].fields/sections 一次性迁成
variants["query_method:<route_id>"]，幂等、绝不覆盖用户已改的变体。
"""
from clipllm02 import compose_prompt, load_defaults
from clipllm02.settings import Settings

MATH_FIELDS = {
    "title", "read_aloud", "structure", "meaning",
    "derivation", "behavior", "applications", "symbols",
}
GENERIC_ONLY = {"what_is_it", "core_meaning", "examples", "background",
                "perspectives", "caveats"}


def test_math_intent_uses_own_fields_not_generic():
    settings = load_defaults()
    intent = settings.intent("math.legacy")
    assert intent is not None, "夹具必须命中公式综合意图"
    composed = compose_prompt(intent, settings)

    assert set(composed.fields) == MATH_FIELDS, (
        f"公式意图必须用自己的 8 字段，实际={composed.fields}")
    assert not (GENERIC_ONLY & set(composed.fields)), (
        "不能回落到通用八字段——那正是用户报告的 bug")


def test_math_output_contract_matches_prompt_body():
    """正文与末尾输出契约必须列同一套字段，不能两套清单打架。"""
    settings = load_defaults()
    intent = settings.intent("math.legacy")
    prompt = compose_prompt(intent, settings).prompt
    assert "【输出契约" in prompt, "夹具必须存在输出契约段"
    contract = prompt.split("【输出契约", 1)[1]

    for name in ("read_aloud", "meaning", "derivation"):
        assert name in contract, f"输出契约必须列公式字段 {name}"
    for name in ("what_is_it", "core_meaning"):
        assert name not in contract, f"输出契约不能再列通用字段 {name}"


def test_every_builtin_route_with_fields_has_variant():
    data = load_defaults().as_dict()
    variants = data["freeform_template"]["variants"]
    covered = 0
    for rid, pack in (data.get("routes") or {}).items():
        if not isinstance(pack, dict) or not (pack.get("fields") or []):
            continue
        covered += 1
        assert f"query_method:{rid}" in variants, (
            f"出厂类别「{rid}」的字段必须迁进 variants")
    assert covered >= 10, f"夹具应覆盖 10 个出厂类别，实际 {covered}"


def test_migration_is_idempotent_and_keeps_user_variant():
    """重复加载不覆盖用户已改的变体。"""
    first = load_defaults().as_dict()
    variants = first["freeform_template"]["variants"]
    variants["query_method:LaTeX 公式"] = {"fields": [{"name": "我的字段",
                                                  "type": "text"}]}
    again = Settings(first).as_dict()
    assert again["freeform_template"]["variants"]["query_method:LaTeX 公式"] \
        == variants["query_method:LaTeX 公式"], "用户变体不能被迁移覆盖"
