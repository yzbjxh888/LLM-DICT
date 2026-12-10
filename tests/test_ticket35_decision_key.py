"""票 35 闸门 D：决策模型 Key 设置页可填可保存，空值回退 AGNES_API_KEY。

用户逐字放行："按票 28 用户已定决定，决策模型 Key 改成用户可填可保存，
反转票据 08 只读守卫、改写那条只读说明，留空回退 AGNES_API_KEY"。
字面值只是测试占位符，不是任何真实 Key；不打印 Key 明文。
"""
import json
import os
import tempfile
import unittest
from unittest.mock import patch

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from PySide6.QtWidgets import QApplication, QDialog, QDialogButtonBox, QLabel  # noqa: E402

_APP = QApplication.instance() or QApplication([])

from clipllm02 import load_defaults  # noqa: E402
from clipllm02.studio import config as config_mod  # noqa: E402
from clipllm02.studio import vision as vision_mod  # noqa: E402
from clipllm02.studio.settings_dialog import SettingsDialog  # noqa: E402

SETTINGS_VALUE = "TICKET35_SETTINGS_VALUE"
ENV_VALUE = "TICKET35_ENV_FALLBACK"


class TestVisionKeySource(unittest.TestCase):
    def test_settings_decision_key_wins_over_env(self):
        settings = load_defaults()
        settings.data.setdefault("decision_model_config", {})[
            "decision_model_key"] = SETTINGS_VALUE
        with patch.object(vision_mod, "agnes_api_key", create=True,
                          return_value=ENV_VALUE):
            profile = vision_mod.vision_profile(settings)
        self.assertEqual(profile["api_key"], SETTINGS_VALUE,
                         "设置页填的决策 Key 必须优先")

    def test_empty_decision_key_falls_back_to_env(self):
        settings = load_defaults()
        settings.data.setdefault("decision_model_config", {})[
            "decision_model_key"] = ""
        with patch.object(vision_mod, "agnes_api_key", create=True,
                          return_value=ENV_VALUE):
            profile = vision_mod.vision_profile(settings)
        self.assertEqual(profile["api_key"], ENV_VALUE,
                         "决策 Key 留空才回退 AGNES_API_KEY")


class TestEditableDecisionKey(unittest.TestCase):
    def setUp(self):
        self._old_xdg = os.environ.get("XDG_CONFIG_HOME")
        self._tmp = tempfile.TemporaryDirectory()
        os.environ["XDG_CONFIG_HOME"] = self._tmp.name
        self.dlg = None

    def tearDown(self):
        if self.dlg is not None:
            self.dlg.close()
        self._tmp.cleanup()
        if self._old_xdg is None:
            os.environ.pop("XDG_CONFIG_HOME", None)
        else:
            os.environ["XDG_CONFIG_HOME"] = self._old_xdg

    def _disk(self):
        path = config_mod.config_path()
        self.assertTrue(path.exists(), f"save_config 未写盘：{path}")
        return json.loads(path.read_text(encoding="utf-8"))

    def test_key_box_is_editable_and_persisted_with_new_hint(self):
        self.dlg = SettingsDialog(load_defaults())
        box = self.dlg._edits["decision_model_key"]
        self.assertFalse(box.isReadOnly(),
                         "票 35 反转票据 08：决策 Key 框必须可填写")
        box.setText(SETTINGS_VALUE)

        hints = [label.text() for label in self.dlg.findChildren(QLabel)]
        self.assertTrue(
            any("AGNES_API_KEY" in t and "留空" in t for t in hints),
            "只读说明必须改写成新优先级说明（填写值优先，留空回退环境变量）")

        ok = self.dlg.findChild(QDialogButtonBox).button(QDialogButtonBox.Ok)
        ok.click()
        self.assertEqual(self.dlg.result(), QDialog.Accepted)
        disk = self._disk()["decision_model_config"]
        self.assertEqual(disk.get("decision_model_key"), SETTINGS_VALUE,
                         "决策 Key 必须随设置保存落盘")


if __name__ == "__main__":
    unittest.main()
