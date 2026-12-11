"""决策模型 Key/端点只走设置页手填配置；不读环境变量、不回退硬编码端点。

铁律（2026-12-11 张哥）：这是给用户用的软件，Key 和端点一律只认用户手动
填写的值；严禁检查环境变量、严禁读取任何内置/别人的 apikey。
"""
import json
import os
import unittest
from unittest.mock import patch

from clipllm02 import load_defaults
from clipllm02.desktop import gateway as gmod
AGNES_API_KEY = "AGNES_API_KEY"

ENV_KEY = "MUST_NOT_BE_READ_FROM_ENV"
FILLED_KEY = "USER_FILLED_KEY_LITERAL"
FILLED_URL = "https://user-filled.example.invalid/v1/systemone"
CATEGORIES = {"英语单词": "英语单词", "通用解析": "兜底"}


class _Reply:
    def __init__(self, data):
        self._body = json.dumps(data, ensure_ascii=False).encode("utf-8")
    def __enter__(self): return self
    def __exit__(self, *exc): return False
    def read(self): return self._body


def _reply():
    return _Reply({"answers": {"category": {"choice": "英语单词"}}})


def _filled_settings():
    s = load_defaults()
    sec = s.data.setdefault("decision_model_config", {})
    sec["main_model_api_url"] = FILLED_URL
    sec["main_model_name"] = "agnes-sys1-1.0"
    sec["main_model_key"] = FILLED_KEY
    return s


class TestDecisionKeyManualOnly(unittest.TestCase):
    def test_filled_key_and_url_are_used_env_ignored(self):
        s = _filled_settings()
        with patch.dict(os.environ, {AGNES_API_KEY: ENV_KEY}), \
                patch.object(gmod.urllib.request, "urlopen",
                             return_value=_reply()) as up:
            out = gmod.request_route(s, state="NaCl",
                                     route_registry=s.route_registry())
        up.assert_called_once()
        req = up.call_args.args[0]
        self.assertEqual(req.full_url, FILLED_URL)
        self.assertEqual(req.get_header("Authorization"), f"Bearer {FILLED_KEY}")
        self.assertEqual(json.loads(out)["selected_route_id"], "英语单词")

    def test_missing_filled_key_makes_no_request_even_if_env_has_key(self):
        s = _filled_settings()
        s.data["decision_model_config"]["main_model_key"] = ""
        with patch.dict(os.environ, {AGNES_API_KEY: ENV_KEY}), \
                patch.object(gmod.urllib.request, "urlopen") as up:
            out = gmod.request_route(s, state="NaCl",
                                     route_registry=s.route_registry())
        up.assert_not_called()
        self.assertEqual(out, "")

    def test_missing_filled_url_makes_no_request(self):
        s = _filled_settings()
        s.data["decision_model_config"]["main_model_api_url"] = ""
        with patch.object(gmod.urllib.request, "urlopen") as up:
            out = gmod.request_route(s, state="NaCl",
                                     route_registry=s.route_registry())
        up.assert_not_called()
        self.assertEqual(out, "")

    def test_no_hardcoded_endpoint_fallback(self):
        s = _filled_settings()
        s.data["decision_model_config"]["main_model_api_url"] = ""
        with patch.object(gmod.urllib.request, "urlopen") as up:
            gmod.request_route(s, state="NaCl",
                               route_registry=s.route_registry())
        for call in up.call_args_list:
            self.assertNotIn("apihub", str(call))

    def test_config_value_not_mutated(self):
        s = _filled_settings()
        with patch.object(gmod.urllib.request, "urlopen",
                          return_value=_reply()):
            gmod.request_route(s, state="NaCl",
                               route_registry=s.route_registry())
        self.assertEqual(s.decision_model_config["main_model_key"], FILLED_KEY)


if __name__ == "__main__":
    unittest.main()
