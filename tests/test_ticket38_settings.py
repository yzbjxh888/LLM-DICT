"""票 38 闸门②：设置页九页框架 + 全控件回填 + 三动态容器 + 草稿落盘消费。

票 12 定稿口径：九页可见接口照搬（含折叠区）、无入口功能不搬、样式不动。
固定出图模板区保持只读（票 31）。配置写入隔离到 tmp，不碰真实用户配置。
"""
import copy
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

_APP = QApplication.instance() or QApplication([])

from clipllm02.settings import load_defaults  # noqa: E402
from clipllm02.studio.config import settings_from_data  # noqa: E402
from clipllm02.studio.web.host import WebShell  # noqa: E402
from clipllm02.studio.web.chain import WebChain  # noqa: E402


def _sentinel_settings():
    data = copy.deepcopy(load_defaults().data)
    data["decision_model_categories"]["T38哨兵类别"] = "哨兵类别"
    rules = data.setdefault("policy", {}).setdefault("rules", {})
    rules["t38_sentinel_rule"] = {
        "label": "T38哨兵规则", "description": "哨兵拦截", "enabled": True}
    for intent in data.get("intents") or []:
        if intent.get("id") == "en.legacy":
            intent["label"] = "T38哨兵查询方式"
    return settings_from_data(data)


class TestSettingsPayload(unittest.TestCase):
    def test_nine_pages_and_all_controls_filled(self):
        from clipllm02.studio.web.settings_io import build_settings_payload
        payload = build_settings_payload(load_defaults())
        self.assertEqual(len(payload["pages"]), 9, "九页框架")
        self.assertEqual([p["name"] for p in payload["pages"]],
                         ["外观", "拦截", "提示词模板", "查询方式", "其他视角",
                          "搜索", "模型与图片", "知识库", "行为"])
        controls = [c for p in payload["pages"] for c in p["controls"]]
        self.assertEqual(len(controls), 101, "票 12 定稿的 100 项 + 生图模板位")
        for c in controls:
            self.assertIn("value", c, f"控件未回填：{c.get('name')}")
            self.assertIsNotNone(c["value"], f"控件值为空：{c.get('name')}")

    def test_three_containers_generate_real_config_items(self):
        from clipllm02.studio.web.settings_io import build_settings_payload
        payload = build_settings_payload(_sentinel_settings())
        containers = payload["containers"]
        cats = [i["label"] for i in containers["category_cards"]]
        rules = [i["label"] for i in containers["rule_cards"]]
        tree = [i["label"] for i in containers["query_methods"]]
        self.assertIn("T38哨兵类别", cats, "类别卡从配置生成")
        self.assertIn("T38哨兵规则", rules, "拦截规则卡从配置生成")
        self.assertIn("T38哨兵查询方式", tree, "查询方式树从配置生成")

    def test_fixed_render_templates_are_readonly(self):
        from clipllm02.studio.web.settings_io import build_settings_payload
        payload = build_settings_payload(load_defaults())
        for t in payload["fixed_templates"]:
            self.assertFalse(t["editable"], "固定出图模板区只读")
        self.assertEqual(len(payload["fixed_templates"]), 2)


class TestDraftSaveConsume(unittest.TestCase):
    def test_change_to_draft_to_disk_to_reload(self):
        with tempfile.TemporaryDirectory() as d:
            cfg = Path(d) / "settings.json"
            cfg.write_text(json.dumps(load_defaults().data,
                                      ensure_ascii=False), encoding="utf-8")
            from clipllm02.studio import config as cfgmod
            with patch.object(cfgmod, "config_path", return_value=cfg):
                chain = WebChain(settings=settings_from_data(
                    json.loads(cfg.read_text(encoding="utf-8"))),
                    with_shell=True)
                chain.bridge.settingsControlChanged.emit(
                    "外观", "font_spin", "22")
                self.assertEqual(chain.settings_draft[("外观", "font_spin")], "22")
                chain.bridge.settingsSaveRequested.emit()
                saved = json.loads(cfg.read_text(encoding="utf-8"))
                self.assertEqual(saved["desktop_font_size"], 22,
                                 "草稿必须落盘为真实配置键")
                self.assertEqual(chain.settings.get("desktop_font_size"), 22,
                                 "落盘后运行期必须消费新值")

    def test_validation_error_carries_target_page(self):
        with tempfile.TemporaryDirectory() as d:
            cfg = Path(d) / "settings.json"
            cfg.write_text(json.dumps(load_defaults().data,
                                      ensure_ascii=False), encoding="utf-8")
            from clipllm02.studio import config as cfgmod
            with patch.object(cfgmod, "config_path", return_value=cfg):
                chain = WebChain(settings=settings_from_data(
                    json.loads(cfg.read_text(encoding="utf-8"))),
                    with_shell=True)
                chain.bridge.settingsControlChanged.emit(
                    "外观", "font_spin", "999")
                chain.bridge.settingsSaveRequested.emit()
                err = chain.settings_error
                self.assertIsNotNone(err, "越界值必须被拦下")
                self.assertEqual(err["page"], "外观", "错误必须带跳转页")
                saved = json.loads(cfg.read_text(encoding="utf-8"))
                self.assertEqual(saved["desktop_font_size"], 14,
                                 "校验失败不得落盘")


class TestSettingsDom(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.shell = WebShell()
        cls.shell.resize(900, 700)
        cls.shell.show()
        _APP.processEvents()

    @classmethod
    def tearDownClass(cls):
        cls.shell.hide()
        _APP.processEvents()

    def _dom(self):
        from clipllm02.studio.web.settings_io import build_settings_payload
        self.shell.set_page("settings")
        self.shell.feed(build_settings_payload(load_defaults()))
        loop = QEventLoop()
        QTimer.singleShot(80, loop.quit)
        loop.exec()
        raw = self.shell.js("JSON.stringify((function(){return {"
                            "pages:document.querySelectorAll('.settings-page').length,"
                            "controls:document.querySelectorAll('[data-name]').length,"
                            "filled:Array.from(document.querySelectorAll('[data-name]'))"
                            ".filter(function(e){return e.dataset.filled==='1';}).length,"
                            "cats:document.querySelectorAll('#category-cards .card').length,"
                            "rules:document.querySelectorAll('#rule-cards .card').length,"
                            "tree:document.querySelectorAll('#query-tree .tree-item').length,"
                            "fixedEditable:document.getElementById('fixed-render-templates')"
                            ".dataset.editable||'0'"
                            "};})())")
        return json.loads(raw)

    def test_settings_page_shows_nine_pages_and_three_containers(self):
        dom = self._dom()
        self.assertEqual(dom["pages"], 9)
        self.assertEqual(dom["controls"], 101)
        self.assertEqual(dom["filled"], 101, "所有控件必须回填")
        self.assertGreater(dom["cats"], 0)
        self.assertGreater(dom["rules"], 0)
        self.assertGreater(dom["tree"], 0)
        self.assertEqual(dom["fixedEditable"], "0")


if __name__ == "__main__":
    unittest.main()
