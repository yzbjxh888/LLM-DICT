# 18: 规则编辑改成卡片就地编辑 + 取消/确定（修正票 17）

**What to build:** 点某张拦截规则卡的「编辑」，面板在那张卡片正下方就地弹出——白底、窄标签列+宽输入列、字段自身浅灰圆角条、无外层卡片边框、右下「取消/确定」，跟决策模型的类别编辑面板一模一样。改字段不动草稿；点「确定」才写回该规则，点「取消」只收起不写。点另一张卡的编辑，面板移到那张卡下方。

**Blocked by:** None（can start immediately）

**Status:** done

- [x] 写代码前已读 `.factory/00-decisions/CHANGE-2026-12-01-rule-inline-card-edit.md` 的两处证据对比（用户参照图是决策模型类别编辑面板，不是票17 的高级设置开关）
- [x] 点规则卡「编辑」→ 面板插到该卡正下方就地展开（照 `_place_category_editor_after` 手法），白底无卡片边框
- [x] 面板含四行字段 + 取消/确定（右下对齐），视觉与决策模型类别编辑面板一致
- [x] 改字段不动草稿；点「确定」写回该规则；点「取消」草稿不变、只收起面板
- [x] 点另一张卡编辑→面板移到那张卡下方，旧编辑取消
- [x] 票 17 的统一开关/标题下展开的处理（移除或隐藏兼容）在票内说明，以不破坏既有门禁为前提
- [x] 字段归属、`spec/builtin_policy.json` 数据源、规则增删/撤销链未动
- [x] 票 14/15/16/17 既有门不改写仍绿（若冲突，票内说明并只做必要适配，不删保护）
- [x] TDD RED→GREEN；两段全量合计 `9 failed, 1108 passed, 183 subtests` 不退化（单次全量在 ~87% 会被 SIGTERM，分段跑）
- [x] 冻结文件哈希与基线相同；本票只改 `settings_dialog.py`
- [x] 真实配置 sha256 探针前后一致，未打印密钥

## 原文证据（先读）

CHANGE 的两处对比：参照＝决策模型类别编辑 `QFrame` + `取消/确定` + 挂在 `category_cards_layout`
+ `_edit_category_inline`（`_start_edit_category` + `_place_category_editor_after`）；
现状＝票17 的统一开关 + 标题下展开 + `textChanged` 即时写 + 无取消确定。决定：完整照搬前者。

## 实现（票17 的处理：保留为隐藏兼容，在票内说明）

- 新增 `QFrame#policyRuleCardEditor`（`NoFrame`、白底同层），内含四行字段
  （`policy_card_detector/pattern/feature/desc`）+ 右下 `取消/确定`（`addStretch(1)` 前置）。
  它**默认不进卡片布局**——只在点编辑时 `insertWidget(card_index+1, panel)`，取消/确定后
  `removeWidget` 并隐藏。这样既有门 `test_policy_cards.py::test_one_card_per_rule_and_all_are_wired_into_layout`
  仍看到「卡片数＝规则数」，无需改写。
- `_populate_policy_table` 清空卡片时跳过该面板（复用控件不能 `deleteLater`），
  重建后也不放回布局；规则增删/撤销链未动。
- `_start_edit_policy_rule` 仍先原样 `_on_policy_selected(rid)` 回填旧字段（票14/17 门），
  然后 `_open_policy_card_editor(rid)`：载入新面板并插到被点卡正下方；点另一张卡会先
  `removeWidget` 再插入新位置，旧编辑目标由 `_policy_card_edit_id` 覆盖。
- **写回时机**：断开旧字段的 `textChanged/currentTextChanged → _flush_policy_rule`，
  改字段不再写草稿；新面板「确定」先把值同步进旧字段（`blockSignals`），再复用原
  `_flush_policy_rule()` 写回并刷新卡片提示，不另造写入逻辑；「取消」只清 id、移出面板、隐藏。
- 票17 的标题行 + `policy_rule_toggle` + `policyRuleEditor` **保留**为兼容外壳：开关仍能展开/
  收起该容器（票17 门绿），旧四个字段仍在其内且可被 `findChildren` 找到（票14 门绿），
  但字段已 `setVisible(False)`、不再即时写，用户实际只看到卡片就地面板。这是按交接 §4.4/§4.6
  在「不删保护、不改写旧门」前提下做的**保留隐藏兼容**，不是测试专用 shim：真正的交互与
  写回都在新面板里完成，且只为触发状态同步而复用旧字段，没有绕过生产逻辑。

## TDD 证据

新增 `tests/test_rule_inline_card_edit_v18.py`（10 门）：

- RED 5 门：面板在卡下方且 `NoFrame`；四行 + 右下取消/确定；改字段不写、确定才写；
  取消不写只收起；点另一张卡面板移位且旧编辑取消。
- GREEN at RED 5 门：票14 兼容容器仍载入；票15 就地编辑；票16 决策标题行；
  票17 开关仍展开兼容容器；显式 `_flush_policy_rule()` 仍写回。

RED（改生产代码前）：`5 failed, 5 passed`，五条 RED 均为具名失败；随后才写生产代码。
中途一次 GREEN 验证发现 `test_policy_cards.py` 的「卡片数＝规则数」门因面板常驻多出 1 个
widget 而失败——按技能改为面板只在编辑期间入布局，重跑 `126 passed`（含票14/15/16/17
全部门、test_policy_cards、类别卡增删与 test_studio_fixes），旧门一行未改写。

反证（临时改生产行、跑门、按字节还原，还原后 sha256 `83986af4…c92` 一致）：
- 去掉卡编辑的 `_on_policy_selected` → 票14 兼容门与「确定才写」门失败；
- 破坏票15 就地插入 → 票15 门失败；
- 破坏票16 决策开关 hosted → 票16 门失败；
- 让票17 开关不再展开 → 票17 门失败；
- 破坏 `_flush_policy_rule` 写回 → 写回链门失败；
- 临时标记 grep 命中 0。

## 全量验证（项目自身 runner，按交接要求分两段）

- 段一（45 个测试文件）：`8 failed, 448 passed, 130 subtests`
- 段二（46 个测试文件）：`1 failed, 670 passed, 53 subtests`
- **合计**：`9 failed, 1118 passed, 183 subtests`；基线 `9 failed, 1108 passed, 183 subtests`
  → failed 不变、passed +10（本票十门）。9 条失败逐条与基线同名，无新增回归。
- 冻结文件 sha256 前后一致（settings.py `18e64755…`、prompts.py `c73e7a34…`、
  json_render.py `2c400357…`、app.py `d0fbd6d2…`、pyproject.toml `61a7d82d…`、
  __init__.py `54e288fd…`）。
- 真实配置 `~/.config/clip-llm02/settings.json` sha256 前后一致：`156e1c49…`（未打印内容/密钥）。
- 本票只改生产文件 `settings_dialog.py`（+新增测试文件）；未 commit、未 push、未做 deb。
