"""票 35 闸门 A：app.py 迁出主干组、settings_dialog.py 追加 ticket=35 变更登记。

期望值全部手抄自票 35 / 票 33 基准与票 34 final，不从被测守卫自身计算。
守卫函数体必须原样保留（不删门）；其余 4 个主干文件仍锁基准哈希。
"""
import hashlib
import importlib
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GUARD = importlib.import_module("tests.test_json_boxes_collapse")

APP_REL = "src/clipllm02/studio/app.py"
SD_REL = "src/clipllm02/studio/settings_dialog.py"
APP_BASELINE = "ab1bbf063e01ead9ace115873098b2f22fc5d908e53499c7a5618e4b3c75ff70"
APP_T35_AFTER = "f0d60dce605644579211d087677caaf9fe74a9047a7d6b8c1e639cc1aa6c2bb4"
APP_REASON = "真机入口接线：StudioApp 创建 WebShell 并转发剪贴板事件到 HTML 页面"
SD_POST32 = "060366538a6413481af51b095b5b804d17f6e8986eaa74448c26f25fe45cc61c"
SD_T35_AFTER = "b6ba09732dfe2773f45c31ce6ae76bf25529dd27c7f4ead93b66a63b5d38d739"
SD_REASON = (
    "决策模型 Key 改为设置页可填可保存，留空回退 AGNES_API_KEY；"
    "反转票据 08 只读守卫"
)

# 票 33 主干组去掉 app.py 后仍锁死的 4 个文件，哈希逐字抄自票 33 基准。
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


def sha(rel: str) -> str:
    return hashlib.sha256((ROOT / rel).read_bytes()).hexdigest()


class TestTicket35Ledger(unittest.TestCase):
    def test_app_py_moved_from_trunk_to_change_ledger(self):
        frozen = getattr(GUARD, "FROZEN_HASHES", None)
        self.assertIsNotNone(frozen, "缺少冻结守卫：FROZEN_HASHES")
        self.assertNotIn(APP_REL, frozen, "app.py 仍锁在主干组，票 35 无法接线")
        for rel in TRUNK_LOCKED:
            self.assertNotIn(rel, GUARD.CHANGE_LEDGER,
                             "锁死文件不得混入变更登记")

        ledger = getattr(GUARD, "CHANGE_LEDGER", None)
        self.assertIsNotNone(ledger, "缺少变更登记表：CHANGE_LEDGER")
        self.assertIn(APP_REL, ledger, "app.py 未进入变更登记制")
        record = ledger[APP_REL]
        self.assertEqual(record.get("baseline"), APP_BASELINE,
                         "app.py 登记基准锚点不符")

        chain_head = record["baseline"]
        for idx, change in enumerate(record["changes"]):
            self.assertTrue(change.get("ticket"), f"缺票号：{APP_REL}#{idx}")
            self.assertTrue(change.get("reason"), f"缺理由：{APP_REL}#{idx}")
            self.assertEqual(change.get("before"), chain_head,
                             f"账不连续：{APP_REL}#{idx}")
            chain_head = change.get("after")
        self.assertEqual(chain_head, record["changes"][-1]["after"],
                         "账连续：链尾须等于最后一条登记")
        self.assertEqual(record["changes"][-1]["after"], sha(APP_REL),
                         "app.py 登记链尾哈希与实际文件不符")

        hits = [c for c in record["changes"] if c.get("ticket") == "35"]
        self.assertEqual(len(hits), 1, "app.py 缺 ticket=35 登记")
        self.assertEqual(hits[0].get("reason"), APP_REASON,
                         "app.py ticket=35 登记理由不符")
        self.assertEqual(hits[0].get("before"), APP_BASELINE,
                         "app.py ticket=35 改前哈希不符")
        self.assertEqual(hits[0].get("after"), APP_T35_AFTER,
                         "app.py ticket=35 历史改后哈希不符")
        # 票 36 起 app.py 账继续往后记；链尾仍须等于当前文件（上面已断言）。

    def test_settings_dialog_has_ticket35_registration(self):
        ledger = getattr(GUARD, "CHANGE_LEDGER", None)
        self.assertIsNotNone(ledger)
        self.assertIn(SD_REL, ledger)
        record = ledger[SD_REL]
        chain_head = record["baseline"]
        for idx, change in enumerate(record["changes"]):
            self.assertEqual(change.get("before"), chain_head,
                             f"账不连续：{SD_REL}#{idx}")
            chain_head = change.get("after")
        self.assertEqual(chain_head, sha(SD_REL),
                         "settings_dialog.py 登记链尾与实际不符")

        hits = [c for c in record["changes"] if c.get("ticket") == "35"]
        self.assertEqual(len(hits), 1,
                         "settings_dialog.py 缺 ticket=35 变更登记")
        self.assertEqual(hits[0].get("before"), SD_POST32,
                         "settings_dialog.py ticket=35 改前哈希应为票 32 链尾")
        self.assertEqual(hits[0].get("reason"), SD_REASON,
                         "settings_dialog.py ticket=35 登记理由不符")
        self.assertEqual(hits[0].get("after"), SD_T35_AFTER,
                         "settings_dialog.py ticket=35 改后哈希不符")

    def test_other_four_trunk_files_stay_locked(self):
        """green-at-RED 回归门：其余主干文件永不刷新。"""
        frozen = getattr(GUARD, "FROZEN_HASHES", None)
        for rel, expected in TRUNK_LOCKED.items():
            with self.subTest(trunk=rel):
                self.assertEqual(frozen.get(rel), expected,
                                 f"冻结文件被改动：{rel}")
                self.assertEqual(sha(rel), expected,
                                 f"冻结文件实际字节变了：{rel}")

    def test_guard_assertion_logic_not_deleted(self):
        """green-at-RED 回归门：守卫函数体与报错文案保留。"""
        src = (ROOT / "tests/test_json_boxes_collapse.py").read_text(
            encoding="utf-8")
        self.assertIn("def test_frozen_file_hashes_match_baseline", src)
        self.assertIn("def test_mutable_file_hashes_match_change_ledger", src)
        self.assertIn('f"冻结文件被改动：{rel}"', src)
        self.assertIn('f"账不连续：{rel}#{idx}"', src)
        self.assertIn('f"登记哈希与实际不一致：{rel}"', src)


if __name__ == "__main__":
    unittest.main()
