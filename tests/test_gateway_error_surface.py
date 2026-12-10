"""网关失败必须在结果页显示具名错误，不能留空白页。"""
from types import SimpleNamespace

from clipllm02.studio.web.chain import WebChain


class FakeShell:
    def __init__(self):
        self.fed = []
        self.current_page = "result"

    def set_page(self, name):
        self.current_page = name

    def feed(self, payload):
        self.fed.append(payload)


def test_gateway_failure_shows_error_instead_of_blank_result():
    chain = WebChain()
    shell = FakeShell()
    chain._shell = shell
    result = SimpleNamespace(ok=False, raw="",
                             error="网络请求失败：<SSL EOF>")
    out = chain._deliver({"result": result})
    assert out["ok"] is False
    assert out["fields_kind"] == "error"
    payload = shell.fed[-1]
    assert payload["fields_kind"] == "error"
    assert "网络请求失败" in payload["fields_html"]
    assert "&lt;SSL EOF&gt;" in payload["fields_html"]


def test_ok_empty_raw_does_not_leak_gateway_html():
    """票 53 甲案：gateway 的 html 不得进 Web 结果页（RAW 残留后门已砍）。

    旧行为是 raw 为空时保留 gateway 渲染的本地卡片 <p>本地卡片</p>；
    现在 Web 页只认 _render_response_html 自己渲染的空态提示。
    """
    chain = WebChain()
    shell = FakeShell()
    chain._shell = shell
    result = SimpleNamespace(ok=True, raw="", html="<p>本地卡片</p>", error="")
    out = chain._deliver({"result": result})
    assert out["fields_kind"] == "text"
    fed = shell.fed[-1]["fields_html"]
    assert "<p>本地卡片</p>" not in fed, "gateway html 不得泄漏进 Web 页"
    assert "模型未返回内容" in fed, "空态应由 Web 页自己渲染"
