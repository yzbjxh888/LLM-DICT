"""票 37 闸门 D：app.py 变更登记必须账连续、after 等于实际哈希。

票 33 把 app.py 放进 CHANGE_LEDGER 变更登记制；票 35/36 各追加一条。
本票改了三入口与 reload_settings，必须追加 ticket=37，且守卫函数体、
SUBFAIL 文案、主干组 4 个哈希一个字都不许动。
"""
import hashlib
import os
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

ROOT = Path(__file__).resolve().parents[1]

from tests.test_json_boxes_collapse import (  # noqa: E402
    CHANGE_LEDGER, FROZEN_HASHES,
)

T35_AFTER = "f0d60dce605644579211d087677caaf9fe74a9047a7d6b8c1e639cc1aa6c2bb4"
T36_AFTER = "6ffd8cb16b11ef46fcf6df8dbd667e8a315144f3b4c5a2042551b9ec93494407"
T37_AFTER = "5f1e6670774ee0ef43bdd9d65330e354dd7415a04df5938ae438a10f9ff53a07"


def sha(rel):
    return hashlib.sha256((ROOT / rel).read_bytes()).hexdigest()


class TestTicket37Ledger(unittest.TestCase):
    def test_ticket37_entry_exists_with_continuous_chain(self):
        record = CHANGE_LEDGER["src/clipllm02/studio/app.py"]
        changes = record["changes"]
        tickets = [c["ticket"] for c in changes]
        self.assertIn("37", tickets, "app.py 必须保留 ticket=37 登记")
        self.assertEqual(changes[0]["after"], T35_AFTER)
        self.assertEqual(changes[1]["after"], T36_AFTER)
        entry = next(c for c in changes if c["ticket"] == "37")
        self.assertEqual(entry["before"], T36_AFTER, "上一条 after 必须是本条 before")
        self.assertEqual(entry["after"], T37_AFTER, "ticket=37 历史 after 不得被改写")
        self.assertTrue(entry.get("reason"), "ticket=37 必须写明理由")

    def test_ticket37_after_matches_actual_file_hash(self):
        # 票 38 又追加一条：37 的 after 是历史字面值，链尾才等于当前文件。
        changes = CHANGE_LEDGER["src/clipllm02/studio/app.py"]["changes"]
        entry37 = next(c for c in changes if c["ticket"] == "37")
        self.assertEqual(entry37["after"], T37_AFTER)
        self.assertEqual(changes[-1]["after"], sha("src/clipllm02/studio/app.py"),
                         "链尾 after 必须等于改后实算哈希")

    def test_trunk_group_still_frozen(self):
        self.assertEqual(len(FROZEN_HASHES), 4)
        for rel, expected in FROZEN_HASHES.items():
            with self.subTest(path=rel):
                self.assertEqual(sha(rel), expected)

    def test_guard_bodies_and_subfail_text_untouched(self):
        # 绿-at-RED：票 36 的守卫逻辑与文案一个字都不许动。
        src = (ROOT / "tests/test_json_boxes_collapse.py").read_text(
            encoding="utf-8")
        for literal in ("def test_frozen_file_hashes_match_baseline",
                        "def test_mutable_file_hashes_match_change_ledger",
                        'f"冻结文件被改动：{rel}"',
                        'f"账不连续：{rel}#{idx}"',
                        'f"登记哈希与实际不一致：{rel}"'):
            self.assertIn(literal, src, literal)


if __name__ == "__main__":
    unittest.main()
