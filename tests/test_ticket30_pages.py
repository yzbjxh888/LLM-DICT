"""票30 ② 页面层：三页真 HTML 在 qrc + 沙箱 + 双向数据通道。"""
from __future__ import annotations

import os
from pathlib import Path

import pytest
from PySide6.QtCore import QFile, QUrl
from PySide6.QtWidgets import QApplication

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def qapp():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    return QApplication.instance() or QApplication([])


def _qrc_text(url: str) -> str:
    handle = QFile(url.replace("qrc:/", ":/", 1))
    assert handle.open(QFile.OpenModeFlag.ReadOnly), url
    data = bytes(handle.readAll()).decode("utf-8")
    handle.close()
    return data


def test_web_module_files_exist():
    base = ROOT / "src" / "clipllm02" / "studio" / "web"
    for name in ("host.py", "sandbox.py", "bridge.py", "whitelist.py",
                 "resources.qrc", "resources_rc.py"):
        assert (base / name).is_file(), name


def test_three_pages_are_real_html_in_qrc():
    from clipllm02.studio.web.host import DOM_MARKERS, PAGE_URLS
    assert set(PAGE_URLS) == {"detect", "result", "settings"}
    for name, url in PAGE_URLS.items():
        assert url.startswith("qrc:/pages/"), url
        text = _qrc_text(url)
        assert "<!doctype html>" in text.lower(), name
        assert DOM_MARKERS[name] in text, name
        assert "<script" in text and "</html>" in text.lower(), name


def test_qrc_pages_match_source_files():
    """编译资源必须与源文件逐字节一致；改了 HTML 忘了 rcc 会在这里拦住。"""
    from clipllm02.studio.web.host import PAGE_URLS
    base = ROOT / "src" / "clipllm02" / "studio" / "web" / "pages"
    for name, url in PAGE_URLS.items():
        source = (base / f"{name}.html").read_text(encoding="utf-8")
        assert _qrc_text(url) == source, (
            f"{name}: qrc 是旧版本，请重新运行 pyside6-rcc resources.qrc -o resources_rc.py")


def test_settings_qrc_has_grouped_query_tree():
    """决策模型类别 -> 查询方式的两级树必须真的编进 qrc（不是扁平列表）。"""
    from clipllm02.studio.web.host import PAGE_URLS
    text = _qrc_text(PAGE_URLS["settings"])
    assert "renderQueryTree" in text
    assert "containers.query_groups" in text
    assert "query-groups" in text


def test_sandbox_policy_denies_network_disk_and_allows_only_qrc():
    from clipllm02.studio.web.sandbox import DEFAULT_POLICY, describe
    d = describe(DEFAULT_POLICY)
    assert d["allowed_schemes"] == ["qrc"]
    assert d["allow_remote_urls"] is False
    assert d["allow_file_urls"] is False
    assert d["local_storage"] is False
    assert d["javascript"] is True
    assert any("disable-local-file-access" in f for f in d["chromium_flags"])
    assert any("disable-background-networking" in f for f in d["chromium_flags"])


def test_sandbox_interceptor_blocks_http_and_file_but_not_qrc(qapp):
    from clipllm02.studio.web.sandbox import QrcOnlyInterceptor

    class Info:
        def __init__(self, url):
            self._url = QUrl(url)
            self.blocked = None

        def requestUrl(self):
            return self._url

        def block(self, value):
            self.blocked = value

    interceptor = QrcOnlyInterceptor()
    for allowed in ("qrc:/pages/detect.html", "qrc:/vendor/plotly.min.js"):
        info = Info(allowed)
        interceptor.interceptRequest(info)
        assert info.blocked is False, allowed
    for blocked in ("https://example.com/x", "http://x",
                    "file:///etc/passwd", "data:text/html,x"):
        info = Info(blocked)
        interceptor.interceptRequest(info)
        assert info.blocked is True, blocked


def test_bridge_carries_data_both_directions(qapp):
    from clipllm02.studio.web.bridge import PageBridge
    bridge = PageBridge()
    fed, intents, configs, followups = [], [], [], []
    bridge.dataFed.connect(lambda x: fed.append(x))
    bridge.intentSubmitted.connect(lambda x: intents.append(x))
    bridge.configChanged.connect(lambda k, v: configs.append((k, v)))
    bridge.followupSubmitted.connect(lambda x: followups.append(x))
    bridge.feed({"page": "detect", "fields": {"a": 1}})
    bridge.submitIntent("intent-1")
    bridge.setConfig("theme", "dark")
    bridge.submitFollowup("再问一句")
    assert fed == [{"page": "detect", "fields": {"a": 1}}]
    assert intents == ["intent-1"]
    assert configs == [("theme", "dark")]
    assert followups == ["再问一句"]
    assert bridge.snapshot()["page"] == "detect"
