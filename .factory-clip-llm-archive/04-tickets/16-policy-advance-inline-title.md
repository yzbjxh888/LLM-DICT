# 16（反馈005）: 「展开决策配置」开关移到标题右侧同行

**What to build:** 拦截页「决策模型配置」标题与「高级设置 ▸（展开决策配置）」开关在同一行显示（标题左、开关右），不再让开关独占一行；省出的垂直空间让下方类别卡（英语单词等）上移。展开/收起行为不变。

**Blocked by:** 15（已完成）

**Status:** done

- [x] 写代码前已用 vision_analyze 打开 `.factory/05-reference/ui-feedback-queue/005-policy-advance-toggle-before.png`
- [x] 标题 QLabel（settings_dialog.py:2192）与 `policy_advanced_toggle`（2196）放进同一 QHBoxLayout，删除开关独占行（2203 `layout.addLayout(policy_advanced_row)`）
- [x] 标题与开关同行显示；下方类别卡（2234/2239）随之上移、少一行的空白
- [x] `_toggle_policy_advanced`、`setChecked(False)`、高级内容三控件与保存/派生链不动；票据 10 的折叠保持
- [x] 与票据 15 的联动：15 已把决策模型编辑面板改成就地展开，改标题行不得破坏之
- [x] TDD RED→GREEN；全量 pytest `9 failed, 1074 passed, 183 subtests` 不退化
- [x] 冻结文件哈希与基线相同；本票只改 `settings_dialog.py`
- [x] 真实配置 sha256 探针前后一致，未打印密钥

## 截图核对（vision_analyze，写代码前）

`005-policy-advance-toggle-before.png`（约 344×101）：标题「决策模型配置」在 y≈10–31，
开关「高级设置 ▸（展开决策配置）」在 y≈68–87，两行之间约 35–40px 空白；不在同一行。

## 实测与实现选择

`probe_t16_title_row.py` 离屏实测（1200×760）：原样 title.y=6/h=37、toggle.y=49、
category_cards.y=86；把开关改成由标题 QLabel 的 QHBoxLayout 承载后，
toggle 位于 title 内右侧、cards.y=49——正好上移一行（37px）。

采用「标题 QLabel 作为行宿主」的写法：标题**仍是页面布局第一个直接子控件**，
开关挂在它自己的 `QHBoxLayout`（`addStretch(1)` + toggle）里；删掉原
`policy_advanced_row = QHBoxLayout()` 与 `layout.addLayout(policy_advanced_row)`。
这样既有版面顺序门（`test_json_boxes_collapse.py::test_original_policy_order_is_preserved`、
`test_decision_config_merge_v13.py::test_first_policy_widget_is_merged_section_title`
等断言 `widgets[0]` 是标题、说明在其后）**无需改写仍全绿**，避免为让新票通过而重写旧门。

`_toggle_policy_advanced`、`setChecked(False)`、开关原文、高级内容三控件、保存/派生链
一行未动。

## TDD 证据

新增 `tests/test_policy_advance_inline_title_v16.py`（6 门）：

- A `test_toggle_is_hosted_by_the_title_label`（RED：parent 是页面widget，不是标题）
- B `test_title_and_toggle_are_on_the_same_visual_row`（RED：toggle.y+h=80 > 标题高 37）
- C `test_toggle_no_longer_owns_a_page_row`（RED：页面第 1 号布局项仍是开关行）
- D `test_title_is_still_the_first_direct_page_widget`（GREEN at RED）
- E `test_advanced_fold_still_toggles_and_relabels`（GREEN at RED，含默认/展开/收起的 JSON 框可见性）
- F `test_ticket15_inline_category_editor_still_works`（GREEN at RED，跨票回归）

- RED：`3 failed, 3 passed`，A/B/C 具名失败，D/E/F GREEN at RED。
- GREEN：`6 passed`；连同既有版面顺序三套、票 15 与票 14 的门：`53 passed, 6 subtests passed`。
- 反证（临时改生产行、跑门、按字节还原，还原后 sha256 `b468ee99…` 一致）：
  - 破坏折叠可见性 → E 具名失败；
  - 把票 15 的 `insertWidget` 改回 `addWidget` → F 具名失败；
  - 在标题前插一个控件 → **仅 D** 具名失败（`1 failed, 5 passed`），证明第一控件门真的咬住；
  - （一次改标题文字的反证因公共夹具按文字找标题而让全 6 门一起 error，不能作为隔离证据，已用上一条替代）；
  - 临时标记 grep 命中 0。

## 全量验证（项目自身 runner）

- 改动前（票据 15 完成后）：`9 failed, 1094 passed, 183 subtests`
- 完成本票：`.venv/bin/python -m pytest -q` → `9 failed, 1100 passed, 183 subtests`
- 差值：passed +6（本票六门），failed 保持 9；9 条失败逐条与基线同名，无新增回归。
  相对交接基线 `9 failed, 1074 passed`：累计 +26 passed（12→16 共 3+5+6+6+6 门），failed 始终 9。
- 冻结文件 sha256 前后一致（settings.py `18e64755…`、prompts.py `c73e7a34…`、
  json_render.py `2c400357…`、app.py `d0fbd6d2…`、pyproject.toml `61a7d82d…`、
  __init__.py `54e288fd…`）。
- 真实配置 `~/.config/clip-llm02/settings.json` sha256 前后一致：`156e1c49…`（未打印内容/密钥）。
- 本票只改生产文件 `settings_dialog.py`（+新增测试文件）；未 commit、未 push、未做 deb。

## 五票总览（12–16 全部 done）

| 票 | 内容 | 新增门 | 全量 passed |
|---|---|---:|---:|
| 基线 | — | — | 1074 |
| 12 | 提示词页内容贴顶（实测 widgetResizable 拉伸） | 3 | 1077 |
| 13 | 「图片默认排最前」移到模型与图片页 | 5 | 1082 |
| 14 | 规则四行表单默认隐藏、点卡编辑弹出 | 6 | 1088 |
| 15 | 决策模型编辑面板就地展开 | 6 | 1094 |
| 16 | 标题与开关同行 | 6 | 1100 |

9 failed 全程不变，冻结文件与真实配置 sha256 全程不变。
