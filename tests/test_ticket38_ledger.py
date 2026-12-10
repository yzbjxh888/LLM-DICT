"""票 38 闸门：app.py 变更登记 ticket=38 账连续、主干 4 个仍锁基准。"""
import hashlib
import os
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from tests.test_json_boxes_collapse import CHANGE_LEDGER, FROZEN_HASHES  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
T37_AFTER = "5f1e6670774ee0ef43bdd9d65330e354dd7415a04df5938ae438a10f9ff53a07"
T38_AFTER = "45a3d8d5ed87ddd29b140655aa3566014e23b239f6e3fc194026d7484f6772c1"


def sha(rel):
    return hashlib.sha256((ROOT / rel).read_bytes()).hexdigest()


class TestTicket38Ledger(unittest.TestCase):
    def test_ticket38_entry_closes_chain(self):
        changes = CHANGE_LEDGER["src/clipllm02/studio/app.py"]["changes"]
        entry = next((c for c in changes if c["ticket"] == "38"), None)
        self.assertIsNotNone(entry, "app.py 必须追加 ticket=38 登记")
        self.assertEqual(entry["before"], T37_AFTER, "上一条 after 必须是本条 before")
        self.assertTrue(entry.get("reason"), "ticket=38 必须写明理由")
        # 票 40 及后续修复继续追加登记，票 38 不再必须是链尾；
        # 只需保证它在链中、与票 37 首尾相接，且当前链尾等于实算哈希。
        self.assertEqual(changes[-1]["after"], sha("src/clipllm02/studio/app.py"),
                         "链尾 after 必须等于当前文件哈希")
        self.assertEqual(entry["after"], T38_AFTER, "ticket=38 历史 after 不得被改写")

    def test_trunk_still_four_frozen_files(self):
        self.assertEqual(len(FROZEN_HASHES), 4)
        for rel, expected in FROZEN_HASHES.items():
            with self.subTest(path=rel):
                self.assertEqual(sha(rel), expected)


if __name__ == "__main__":
    unittest.main()
