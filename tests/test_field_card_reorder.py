"""Ticket 08 RED gates: field card reorder via up/down buttons.

No frozen code changes: gates assert route_template_json's editor order,
compose_prompt's guidance order, and render_json_result's title order all
follow the reordered `fields`.

票 32: fields 是 FieldDescriptor 对象列表；凡是旧代码把 fields 当字符串
序列用的地方（index/in/相等/回显），统一用 field_names 取 name 列表。
"""

import copy
import json
import os
import tempfile
import unittest

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from PySide6.QtWidgets import (  # noqa: E402
    QApplication, QDialog, QDialogButtonBox, QLabel, QPlainTextEdit,
    QPushButton, QWidget,
)

from clipllm02 import Settings, load_defaults  # noqa: E402
from clipllm02.field_descriptor import field_names  # noqa: E402  票32
from clipllm02.prompts import compose_prompt  # noqa: E402
from clipllm02.studio.config import config_path  # noqa: E402
from clipllm02.studio.json_render import (  # noqa: E402
    render_json_result, section_label_map,
)
from clipllm02.studio.settings_dialog import SettingsDialog  # noqa: E402


ROUTE = "中文词语"
TARGET = "definition"


def setUpModule():
    global _APP
    _APP = QApplication.instance() or QApplication([])


class TestFieldCardReorder(unittest.TestCase):
    def setUp(self):
        self._old_config_home = os.environ.get("XDG_CONFIG_HOME")
        self._tmp = tempfile.TemporaryDirectory()
        os.environ["XDG_CONFIG_HOME"] = self._tmp.name
        self.dlg = SettingsDialog(load_defaults())
        idx = self.dlg.route_combo.findData(ROUTE)
        self.assertGreaterEqual(idx, 0)
        self.dlg.route_combo.setCurrentIndex(idx)
        self.snapshot = copy.deepcopy(self.dlg.data)

    def tearDown(self):
        self.dlg.close()
        self._tmp.cleanup()
        if self._old_config_home is None:
            os.environ.pop("XDG_CONFIG_HOME", None)
        else:
            os.environ["XDG_CONFIG_HOME"] = self._old_config_home

    def _cards(self):
        return self.dlg.findChildren(QWidget, "fieldCard")

    def _card_for(self, fid):
        matches = [card for card in self._cards()
                   if card.property("fieldId") == fid]
        self.assertTrue(matches, f"no field card for {fid}")
        return matches[0]

    def _button(self, fid, name):
        button = self._card_for(fid).findChild(QPushButton, name)
        self.assertIsNotNone(button, f"no {name} on field card {fid}")
        return button

    def _move_up(self, fid=TARGET):
        self._button(fid, "fieldCardUp").click()

    def _move_down(self, fid=TARGET):
        self._button(fid, "fieldCardDown").click()

    def _descriptors(self):
        # 票32: 原始 FieldDescriptor 列表，供内容/回写断言使用
        return self.dlg.data["routes"][ROUTE]["fields"]

    def _fields(self):
        # 票32: 旧代码把 fields 当字符串序列；字段身份统一取 descriptor name
        return list(field_names(self._descriptors()))

    def _guidance_ids(self):
        from tests._prompt_authority import project_route_fields_to_variant
        project_route_fields_to_variant(self.dlg.data, ROUTE, "zh.legacy")
        settings = Settings(self.dlg.data)
        intent = next(i for i in settings.intents if i.id == "zh.legacy")
        prompt = compose_prompt(intent, settings).prompt
        marker = "【字段写作要求（按此顺序）】\n"
        self.assertIn(marker, prompt)
        lines = prompt.split(marker, 1)[1].splitlines()
        # 票32: 写作要求行仍是 name：要求；成员判断改用 descriptor name 列表
        fields = self._fields()
        return [line.split("：", 1)[0] for line in lines
                if "：" in line and line.split("：", 1)[0] in fields]

    def test_every_card_has_up_down_with_boundary_disabled(self):
        cards = self._cards()
        self.assertEqual(len(cards), 10)
        for card in cards:
            for name, label in (("fieldCardUp", "上移"),
                                ("fieldCardDown", "下移")):
                button = card.findChild(QPushButton, name)
                self.assertIsNotNone(button, f"card missing {name}")
                self.assertEqual(button.text(), label)
        self.assertFalse(cards[0].findChild(QPushButton, "fieldCardUp").isEnabled())
        self.assertFalse(cards[-1].findChild(QPushButton, "fieldCardDown").isEnabled())
        self.assertTrue(cards[1].findChild(QPushButton, "fieldCardUp").isEnabled())
        self.assertTrue(cards[1].findChild(QPushButton, "fieldCardDown").isEnabled())

    def test_move_up_swaps_fields_and_card_order(self):
        # 票32: before/index 基于 descriptor name 列表求下标
        before = self._fields()
        index = before.index(TARGET)
        self._move_up()
        after = self._fields()
        # 票32: 上移后前一位是 TARGET，原前一位后移（相邻交换）
        self.assertEqual(after[index - 1], TARGET)
        self.assertEqual(after[index], before[index - 1])
        # 票32: 卡片 fieldId 顺序仍等于 name 顺序
        self.assertEqual(
            [card.property("fieldId") for card in self._cards()], after)
        pack = self.dlg.data["routes"][ROUTE]
        # 票32: sections 键顺序跟随 descriptor name 顺序
        self.assertEqual(list(pack["sections"]), after)

    def test_move_down_swaps_fields_and_card_order(self):
        # 票32: before/index 基于 descriptor name 列表求下标
        before = self._fields()
        index = before.index(TARGET)
        self._move_down()
        after = self._fields()
        # 票32: 下移后后一位是 TARGET，原后一位前移（相邻交换）
        self.assertEqual(after[index + 1], TARGET)
        self.assertEqual(after[index], before[index + 1])
        # 票32: 卡片 fieldId 顺序仍等于 name 顺序
        self.assertEqual(
            [card.property("fieldId") for card in self._cards()], after)

    def test_boundary_buttons_are_noops(self):
        # 票32: 快照整个 descriptor 列表，越界点击后逐条比对（含 display_instruction）
        before = copy.deepcopy(self._descriptors())
        names = list(field_names(before))
        self._button(names[0], "fieldCardUp").click()
        self._button(names[-1], "fieldCardDown").click()
        self.assertEqual(self._descriptors(), before)

    def test_editor_json_shows_sections_in_new_field_order(self):
        self._move_up()
        editor = self.dlg.findChild(QPlainTextEdit, "routePromptEditor")
        if editor is None:
            editor = self.dlg.route_prompt
        pack = json.loads(editor.toPlainText())
        # 票32: sections 键顺序按 descriptor name 跟随
        self.assertEqual(list(pack["sections"]), self._fields())
        # 票32: 编辑器 fields 列表的 name 顺序 = 内存重排顺序
        self.assertEqual(list(field_names(pack["fields"])), self._fields())
        # 票32: descriptor 本体（type/display_instruction）原样回显
        self.assertEqual(pack["fields"], self._descriptors())

    def test_composed_guidance_order_follows_fields(self):
        self._move_up()
        # 票32: 期望序列由 descriptor name 生成，仍排除 title
        expected = [fid for fid in self._fields() if fid != "title"]
        self.assertEqual(self._guidance_ids(), expected)

    def test_result_page_title_order_follows_fields(self):
        self._move_up()
        # 票32: 取 descriptor name，仍排除 title
        fields = [fid for fid in self._fields() if fid != "title"]
        pack = self.dlg.data["routes"][ROUTE]
        for i, fid in enumerate(fields[:3]):
            pack["sections"][fid] = f"【顺序标记{i}】说明{i}。"
        labels = section_label_map(pack["sections"])
        response = json.dumps(
            {"title": "查询主体", **{fid: f"内容-{fid}" for fid in fields[:3]}},
            ensure_ascii=False)
        html = render_json_result(response, section_labels=labels)
        positions = [html.find(f"顺序标记{i}") for i in range(3)]
        self.assertTrue(all(p >= 0 for p in positions), positions)
        self.assertEqual(positions, sorted(positions))

    def test_reorder_does_not_write_disk_until_global_ok(self):
        before = copy.deepcopy(self._descriptors())
        self._move_up()
        self.assertFalse(config_path().exists())
        buttons = self.dlg.findChild(QDialogButtonBox)
        buttons.button(QDialogButtonBox.Ok).click()
        disk = json.loads(config_path().read_text(encoding="utf-8"))
        # 票32: 落盘 descriptor 列表与内存重排结果逐条一致
        self.assertEqual(disk["routes"][ROUTE]["fields"], self._descriptors())
        # 票32: 落盘 name 顺序已区别于重排前
        self.assertNotEqual(
            field_names(disk["routes"][ROUTE]["fields"]), field_names(before))
