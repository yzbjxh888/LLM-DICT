"""结果页放大镜 = 重新复制初判与查询路由；地球 = 联网引擎搜索，两者不重叠。

用户 2026-12-10 定案：结果页点放大镜应把搜索框内容当作一次新查询，
重新走「复制初判 → 查询方式路由」（等价重新复制一遍这个词），
而不是和 🌐 一样走引擎下拉联网搜。
"""
from pathlib import Path

PAGES = Path(__file__).resolve().parents[1] / "src/clipllm02/studio/web/pages"


def test_result_magnifier_requeries_route_not_web_search():
    html = (PAGES / "result.html").read_text(encoding="utf-8")
    icon_start = html.find('id="icon-search"')
    assert icon_start >= 0, "结果页放大镜不存在"
    block = html[icon_start:icon_start + 260]
    # 放大镜须走重新查询（requery/requestSearch），不再走引擎下拉 webMenu
    assert "webMenu" not in block, "放大镜仍与联网搜索重叠（走 webMenu）"
    assert "requery" in block, "放大镜须走 requery（重新初判路由）"
    # requery 的实现必须调 bridge.requestSearch → on_query_submitted → 初判路由
    fn_start = html.find("window.requery = function")
    assert fn_start >= 0, "缺少 window.requery 实现"
    fn = html[fn_start:fn_start + 400]
    assert "requestSearch" in fn, "requery 须调 b.requestSearch（重新查询路由）"
    assert "search-input" in fn, "requery 须取搜索框内容"


def test_result_web_still_uses_engine_dropdown():
    html = (PAGES / "result.html").read_text(encoding="utf-8")
    web_start = html.find('id="icon-web"')
    block = html[web_start:web_start + 200]
    assert "webMenu" in block, "🌐 须保留引擎下拉（与放大镜区分）"
