"""旧 QT 原生界面剥离 S0：票据校验端口（零 Qt 依赖）。

app.py 的 _on_vision_done 有三道"迟到请求必须丢弃"的票据校验：
  ① closed-tab（tab 已被关闭）—— 依赖 QueryTab 类型与 MainWindow._tabs，
     属于 UI 层职责，仍留在 app.py，不进本模块。
  ② generation —— 用户又点了一次/换图后旧请求迟到。
  ③ envelope_id —— 图片信封换了，旧请求迟到。

本模块收口 ②③：纯函数、只吃普通值，不 import PySide6 / QueryTab /
MainWindow。G 簇测试与未来的 Web 侧入口都能直接调用同一份实现，避免
"旧界面一套票据、新界面另一套"的分叉（剥离地图 S0 / S10）。
"""

from typing import Optional, Tuple

DropReason = str  # "" 表示放行；否则为 _diag(reason=...) 的字面值


def vision_ticket_allowed(
    payload: tuple,
    request_generation,
    tab_envelope_id: Optional[str],
) -> Tuple[bool, DropReason]:
    """校验一条视觉识别回载是否仍属当前请求。

    payload: _on_vision_done 收到的载荷元组；第 7/8 项是 generation /
             envelope_id（老载荷可能没有这两项）。
    request_generation: tab.request_generation（当前标签的请求代号）。
    tab_envelope_id: tab.env.envelope_id 或 None（无信封）。

    返回 (是否放行, 丢弃原因)；原因与原有 _diag 文案逐字一致，
    便于既有测试与日志不回归。
    """
    generation = payload[6] if len(payload) > 6 else None
    if generation is not None and generation != request_generation:
        return False, "stale-vision"

    envelope_id = str(payload[7]) if len(payload) > 7 else ""
    if envelope_id and (tab_envelope_id is None
                        or envelope_id != tab_envelope_id):
        return False, "stale-vision-envelope"

    return True, ""


__all__ = ["vision_ticket_allowed"]
