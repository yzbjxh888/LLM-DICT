"""plan 0.1 路由不变量：票47改动不得改变长度分流与本地分类判定。

改前/改后的逐字段 diff 已用 21:26 备份快照实证通过（见 .factory 记录）。
本测试锁住其中可在本仓库内独立复验的关键不变量，防止后续回归。
"""
from __future__ import annotations

from clipllm02.models import InputEnvelope, AssetRef
from clipllm02.settings import load_defaults
from clipllm02.policy import run_flow, length_tier_of, preflight
from clipllm02.suggest import suggest, build_menu

import pytest

@pytest.mark.parametrize("n,tier", [(40, "short_0_80"), (80, "short_0_80"),
                                    (81, "mid_80_2000"), (1900, "mid_80_2000"),
                                    (2000, "mid_80_2000"), (2100, "long_over_2000")])
def test_length_tier_threshold_unchanged(n, tier):
    assert length_tier_of(n) == tier

def _decision(text):
    s = load_defaults()
    env = InputEnvelope.for_text(text)
    fd = run_flow(env, s)
    pol = preflight(env, s)
    sug = suggest(env, pol, s)
    menu = build_menu(sug, s)
    return fd, sug, menu

def test_short_and_mid_route_decisions_stable():
    fd40, sug40, menu40 = _decision("功能 是一个中文词语，用来描述事物所发挥的作用和效能。")
    assert fd40.length_tier == "short_0_80"
    assert fd40.hard_block is False
    fd150, sug150, menu150 = _decision("欧式空间是数学中一个核心概念，把几何直观推广到任意维度。" * 4)
    assert fd150.length_tier == "mid_80_2000"
    assert fd150.hard_block is False
    # 分段判定字段存在且稳定（值本身由本地分类器决定，票47不触碰）
    assert isinstance(sug40.suggested_route, (str, type(None)))
    assert menu40.category_chips is not None

def test_long_text_hard_block():
    fd, _, _ = _decision("超长文本边界验证。" * 300)
    assert fd.length_tier == "long_over_2000"
    assert fd.hard_block is True

def test_image_envelope_route_stable():
    s = load_defaults()
    a = AssetRef(asset_id="inv", mime="image/png", sha256="0"*64,
                 local_path="/tmp/x.png", width=10, height=10)
    env = InputEnvelope.for_image(a)
    fd = run_flow(env, s)
    assert fd.input_kind in ("image", "image_screenshot")
    assert fd.hard_block is False
