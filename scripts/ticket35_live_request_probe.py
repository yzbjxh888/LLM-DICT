#!/usr/bin/env python3
"""票 35 验收②：真入口启动后的真网关链路（假响应注入，Key 只打印布尔）。

注入点在 gateway.py 的 urllib.request.urlopen（真实 Gateway.explain 会走到
那里），不是 mock explain；StudioApp 由 __main__.main() 自己构造，chain 必须
是 studio.web_chain 而不是旁挂探针的 WebChain。
"""
import json
import os
import socket
import sys
import traceback
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
os.environ["QT_QPA_PLATFORM"] = os.environ.get("QT_QPA_PLATFORM", "xcb")
os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = (
    "--no-sandbox --enable-unsafe-swiftshader --ignore-gpu-blocklist "
    "--enable-webgl --disable-background-networking --disable-local-file-access")

from PySide6.QtCore import Qt, QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

QApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts, True)
_APP = QApplication.instance() or QApplication([])

from clipllm02 import load_defaults  # noqa: E402
import clipllm02.studio.__main__ as entry  # noqa: E402
import clipllm02.studio.app as app_mod  # noqa: E402
import clipllm02.studio.config as config_mod  # noqa: E402
from clipllm02.desktop import gateway as gw_mod  # noqa: E402
import clipllm02.studio.web.host as host_mod  # noqa: E402
from clipllm02.studio.web.chain import FAKE_RETURNS  # noqa: E402

CREATED = []
CONTAINERS = []
STATUS = {"ok": False}
_REAL = app_mod.StudioApp
_REAL_CONTAINER = host_mod.RenderContainer

STRUCTURED = {
    "title": "票35真链路标题",
    "type": {"kind": "分治", "parts": ["选主元", "分区"]},
    "code": "def quick_sort(a):\n    return a",
    "note_html": "<b>票35自带片段</b>",
}
RAW_TEXT = "票35 真链路输入：量子退相干"


class _Recording(_REAL):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        CREATED.append(self)


class _RecordingContainer(_REAL_CONTAINER):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        CONTAINERS.append(self)


def _probe_settings():
    s = load_defaults()
    # 仅占位 URL / 模型名（非 Key），让 Gateway.explain 能构造 Request；
    # 真正的网络调用在 fake_urlopen 处被换成假响应。
    s.data["desktop_api_url"] = "http://127.0.0.1:9/v1/chat/completions"
    s.data["desktop_model"] = "ticket35-probe-model"
    return s


app_mod.StudioApp = _Recording
config_mod.load_config = _probe_settings
entry.check_single_instance = lambda: None
host_mod.RenderContainer = _RecordingContainer


class _Reply:
    def __init__(self, payload):
        self._body = json.dumps(payload, ensure_ascii=False).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        return False

    def read(self):
        return self._body


def _openai_reply(text):
    return _Reply({"choices": [{"message": {"content": text}}]})


def dump(urlopen):
    try:
        assert len(CREATED) == 1
        studio = CREATED[0]
        chain = studio.web_chain
        shell = studio.web_shell
        assert chain is studio.web_chain and chain.shell is shell

        studio.clip_monitor.text_found.emit(RAW_TEXT)
        chain.bridge.intentSubmitted.emit("zh.legacy")

        assert CHAT["n"] == 1, "真网关 urlopen 未被调用"
        request = CHAT["requests"][-1]
        sent = json.loads(request.data)
        recs = [e["record"] for e in chain.events if e["type"] == "intent"]
        assert sent["messages"][0]["content"] == recs[-1]["prompt"], \
            "网关收到的不是本链 compose_prompt 的正文"
        assert shell.current_page == "result"
        fields = json.loads(shell.js(
            "JSON.stringify({html:document.querySelector('#result-fields')"
            ".innerHTML,kind:document.body.dataset.fields_kind})"))
        for token in ("票35真链路标题", "分治", "选主元", "<dl>",
                      "def quick_sort", "票35自带片段"):
            assert token in fields["html"], f"结果页缺字段：{token}"
        assert fields["kind"] == "structured"
        print(f"GATEWAY_CALLS={CHAT['n']} PROMPT_MATCH=True "
              f"URL={request.full_url} FIELDS_KIND={fields['kind']}")
        print(f"FIELDS html_chars={len(fields['html'])} "
              f"object=True code=True html=True")

        chain.bridge.fixedTemplateSelected.emit("render.interactive")
        assert CHAT["n"] == 2, "固定模板没有走真网关"
        assert CONTAINERS, "固定模板没有创建 RenderContainer"
        container = CONTAINERS[-1]
        chart = json.loads(container.js(
            "JSON.stringify({type:document.querySelector('#plotly-div')"
            "&& Plotly ? String(document.querySelector('#plotly-div').data"
            "&& document.querySelector('#plotly-div').data[0].type) : 'none'})"))
        print(f"CHART type={chart.get('type')} "
              f"fixed_stage={chain.bridge.snapshot().get('fixed_stage')}")
        assert chart.get("type") == "scatter3d", "固定出图未画出 plotly 3D 图"

        settings = load_defaults()
        main_set = bool(settings.main_model_config.get("main_model_key"))
        decision_set = bool((settings.get("decision_model_config") or {}).get(
            "decision_model_key"))
        print(f"MAIN_KEY_SET={main_set} DECISION_KEY_SET={decision_set}")
        print("NETWORK=0 (fake urlopen only)")
        STATUS["ok"] = True
        print("LIVE_REQUEST_PROBE=PASS")
    except Exception:
        traceback.print_exc()
        print("LIVE_REQUEST_PROBE=FAIL")
    finally:
        app = QApplication.instance()
        if app is not None:
            app.quit()


def _force_quit():
    if not STATUS["ok"]:
        print("LIVE_REQUEST_PROBE=TIMEOUT")
    app = QApplication.instance()
    if app is not None:
        app.quit()


replies = [_openai_reply(json.dumps(STRUCTURED, ensure_ascii=False)),
           _openai_reply(json.dumps(FAKE_RETURNS["render.interactive"],
                                    ensure_ascii=False))]
CHAT = {"n": 0, "requests": []}
ALL_URLS = []


def fake_urlopen(request, *args, **kwargs):
    url = str(getattr(request, "full_url", ""))
    ALL_URLS.append(url)
    if "systemone" in url:
        # 剪贴板事件会先触发短段初判的 SystemOne 请求；与网关链路分开计数。
        return _Reply({"answers": {"category": {
            "choice": "通用解析", "probabilities": {"通用解析": 1.0}}}})
    i = CHAT["n"]
    CHAT["n"] += 1
    CHAT["requests"].append(request)
    if i >= len(replies):
        raise RuntimeError("unexpected extra gateway call")
    return replies[i]


with patch.object(gw_mod.GatewayConfig, "enabled", property(lambda self: True)), \
        patch.object(gw_mod.urllib.request, "urlopen",
                     side_effect=fake_urlopen) as urlopen:
    QTimer.singleShot(2000, lambda: dump(urlopen))
    QTimer.singleShot(20000, _force_quit)
    rc = entry.main(["--offscreen"])

print(f"MAIN_RETURN={rc}")
sys.exit(0 if STATUS["ok"] else 1)
