# 22: 恢复「代码」类别到出厂 + 当前配置（撤销票21部分固化）

**What to build:** 代码/LaTeX 在 81–2000 字符中段重新走本地分类器、立刻弹窗，不再落「通用解析」。做法是恢复「代码」类别到出厂（10 类）和当前真实配置，补全 `代码` 路由和 6 条 `code.*` 意图、清掉墓碑；判据代码一个字不改。

**Blocked by:** None（can start immediately）

**Status:** done

- [x] 写代码前已读 `.factory/00-decisions/CHANGE-2026-12-01-restore-code-category.md` 的判据证据和实测对照表（category=通用解析 vs 代码 导致放行差异）
- [x] 出厂 spec 恢复 10 类含「代码」（描述「代码片段或程序代码」）、11 路由、41 意图、墓碑无「代码」；数据取自冻结前原件
- [x] 当前真实配置同步恢复：加回「代码」类/`代码` 路由/6 条 `code.*` 意图、清墓碑「代码」；凭据字段哈希前后一致（不打印值）、其它用户数据不变
- [x] 票 21 迁移过的门禁期望值回退（类别 9→10、路由 10→11、意图 35→41、墓碑、提示词长度带）；保留断言、票内记录原因
- [x] classifier 三开关保持票 21 值（decision_model/True/False），不改
- [x] 端到端：155 字符代码块 → category=代码、reason=code_block、kind=code_block、中段本地放行=True、硬拦截=False；LaTeX 同理
- [x] 出厂 spec 凭据全空、扫描 0 命中（真实配置改后复扫未泄漏）
- [x] TDD RED→GREEN；两段全量 `9 failed, 1136 passed, 183 subtests` 不退化（本票后 1143 passed）
- [x] 冻结 6 文件哈希不变；`classify.py`/`policy.py`/`features.py` 判据代码未改
- [x] 披露：撤销票 21 的一部分，新出厂恢复 10 类含「代码」，其余固化内容保留；未 commit/push/deb

## 根因实测（写码前）

155 字符代码块（同一段）实测：`classify_text(...).category == 通用解析`、`reason == code_block`、
`content_kind_of(...) is None`、`route_mid_text(...).local_classifier_enabled_for_mid is False`、
`hard_block is True`。与 CHANGE 的对照表一致：`classify.py:190` 要求
`category=="代码"` 且 `reason in {code_block,multiline_code_symbol}`，判据认出代码（reason 在），
但类别被票 21 删掉 → 快速放行永远不通过。判据三文件哈希全程未变。

## 改动（数据，不动代码）

- 备份 `~/.hermes/skills/.curator_backups/clip-restore-code-cat-20261201/` 两个 tar 存在，
  `gzip -t` OK（源码 + 真实配置）。冻结前 10 类原件在
  `clip-baseline-freeze-20261201/builtin_settings.json.before`。
- 出厂 `spec/builtin_settings.json` / `builtin_intents.json`：取回「代码」类别
  （「代码片段或程序代码」）、`代码` 路由、`code.legacy/rewrite/complexity/comments/tests/security`
  六条意图；墓碑清空；**按冻结前的原始顺序重建** categories/routes/intents（先追加导致
  `test_domain_chips_v12_core` 的 judged-first 顺序失败，改为原序插入后通过）。
- 当前真实配置同样加回三样、清墓碑；**8 个凭据字段哈希前后完全一致**，除
  `decision_model_categories`/`routes`/`intents`/`removed_decision_categories` 四块外
  其它数据逐键一致（门用变更前快照比对）。真实配置 sha 由 `e11f4454…` 变为 `42c6d30d…`，
  这是本票要求的数据恢复，不是凭据变化。
- `_confirm_factory_reset` 文案「回到出厂 9 类」回退为「回到出厂 10 类」（唯一生产字面量）。
- 三开关保持 `short_classifier_source=decision_model`、`decision_model_enabled=True`、
  `local_classifier_enabled=False`；`test_short_classifier_switch` 的期望相应保持 decision_model，
  没有跟着 HEAD 回退到 local_classifier。

## 门禁期望回退（保断言）

- 14 个跟踪测试文件用 `git checkout HEAD --` 恢复票 21 前的期望值
  （代码类文本→`代码`、计数 10/11/41 等）。
- 2 个此前就有未提交改动的文件（`test_decision_model_source_tag_v11.py`、
  `test_factory_template_restore_v9.py`）只回退票 21 的 hunk：FACTORY_IDS 加回 `代码`、
  tag/badge 计数 10→11、docstring 同步；`GENERIC_PROMPT` 等原有改动保留。
- 7 个未跟踪测试文件按票 21 的差异手改回：category_card_create/delete/edit 卡片数、
  factory_reset_confirm 文案与计数、field_card_create 的 49→54、
  removed_decision_categories_tombstone 的删除主体 `化学物质`→`代码`、
  decision_category_delete_chain 的删除主体 `中文词语`→`代码`。
- 票 21 自己的门禁 `test_baseline_freeze_v21.py` 三处期望改成 10/11/41、墓碑无代码；
  凭据脱敏/保留/表覆盖四条断言一字未动。
- 无 skip/xfail、无断言删减。

## TDD 与反证

新增 `tests/test_restore_code_category_v22.py`（7 门）：出厂 10/11/41 含代码；spec 凭据仍空且无前缀；
真实配置恢复且凭据/其它数据不变；155 字符代码块与 LaTeX 的中段本地放行；三开关不变。
RED `3 failed, 4 passed`（具名失败）；GREEN `7 passed`。

反证（临时改 spec/真实配置，按字节还原，sha 与改前一致）：
- spec 去掉 `代码` 类别/路由 → 出厂门 + 代码块端到端门失败；
- spec 注入真实凭据前缀 → 凭据扫描门失败；
- 真实配置去掉 `代码` 类别 → 真实配置门失败（改后按字节还原，sha 回到 `42c6d30d…`）；
- spec 把开关改回 local → 三开关门失败。

## 全量验证（两段，项目自身 runner）

- 段一（47 文件）：`8 failed, 457 passed, 136 subtests`
- 段二（47 文件）：`1 failed, 686 passed, 47 subtests`
- **合计**：`9 failed, 1143 passed, 183 subtests`；基线（票 21 后）`9 failed, 1136 passed, 183 subtests`
  → failed 不变、passed +7（本票七门），9 条失败逐条同名。
- 冻结 6 文件与 `classify.py`/`policy.py`/`features.py` 哈希前后一致（判据代码未改）。
- spec 与源码 tar 凭据前缀扫描 0 命中；真实配置凭据哈希与变更前完全一致（未打印密钥）。
- 未 commit、未 push、未构建 deb。

## 披露

这是撤销票 21 的一部分（用户明确选择）：新出厂恢复 10 类含「代码」、6 条 `code.*` 意图回归，
中段代码/公式重新走本地分类并立刻弹窗；票 21 其余固化内容（调好的提示词、阈值、desktop_* 等）
保留，三开关也保持票 21 值。
