"""回归测试：设置页保存后必须就地重算判定，无需重启软件。

根因：WebShell 的两条保存路径（_on_settings_save / _apply_settings_data）
只更新 chain 自己的 settings/gateway，从未通知 StudioApp.reload_settings，
导致删/加决策类别后已打开标签仍按启动时的旧类别判。

修法：chain 加 on_settings_saved 回调钩子（两条保存路径都触发），StudioApp
在构造 WebChain 后注入 _on_web_settings_saved，复用现成 reload_settings。
"""
import copy
import unittest
from unittest.mock import patch

from clipllm02.settings import load_defaults
from clipllm02.studio.config import settings_from_data


def _settings():
    return settings_from_data(copy.deepcopy(load_defaults().data))


class TestSettingsSavedCallbackHook(unittest.TestCase):
    def test_hook_defaults_to_none(self):
        """旁路探针不注入回调时保持 None，不受影响。"""
        from clipllm02.studio.web.chain import WebChain
        chain = WebChain(settings=_settings())
        self.assertIsNone(chain.on_settings_saved)

    def test_on_settings_save_invokes_callback_with_saved_data(self):
        """普通字段保存（确定）后触发回调，并把新配置 data 传出去。"""
        from clipllm02.studio.web.chain import WebChain
        chain = WebChain(settings=_settings())
        calls = []
        chain.on_settings_saved = lambda data: calls.append(data)
        # 隔离网关重建（测试聚焦回调接线，不造真网关）
        with patch.object(chain, "_rebuild_gateway"):
            chain._on_settings_save()
        self.assertEqual(len(calls), 1, "保存成功后应回调恰好一次")
        self.assertIsInstance(calls[0], dict, "回调参数是 settings.data dict")

    def test_apply_settings_data_invokes_callback(self):
        """决策配置 JSON / 模板 JSON / 重置这条保存路径也触发回调。"""
        from clipllm02.studio.web.chain import WebChain
        chain = WebChain(settings=_settings())
        calls = []
        chain.on_settings_saved = lambda data: calls.append(data)
        with patch.object(chain, "_refresh_settings_page"):
            chain._apply_settings_data({}, "decision_json")
        self.assertEqual(len(calls), 1, "结构化保存后应回调恰好一次")

    def test_callback_not_fired_when_hook_absent(self):
        """没有注入回调时两条保存路径都不得报错（幂等缺省）。"""
        from clipllm02.studio.web.chain import WebChain
        chain = WebChain(settings=_settings())
        with patch.object(chain, "_rebuild_gateway"):
            self.assertIsNotNone(chain._on_settings_save())
        with patch.object(chain, "_refresh_settings_page"):
            self.assertIsNotNone(chain._apply_settings_data({}, "route_json"))


class TestAppWiring(unittest.TestCase):
    def test_app_injects_callback(self):
        """StudioApp 构造后把 _on_web_settings_saved 注入 WebChain。"""
        import inspect
        from clipllm02.studio import app as app_mod
        src = inspect.getsource(app_mod.StudioApp._start) if hasattr(
            app_mod.StudioApp, "_start") else ""
        # 构造入口方法名可能是 _start / __init__ / _build；用全文件源码兜底
        if "on_settings_saved = self._on_web_settings_saved" not in src:
            src = inspect.getsource(app_mod)
        self.assertIn(
            "self.web_chain.on_settings_saved = self._on_web_settings_saved",
            src, "app 必须把保存回调注入 WebChain")

    def test_on_web_settings_saved_delegates_to_reload(self):
        """回调查找工作重载：reload_settings(data) 原样转交。"""
        from clipllm02.studio.app import StudioApp

        class Dummy:
            def __init__(self):
                self.got = None

            def reload_settings(self, data):
                self.got = data

        d = Dummy()
        payload = {"k": "v"}
        # 鸭子类型：只需 reload_settings 方法，用 Dummy 隔离 GUI 依赖
        StudioApp._on_web_settings_saved(d, payload)  # type: ignore[arg-type]
        self.assertEqual(d.got, payload)


if __name__ == "__main__":
    unittest.main()
