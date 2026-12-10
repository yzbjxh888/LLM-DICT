"""网关结构化输出与服务商错误正文：RED 先于实现。

证据来自 ChatGPT 审读指出的两点：gateway.py 不发送 response_format、
返回后不按字段 schema 校验；HTTPError 只报状态码，丢掉服务商错误正文。
这里只测网关边界，不依赖网络、不读真实配置。
"""
from __future__ import annotations

import io
import json
import unittest
import urllib.error
from unittest.mock import patch

from clipllm02.desktop.gateway import Gateway, GatewayConfig
from clipllm02.desktop import gateway as gmod

SCHEMA = {
    "type": "object",
    "properties": {"title": {"type": "string"}},
    "required": ["title"],
}


class _Resp:
    def __init__(self, payload):
        self._payload = payload

    def read(self):
        return json.dumps(self._payload, ensure_ascii=False).encode("utf-8")

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def _client():
    return Gateway(GatewayConfig(api_url="http://x/v1/chat/completions",
                                 api_key="k", model="m"))


class TestProviderErrorBody(unittest.TestCase):
    def test_http_error_shows_provider_message(self):
        def urlopen(request, timeout=0):
            raise urllib.error.HTTPError(
                request.full_url, 429, "Too Many Requests", {},
                io.BytesIO(b'{"error":{"message":"quota exceeded",'
                           b'"type":"rate_limit_error"}}'))
        with patch.object(gmod.urllib.request, "urlopen", urlopen):
            result = _client().explain("sys", "hello")
        self.assertFalse(result.ok)
        self.assertIn("HTTP 429", result.error)
        self.assertIn("quota exceeded", result.error)

    def test_http_error_with_empty_body_still_reports_status(self):
        def urlopen(request, timeout=0):
            raise urllib.error.HTTPError(request.full_url, 500, "boom", {},
                                         io.BytesIO(b""))
        with patch.object(gmod.urllib.request, "urlopen", urlopen):
            result = _client().explain("sys", "hello")
        self.assertFalse(result.ok)
        self.assertIn("HTTP 500", result.error)


class TestSchemaContract(unittest.TestCase):
    def test_schema_is_sent_as_response_format(self):
        bodies = []

        def urlopen(request, timeout=0):
            bodies.append(json.loads(request.data.decode("utf-8")))
            return _Resp({"choices": [{"message": {"content": '{"title":"好"}'}}]})
        with patch.object(gmod.urllib.request, "urlopen", urlopen):
            result = _client().explain("sys", "hello", json_schema=SCHEMA)
        self.assertTrue(result.ok, result.error)
        fmt = bodies[0].get("response_format") or {}
        self.assertEqual(fmt.get("type"), "json_schema")
        self.assertEqual(fmt["json_schema"]["schema"], SCHEMA)

    def test_missing_required_field_is_reported_not_rendered(self):
        def urlopen(request, timeout=0):
            return _Resp({"choices": [{"message": {"content": '{"oops":1}'}}]})
        with patch.object(gmod.urllib.request, "urlopen", urlopen):
            result = _client().explain("sys", "hello", json_schema=SCHEMA)
        self.assertFalse(result.ok)
        self.assertIn("缺必填 title", result.error)
        self.assertIn('{"oops":1}', result.error)

    def test_unsupported_response_format_is_retried_once_without_it(self):
        bodies = []

        def urlopen(request, timeout=0):
            bodies.append(json.loads(request.data.decode("utf-8")))
            if len(bodies) == 1:
                raise urllib.error.HTTPError(
                    request.full_url, 400, "Bad Request", {},
                    io.BytesIO(b'{"error":{"message":"Unsupported response_format"}}'))
            return _Resp({"choices": [{"message": {"content": '{"title":"好"}'}}]})
        with patch.object(gmod.urllib.request, "urlopen", urlopen):
            result = _client().explain("sys", "hello", json_schema=SCHEMA)
        self.assertTrue(result.ok, result.error)
        self.assertEqual(len(bodies), 2)
        self.assertIn("response_format", bodies[0])
        self.assertNotIn("response_format", bodies[1])


if __name__ == "__main__":
    unittest.main()
