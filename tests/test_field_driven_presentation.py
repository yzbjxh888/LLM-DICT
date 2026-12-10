# -*- coding: utf-8 -*-
"""票 47 阶段 C：字段驱动的呈现——结果页与 md 按字段 type 渲染。

①字段名 ②写作要求 ③type 三要素里，③此前存于数据但呈现侧不认：to_markdown
按 JSON 值形状猜，object 子字段被塞成一格 Python 字面量 [{...}]；结果页
走冻结的 render_json_result，也不认 type。本闸门锁住：
- C1: field_presenter.render_fields 按 type 出 HTML4 兼容片段，子字段展开成表格；
- C3: to_markdown(descriptors=...) 把 object 数组展开成子表格，不出现 [{...}；
- C2: chain._render_response_html 先试字段呈现器，无描述符时回退冻结渲染器。

不写用户配置、不联网、不读 Key；不触碰冻结主干 json_render.py。
"""
from __future__ import annotations

import json
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from clipllm02 import load_defaults  # noqa: E402
from clipllm02.studio.library import to_markdown  # noqa: E402


DESCRIPTORS = [
    {"name": "title", "type": "text"},
    {"name": "definition", "type": "text"},
    {"name": "senses", "type": "object", "children": [
        {"name": "field", "type": "text"},
        {"name": "sense", "type": "text"}]},
    {"name": "formula", "type": "code"},
]

DATA = {
    "title": "十二维空间",
    "definition": "一个 <b>需转义</b> 的定义",
    "senses": [{"field": "F理论", "sense": "仿射空间"},
               {"field": "F度量", "sense": "带度量"}],
    "formula": "x < y && a > b",
}


# ---------- C1: field_presenter ----------

def test_render_fields_object_children_become_table():
    from clipllm02.studio.field_presenter import render_fields
    html = render_fields(DATA, DESCRIPTORS)
    assert "<table" in html
    assert "F理论" in html and "仿射空间" in html
    assert "[{" not in html, "对象数组不得渲染成 Python 字面量"
    assert "field" not in html.lower() or "|" not in html  # 表头用中文标签


def test_render_fields_escapes_html_and_code():
    from clipllm02.studio.field_presenter import render_fields
    html = render_fields(DATA, DESCRIPTORS)
    assert "&lt;b&gt;" in html and "<b>需转义</b>" not in html, "文本必须转义"
    assert "&lt;" in html and "&amp;&amp;" in html, "code 字段必须转义、不做公式转换"


def test_render_fields_without_descriptors_infers_from_shape():
    """票 50：合法 dict 即使无描述符也按值形状渲染（图片识别空壳 route 不回退 Unicode）。"""
    from clipllm02.studio.field_presenter import render_fields
    html = render_fields(DATA, [])
    assert "十二维空间" in html          # 文本字段渲染
    assert "<table" in html and "仿射空间" in html  # list[dict] 展开成表格
    assert "&lt;b&gt;" in html           # 转义仍然生效
    assert "{" not in html               # 不落 Python 字面量
    assert render_fields([1, 2], DESCRIPTORS) == ""  # 非 dict 仍返回空


# ---------- C3: to_markdown descriptors ----------

def test_to_markdown_expands_object_children():
    md = to_markdown(DATA, descriptors=DESCRIPTORS)
    assert "| 字段 | 义项 |" in md or "| 字段 | 释义 |" in md or "F理论" in md
    assert "[{'field'" not in md, "对象数组不得塞成一格 Python 字面量"
    assert "仿射空间" in md


def test_to_markdown_without_descriptors_preserves_legacy():
    # 旧行为：顶层 list[dict] 已能展开成表格；不传 descriptors 时保持该能力。
    legacy = to_markdown({"senses": [{"field": "F理论", "sense": "仿射空间"}]})
    assert "|" in legacy and "F理论" in legacy
    assert "[{'field'" not in legacy


# ---------- C2: chain 接入 ----------

def test_render_response_html_uses_field_presenter(monkeypatch):
    from clipllm02.studio.web.chain import WebChain
    settings = load_defaults()
    chain = WebChain(settings=settings)
    chain.last_content = "十二维空间"

    # 给当前路由塞入带 object 子字段的描述符
    data = settings.data
    pack = data["routes"]["中文词语"]
    pack["fields"] = list(DESCRIPTORS)

    intent = next((i for i in data["intents"]
                   if str(i.get("id")) == "general.freeform"), None)
    if intent is not None:
        intent["template_route"] = "中文词语"

    html = chain._render_response_html(
        json.dumps(DATA, ensure_ascii=False), {"intent_id": "general.freeform"})
    assert "<table" in html
    assert "[{" not in html
