"""票 45：设置页 11 项修复的契约测试（返回值桥 / 结构化编辑 / 四按钮 / md 保存）。"""
from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from clipllm02.studio.web import settings_io, settings_actions
from clipllm02.studio.web.bridge import PageBridge
from clipllm02.studio.web.chain import WebChain
from clipllm02.settings import load_defaults

ROOT = Path(__file__).resolve().parents[1]
SETTINGS_HTML = ROOT / "src/clipllm02/studio/web/pages/settings.html"


# ---------- 返回值槽（promise 化） ----------
def test_return_value_slots_exist_and_return_json():
    b = PageBridge()
    s = load_defaults()
    b.settings_provider = lambda: s
    data = s.as_dict()
    snap = json.loads(b.snapshotSettings())
    assert snap == data
    dec = json.loads(b.getDecisionJson())
    assert "_instructions" in dec and len(dec) > 2  # 指令 + 10 类
    cat = json.loads(b.getSettingItem("category", "英语单词"))
    assert cat["name"] == "英语单词" and cat["description"]
    route_json = b.getRouteJson("英语单词")
    assert isinstance(json.loads(route_json), dict)


def test_return_value_slots_without_provider_safe():
    b = PageBridge()
    assert json.loads(b.snapshotSettings()) == {}
    assert json.loads(b.getDecisionJson()) == {}


# ---------- 拦截页：类别双字段 + 规则四字段 ----------
def test_category_update_name_and_description():
    base = load_defaults().as_dict()
    out = settings_actions.update_item(
        base, "category", "英语单词",
        {"name": "英语单词", "description": "新判别描述"})
    assert out["decision_model_categories"]["英语单词"] == "新判别描述"
    assert "英语单词" in out["routes"]  # 引用未断


def test_category_rename_syncs_refs():
    base = load_defaults().as_dict()
    old_primary = None
    for it in base["intents"]:
        if it.get("primary_route") == "英语单词":
            old_primary = it["id"]
            break
    out = settings_actions.update_item(
        base, "category", "英语单词",
        {"name": "英文词汇", "description": "英文的词条"})
    assert "英文词汇" in out["decision_model_categories"]
    assert "英语单词" not in out["decision_model_categories"]
    assert any(it.get("primary_route") == "英文词汇" for it in out["intents"])


def test_rule_update_four_fields_used_by_editor():
    base = load_defaults().as_dict()
    rid = next(iter(base["policy"]["rules"]))
    out = settings_actions.update_item(
        base, "rule", rid,
        {"detector": "regex", "pattern": "TEST-\\d+", "feature": "",
         "description": "测试说明"})
    rule = out["policy"]["rules"][rid]
    assert rule["pattern"] == "TEST-\\d+" and rule["description"] == "测试说明"


# ---------- 提示词页：字段新增走 cards 原语 + 高级 JSON ----------
def test_add_field_writes_fields_and_sections():
    base = load_defaults().as_dict()
    out = settings_actions.add_item(
        base, "field",
        {"route_id": "英语单词", "field_id": "test_field",
         "title": "测试字段", "question": "这是个什么？"})
    # 乙方案：启用字段写 variant 的描述符副本，按 name 断言；routes 投影不再写
    scope = "query_method:英语单词"
    variant = out["freeform_template"]["variants"][scope]
    assert "test_field" in [f.get("name") for f in variant["fields"]
                            if isinstance(f, dict)]
    assert "【测试字段】这是个什么？" in variant["sections"]["test_field"]
    assert "test_field" not in [f.get("name") if isinstance(f, dict) else f
                                 for f in out["routes"]["英语单词"]["fields"]]


def test_decision_json_apply_and_error():
    c = WebChain()
    base = copy.deepcopy(c.settings.as_dict())
    flat = settings_io.flat_decision_json(base)
    assert "_instructions" in flat
    from clipllm02.settings import apply_decision_model_json
    data, errors = apply_decision_model_json(base, json.dumps(
        {k: v for k, v in flat.items() if k != "_instructions"},
        ensure_ascii=False))
    assert not errors and len(data["decision_model_categories"]) >= 10
    _, errors2 = apply_decision_model_json(base, "{not json")
    assert errors2


# ---------- 查询方式：点子项回填（数据带全字段） ----------
def test_query_container_entries_carry_full_fields():
    c = WebChain()
    p = settings_io.build_settings_payload(c.settings)
    flat = p["containers"]["query_methods"]
    assert flat and "prompt_override" in flat[0] and "default_format" in flat[0]
    assert "followup_route" in flat[0] and "hint" in flat[0]


# ---------- 知识库：结果自动落 md ----------
def test_save_library_writes_md(tmp_path, monkeypatch):
    c = WebChain()
    data = copy.deepcopy(c.settings.as_dict())
    data["desktop_library_enabled"] = True
    data["desktop_library_dir"] = str(tmp_path)
    from clipllm02.studio.config import settings_from_data
    c.settings = settings_from_data(data)
    c.last_content = "自动保存测试"
    c._save_library('{"title":"T","answer":"A"}', "general.freeform",
                    is_followup=False)
    files = list(tmp_path.rglob("*.md"))
    assert len(files) == 1 and "自动保存测试" in files[0].read_text(encoding="utf-8")


# ---------- 整体：四按钮 + 标签保持 + 高级入口 ----------
def test_html_has_four_buttons_and_advanced_entries():
    text = SETTINGS_HTML.read_text(encoding="utf-8")
    for hook in ("settings-apply", "settings-cancel", "settings-confirm",
                 "settings-reset"):
        assert f'id="{hook}"' in text, hook
    assert "applyDecisionJson" in text and "applyRouteJson" in text
    assert "callSlotResult" in text  # 返回值槽包装
    assert "advanced-box" in text and "field-count" in text
    assert "showPage(keep)" in text  # 标签保持
    assert "confirmSettings" in text and "cancelSettings" in text


def test_reset_keeps_credentials():
    c = WebChain()
    data = copy.deepcopy(c.settings.as_dict())
    data["main_model_config"]["main_model_key"] = "KEEP-ME"
    data["main_model_config"]["main_model_api_url"] = "https://example.test/v1"
    from clipllm02.studio.config import settings_from_data
    c.settings = settings_from_data(data)
    c._on_settings_reset()
    assert c.settings.as_dict()["main_model_config"]["main_model_key"] == "KEEP-ME"
    assert c.settings.as_dict()["main_model_config"]["main_model_api_url"] == \
        "https://example.test/v1"
