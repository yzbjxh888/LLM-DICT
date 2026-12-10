"""本轮三处 UI 修复的回归锁定：

1. 新增搜索引擎：add_item('provider') 必须写 url_template（不是 url），
   且值带 %s/{q} 占位符——否则 commit → load_settings → SearchProvider.from_dict
   抛 KeyError: 'url_template'（用户实测崩溃）。
2. 顶栏关窗×：三页 DOM 保留 b.closeWindow()（回归契约），但加 legacy-hidden 隐藏；
   标签红叉（closeTab）不受影响，逐标签关闭能力保留。
3. 页面背景：html/body 用 --surface（白），不再露 --page 浅灰形成底部空白区。
"""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PAGES = ROOT / "src/clipllm02/studio/web/pages"


class TestAddProviderNoCrash:
    def test_add_provider_writes_url_template_and_survives_load(self):
        from clipllm02.studio.web.settings_actions import add_item
        from clipllm02.studio.config import settings_from_data
        from clipllm02.settings import load_defaults

        out = add_item(load_defaults().as_dict(), "provider", {"label": "测试搜索"})
        providers = out.get("search_providers") or []
        added = [p for p in providers if "测试搜索" in str(p.get("label", ""))]
        assert added, "新增的 provider 应出现在 search_providers"
        p = added[-1]
        assert "url_template" in p, "必须写 url_template，不能是 url"
        assert "url" not in p, "不应再写旧的 url 字段"
        assert "%s" in p["url_template"] or "{q}" in p["url_template"], \
            "url_template 必须带查询占位符"
        # 关键：整条 commit 链不崩
        settings = settings_from_data(out)
        assert any(getattr(x, "id", "") == p["id"] for x in settings.providers)

    def test_add_provider_with_explicit_url_template_kept(self):
        from clipllm02.studio.web.settings_actions import add_item
        from clipllm02.settings import load_defaults

        out = add_item(load_defaults().as_dict(), "provider",
                       {"label": "自定义", "url_template": "https://x.test/s?q=%s"})
        added = [p for p in out["search_providers"] if p.get("label") == "自定义"]
        assert added and added[-1]["url_template"] == "https://x.test/s?q=%s"


class TestTopbarCloseVisible:
    @pytest.mark.parametrize("name", ["detect", "result", "settings"])
    def test_topbar_close_visible_contract_kept(self, name):
        html = (PAGES / f"{name}.html").read_text(encoding="utf-8")
        assert 'id="topbar-close"' in html, "DOM 保留（关窗桥接契约）"
        assert "b.closeWindow()" in html, "closeWindow 调用保留（回归契约）"
        m = re.search(r'<button id="topbar-close"[^>]*>', html)
        assert m and "legacy-hidden" not in m.group(0), \
            f"{name} 关窗×须可见（用户 2026-12-10 定稿保留右上角×）"
        assert "topbar-close" in m.group(0)



class TestPageBackground:
    def test_html_body_use_surface_not_page(self):
        css = (PAGES / "all-styles.css").read_text(encoding="utf-8")
        import re
        html_rule = re.search(r"html\s*\{([^}]*)\}", css).group(1)
        body_rule = re.search(r"body\s*\{([^}]*)\}", css).group(1)
        assert "background: var(--surface)" in html_rule
        assert "background: var(--surface)" in body_rule
        assert "background: var(--page)" not in html_rule
        assert "background: var(--page)" not in body_rule
