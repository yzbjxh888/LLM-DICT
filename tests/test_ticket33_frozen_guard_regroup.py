"""Ticket 33 gate: frozen guard split into a locked trunk and a registered-mutable group.

All expected literals are hand-derived from ticket 33 (trunk baseline), the
pre-ticket-32 backup FROZEN_HASHES (mutable anchor), and ticket 32 verification
(post-32 values + reason). Nothing is computed from the guard under test.
"""
import hashlib
import importlib
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GUARD = importlib.import_module("tests.test_json_boxes_collapse")

# ① 纯主干组 4 个：锁死等于基准哈希，永不刷新（票 33；票 35 迁出 app.py）。
TRUNK_BASELINE = {
    "src/clipllm02/studio/json_render.py":
        "3ba3790af1ae6f06b91780e44739acfec6179a984b8c60cf995c435a4cdce59e",
    "src/clipllm02/models.py":
        "f0a839594a5334e9a418666466e318d48ae4a3ede870ee41114c2cb5dba42211",
    "pyproject.toml":
        "bd7f55d3adfc6c123f31e8820c7ecc259b579da16c85b5e16bde3e45385cc196",
    "src/clipllm02/__init__.py":
        "5d34bdd9838a0efbe512ebe4498e28a8f79ccbe811065399e120966d7131e9b4",
}

# ②③ 设计内可变组 4 个：票 32 前的基准锚点与票 32 后的现值。
# 票 35 新增 app.py（基准 = 票 33 主干哈希），settings_dialog.py 增一笔 ticket=35。
MUTABLE_ANCHOR = {
    "src/clipllm02/studio/app.py":
        "ab1bbf063e01ead9ace115873098b2f22fc5d908e53499c7a5618e4b3c75ff70",
    "src/clipllm02/prompts.py":
        "f1acfa7503c56464df2897c54f260f5b8fe23569ea0a99a68dc395d767c598cb",
    "src/clipllm02/studio/settings_dialog.py":
        "a439b877bde8d8bf4075cca99463268cda34db26ad45fd37e12aa400ae2e28f2",
    "src/clipllm02/settings.py":
        "86efc3d5a96c88bed5bf429b04d329cdf5990932bbccce68e0fb5abed6e45b4d",
}
MUTABLE_POST32 = {
    "src/clipllm02/prompts.py":
        "d5d9d2be4ee2bcbd430405338451775f43669e8a5cb0fe13e919a92329c08320",
    "src/clipllm02/studio/settings_dialog.py":
        "060366538a6413481af51b095b5b804d17f6e8986eaa74448c26f25fe45cc61c",
    "src/clipllm02/settings.py":
        "564cc3948c17144581d9a5aa4070fc6ea536d0a10780fa1581f1a70e72dd3824",
}
TICKET32_REASON = (
    "通用 JSON 请求模板落地：字段从字符串数组改为字段描述对象，"
    "设置页字段卡必须继续可用"
)
APP_T35_AFTER = "f0d60dce605644579211d087677caaf9fe74a9047a7d6b8c1e639cc1aa6c2bb4"
SD_T35_AFTER = "b6ba09732dfe2773f45c31ce6ae76bf25529dd27c7f4ead93b66a63b5d38d739"


class TestFrozenGuardRegroup(unittest.TestCase):
    def test_guard_groups_and_ticket32_registration(self):
        """一条分组断言：主干锁基准 / 可变组有登记且哈希一致 / 票 32 可查。"""
        frozen = getattr(GUARD, "FROZEN_HASHES", None)
        self.assertIsNotNone(frozen, "缺少冻结守卫：FROZEN_HASHES")

        # ① 纯主干组恰好 5 个、锁死等于基准。
        self.assertEqual(set(frozen), set(TRUNK_BASELINE),
                         "主干组文件集合不符（多出可变组或漏掉主干文件）")
        for rel, expected in TRUNK_BASELINE.items():
            with self.subTest(trunk=rel):
                self.assertEqual(frozen.get(rel), expected,
                                 f"主干组基准哈希被刷新：{rel}")

        # ② 设计内可变组恰好 3 个、都有登记，账连续且登记哈希与实际一致。
        ledger = getattr(GUARD, "CHANGE_LEDGER", None)
        self.assertIsNotNone(ledger, "缺少变更登记表：CHANGE_LEDGER")
        self.assertEqual(set(ledger), set(MUTABLE_ANCHOR),
                         "可变组文件集合不符")
        for rel in MUTABLE_ANCHOR:
            with self.subTest(mutable=rel):
                record = ledger[rel]
                self.assertEqual(record.get("baseline"), MUTABLE_ANCHOR[rel],
                                 f"可变组基准锚点不符：{rel}")
                changes = record.get("changes") or []
                self.assertTrue(changes, f"可变组无变更登记：{rel}")
                chain_head = record["baseline"]
                for idx, change in enumerate(changes):
                    self.assertTrue(change.get("ticket"),
                                    f"变更登记缺票号/ADR：{rel}#{idx}")
                    self.assertTrue(change.get("reason"),
                                    f"变更登记缺理由：{rel}#{idx}")
                    self.assertEqual(change.get("before"), chain_head,
                                     f"账不连续：{rel}#{idx}")
                    chain_head = change.get("after")
                    self.assertTrue(chain_head,
                                    f"变更登记缺改后哈希：{rel}#{idx}")
                actual = hashlib.sha256((ROOT / rel).read_bytes()).hexdigest()
                self.assertEqual(chain_head, actual,
                                 f"登记哈希与实际不一致：{rel}")

        # ③ 票 32 那条登记能查到（原 3 个可变文件）：票号、理由、前后哈希完整可读。
        for rel in MUTABLE_POST32:
            with self.subTest(ticket32=rel):
                hits = [c for c in ledger[rel]["changes"]
                        if c.get("ticket") == "32"]
                self.assertEqual(len(hits), 1, f"查不到票 32 登记：{rel}")
                self.assertEqual(hits[0].get("reason"), TICKET32_REASON,
                                 f"票 32 登记理由不符：{rel}")
                self.assertEqual(hits[0].get("before"), MUTABLE_ANCHOR[rel],
                                 f"票 32 改前哈希不符：{rel}")
                self.assertEqual(hits[0].get("after"), MUTABLE_POST32[rel],
                                 f"票 32 改后哈希不符：{rel}")

        # ④ 票 35 登记：app.py 新入账、settings_dialog.py 追加一笔，账连续。
        for rel, before in (("src/clipllm02/studio/app.py",
                             MUTABLE_ANCHOR["src/clipllm02/studio/app.py"]),
                            ("src/clipllm02/studio/settings_dialog.py",
                             MUTABLE_POST32[
                                 "src/clipllm02/studio/settings_dialog.py"])):
            with self.subTest(ticket35=rel):
                hits = [c for c in ledger[rel]["changes"]
                        if c.get("ticket") == "35"]
                self.assertEqual(len(hits), 1, f"查不到票 35 登记：{rel}")
                self.assertEqual(hits[0].get("before"), before,
                                 f"票 35 改前哈希不符：{rel}")
                self.assertTrue(hits[0].get("reason"), f"票 35 缺理由：{rel}")
                self.assertEqual(
                    hits[0].get("after"),
                    APP_T35_AFTER if rel.endswith("/app.py") else SD_T35_AFTER,
                    f"票 35 改后哈希不符（票 36 起继续往后记账）：{rel}")


if __name__ == "__main__":
    unittest.main()
