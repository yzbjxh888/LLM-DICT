"""票 36 闸门 B：app.py CHANGE_LEDGER 追加 ticket=36，账连续，主干 4 个仍锁。"""
import hashlib
import importlib
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GUARD = importlib.import_module("tests.test_json_boxes_collapse")
APP = "src/clipllm02/studio/app.py"
APP_T35_AFTER = "f0d60dce605644579211d087677caaf9fe74a9047a7d6b8c1e639cc1aa6c2bb4"
APP_T36_AFTER = "6ffd8cb16b11ef46fcf6df8dbd667e8a315144f3b4c5a2042551b9ec93494407"
APP_T36_REASON = "单界面显示与 WebShell Esc 分层：只显示 HTML 壳，原生窗口隐藏、复用既有 dismiss 状态机"

TRUNK_LOCKED = {
    "src/clipllm02/studio/json_render.py":
        "3ba3790af1ae6f06b91780e44739acfec6179a984b8c60cf995c435a4cdce59e",
    "src/clipllm02/models.py":
        "f0a839594a5334e9a418666466e318d48ae4a3ede870ee41114c2cb5dba42211",
    "pyproject.toml":
        "bd7f55d3adfc6c123f31e8820c7ecc259b579da16c85b5e16bde3e45385cc196",
    "src/clipllm02/__init__.py":
        "5d34bdd9838a0efbe512ebe4498e28a8f79ccbe811065399e120966d7131e9b4",
}


def sha(rel):
    return hashlib.sha256((ROOT / rel).read_bytes()).hexdigest()


class TestTicket36Ledger(unittest.TestCase):
    def test_app_py_has_ticket36_registration_and_continuous_chain(self):
        frozen = getattr(GUARD, "FROZEN_HASHES", None)
        self.assertIsNotNone(frozen)
        self.assertNotIn(APP, frozen, "app.py 应仍在登记制而非主干组")

        ledger = getattr(GUARD, "CHANGE_LEDGER", None)
        self.assertIsNotNone(ledger)
        self.assertIn(APP, ledger)
        rec = ledger[APP]
        self.assertEqual(rec.get("baseline"),
                         "ab1bbf063e01ead9ace115873098b2f22fc5d908e53499c7a5618e4b3c75ff70")

        chain_head = rec["baseline"]
        for idx, change in enumerate(rec["changes"]):
            self.assertTrue(change.get("ticket"), f"缺票号：#{idx}")
            self.assertTrue(change.get("reason"), f"缺理由：#{idx}")
            self.assertEqual(change.get("before"), chain_head,
                             f"账不连续：#{idx}")
            chain_head = change.get("after")
        self.assertEqual(rec["changes"][1]["after"], APP_T36_AFTER,
                         "票 36 时的链尾是历史字面值，不能被票 37 改写")
        self.assertEqual(chain_head, rec["changes"][-1]["after"],
                         "账连续：链尾须等于最后一条登记")
        self.assertEqual(chain_head, sha(APP),
                         "登记链尾哈希与实际 app.py 不符")

        hits = [c for c in rec["changes"] if c.get("ticket") == "36"]
        self.assertEqual(len(hits), 1, "app.py 缺 ticket=36 登记")
        self.assertEqual(hits[0].get("before"), APP_T35_AFTER,
                         "ticket=36 改前哈希必须等于 ticket=35 改后")
        self.assertEqual(hits[0].get("after"), APP_T36_AFTER,
                         "ticket=36 改后哈希是历史字面值，不受票 37 影响")
        self.assertEqual(hits[0].get("reason"), APP_T36_REASON,
                         "ticket=36 登记理由不符")

    def test_other_four_trunk_files_still_locked(self):
        """green-at-RED：其余主干文件永不刷新。"""
        frozen = getattr(GUARD, "FROZEN_HASHES", None)
        for rel, expected in TRUNK_LOCKED.items():
            with self.subTest(trunk=rel):
                self.assertEqual(frozen.get(rel), expected,
                                 f"冻结文件被改动：{rel}")
                self.assertEqual(sha(rel), expected,
                                 f"冻结文件实际字节变了：{rel}")

    def test_guard_assertion_logic_not_deleted(self):
        """green-at-RED：守卫函数体与 SUBFAIL 文案保留。"""
        src = (ROOT / "tests/test_json_boxes_collapse.py").read_text(
            encoding="utf-8")
        self.assertIn("def test_frozen_file_hashes_match_baseline", src)
        self.assertIn("def test_mutable_file_hashes_match_change_ledger", src)
        self.assertIn('f"冻结文件被改动：{rel}"', src)
        self.assertIn('f"账不连续：{rel}#{idx}"', src)
        self.assertIn('f"登记哈希与实际不一致：{rel}"', src)


if __name__ == "__main__":
    unittest.main()
