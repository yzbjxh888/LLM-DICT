"""回归测试：其他视角两条接线。

A) 初判页 menu.others 的 fallback id 必须带 view. 前缀，点击才能路由到 view 意图。
B) 设置页 getSettingItem('view', id) 必须返回完整条目，供 JS 回填编辑表单。
"""
import copy
import unittest

from clipllm02.settings import load_defaults
from clipllm02.studio.config import settings_from_data


class TestOtherViewIds(unittest.TestCase):
    def test_fallback_others_ids_carry_view_prefix(self):
        """无 menu（factory 路径）时，others 的 id 必须是 view.<vid>，不是裸 vid。"""
        from clipllm02.studio.web.chain import build_detect_payload
        data = copy.deepcopy(load_defaults().data)
        settings = settings_from_data(data)
        payload = build_detect_payload("测试查询", settings=settings)
        others = (payload.get("menu") or {}).get("others") or []
        self.assertTrue(others, "应有用 other_views 填充的 others")
        for item in others:
            self.assertTrue(
                str(item.get("id", "")).startswith("view."),
                f"fallback others id 必须带 view. 前缀，实际：{item.get('id')}")

    def test_fallback_id_resolves_to_real_view_intent(self):
        """补前缀后的 id 必须能被 settings.intent() 解析为真实 view 意图。"""
        from clipllm02.studio.web.chain import build_detect_payload, WebChain
        data = copy.deepcopy(load_defaults().data)
        settings = settings_from_data(data)
        payload = build_detect_payload("测试查询", settings=settings)
        others = (payload.get("menu") or {}).get("others") or []
        chain = WebChain(settings=settings)
        chain.last_content = "测试查询内容"
        for item in others:
            iid = item["id"]
            self.assertIsNotNone(settings.intent(iid),
                                 f"{iid} 必须能被 settings.intent 解析")
            rec = chain.submit_intent(iid)
            self.assertNotEqual(rec.get("path"), "error",
                                f"{iid} 不应落到未知意图错误：{rec.get('error')}")


class TestGetSettingItemView(unittest.TestCase):
    def _bridge(self, settings):
        from clipllm02.studio.web.bridge import PageBridge
        b = PageBridge()
        b.settings_provider = lambda: settings  # type: ignore[assignment]
        return b

    def test_get_setting_item_returns_view_fields(self):
        """getSettingItem('view', id) 必须返回 label/hint/prompt，供表单回填。"""
        settings = settings_from_data(load_defaults().data)
        b = self._bridge(settings)
        raw = b.getSettingItem("view", "origin")
        import json
        item = json.loads(raw)
        self.assertEqual(item.get("id"), "origin")
        self.assertTrue(item.get("label"), "view 条目应带 label")
        self.assertIn("hint", item)
        self.assertIn("prompt", item)

    def test_get_setting_item_view_unknown_returns_empty(self):
        settings = settings_from_data(load_defaults().data)
        b = self._bridge(settings)
        import json
        self.assertEqual(json.loads(b.getSettingItem("view", "不存在")), {})


if __name__ == "__main__":
    unittest.main()
