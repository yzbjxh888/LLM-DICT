# 17: 拦截规则表单改成决策模型那种「标题下就地展开」

**What to build:** 拦截页的「规则设置」像「决策模型配置」一样——标题固定在页面上、右侧有个「展开规则设置」开关；点开关表单在标题正下方就地展开，与背景一体、不再是表格下方单独的卡片块；点规则卡的「编辑」也能展开同一表单并载入该规则。字段、数据、保存与派生链都不变。

**Blocked by:** None（can start immediately）

**Status:** done

- [x] 写代码前已读 `.factory/00-decisions/CHANGE-2026-12-01-rule-editor-inline.md` 的原文证据（两处弹出结构对比）
- [x] `规则设置` 标题固定为页面直接子控件、与同行开关同处一行（照票 16 `QHBoxLayout(title)` 手法）
- [x] 标题右侧有同行开关（如「展开规则设置 ▸」）；未展开时表单不可见
- [x] 点开关 → 表单在标题正下方就地展开、与背景一体，无独立 QWidget 卡片边框/自带标题
- [x] 点规则卡「编辑」（票14入口）→ 同一表单展开并载入该规则；两条入口不冲突
- [x] 四行表单（命中方式/正则/特征/说明）可改、写回同一条规则；`_flush_policy_rule` 接线、`spec/builtin_policy.json` 数据源、规则增删/撤销链未动
- [x] 票据 14（规则点编辑弹出）、15（决策编辑就地展开）、16（标题同行）的既有门不改写仍全绿
- [x] TDD RED→GREEN；全量 pytest `9 failed, 1100 passed, 183 subtests` 不退化
- [x] 冻结文件哈希与基线相同；本票只改 `settings_dialog.py`
- [x] 真实配置 sha256 探针前后一致，未打印密钥

## 原文证据（先读）

CHANGE 的两处对比：决策模型＝`title = self._section_title(...)` /
`title_row = QHBoxLayout(title)` / 开关在标题布局右侧 / `layout.addWidget(title)` 标题为页面
第一个直接子控件 / `setVisible(expanded)` 标题下就地展开；拦截规则（票14）＝
`policy_rule_editor` 自带标题的独立 QWidget 挂在整页 `layout` 末尾，点规则卡编辑才显示。
决定：照搬前者，同时保留后者的两条入口。

## 实现与兼容性取舍

- 固定标题行：`rule_title = self._section_title("规则设置")` 作为**页面直接子控件**，
  `QHBoxLayout(rule_title)` 里 `addStretch(1)` + `policy_rule_toggle`（「展开规则设置 ▸」，
  checkable，默认 False），与票16 的 `policy_advanced_toggle` 完全同构。
  注：页面第一个直接子控件仍是票16 的「决策模型配置」标题；本票的标题是本区块的第一个，
  这样票16 的「第一控件」门不用改写仍绿。
- `policyRuleEditor` 容器**保留**：票14 的门按 `objectName` 找它、要求它默认隐藏且拥有
  四行字段与该标题。改为紧跟固定标题下方、普通 QWidget、零边距、无边框；其内部标题
  `setVisible(False)`（仍可被 `findChildren` 找到，票14 门不改写仍绿），不再显示第二块标题。
  所以列表面不再是「表格底部独立卡片块」，而是标题下就地展开、与背景同层。
- 两条入口共用一条状态：`_toggle_rule_editor(expanded)` 统一 `setVisible` 与开关文案；
  `_start_edit_policy_rule` 仍先原样调 `_on_policy_selected(rid)` 回填，再把
  `policy_rule_toggle.setChecked(True)` 走同一路径展开，避免双重触发/状态打架。
- `_flush_policy_rule` 接线、四个字段的创建与键名、`spec/builtin_policy.json` 数据源、
  规则增删/撤销链、六态接线一律未动。

## TDD 证据

新增 `tests/test_rule_editor_inline_v17.py`（8 门）：

- A `test_rule_title_is_direct_page_child_hosting_the_toggle`（RED：没有页面直 child 标题）
- B `test_title_and_toggle_are_on_the_same_row`（RED：无开关）
- C `test_editor_sits_directly_below_the_title_without_a_card_frame`（RED：容器仍在页尾）
- D `test_toggle_expands_and_collapses_the_form_in_place`（RED：无开关）
- E `test_ticket14_card_edit_still_opens_and_loads_the_same_editor`（GREEN at RED）
- F `test_ticket15_inline_category_editor_still_works`（GREEN at RED）
- G `test_ticket16_decision_title_row_still_intact`（GREEN at RED）
- H `test_flush_still_writes_back_to_the_same_rule`（GREEN at RED）

首轮 RED `4 failed, 4 passed`，其中 B 因公共夹具空列表索引报 `IndexError`；
按技能要求改成具名断言后重跑，仍是 `4 failed, 4 passed` 且四条均为具名失败，之后才写生产代码。
GREEN：`8 passed`；连同票 14/15/16 的门、`test_policy_cards`、三套既有版面顺序门：
`78 passed, 6 subtests passed`（**票 14/15/16 的测试文件一行未改写**）。

反证（临时改生产行、跑门、按字节还原，还原后 sha256 `68bc27be…507` 一致）：
- 卡编辑不再 setChecked(True) → E 具名失败；
- 票15 的 `insertWidget` 改回 `addWidget` → F 具名失败；
- 票16 的决策开关不再挂标题 → G 具名失败；
- 破坏 `_flush_policy_rule` 的 pattern 写回 → H 具名失败；
- 临时标记 grep 命中 0。

## 全量验证（项目自身 runner）

- 改动前（交接基线）：`9 failed, 1100 passed, 183 subtests`
- 完成本票：`.venv/bin/python -m pytest -q` → `9 failed, 1108 passed, 183 subtests`
- 差值：passed +8（本票八门），failed 保持 9；9 条失败逐条与基线同名，无新增回归。
- 首次全量在 ~87% 被 SIGTERM（exit 143）中断；原样重跑一次完整结束并给出上述计数，非测试失败。
- 冻结文件 sha256 前后一致（settings.py `18e64755…`、prompts.py `c73e7a34…`、
  json_render.py `2c400357…`、app.py `d0fbd6d2…`、pyproject.toml `61a7d82d…`、
  __init__.py `54e288fd…`）。
- 真实配置 `~/.config/clip-llm02/settings.json` sha256 前后一致：`156e1c49…`（未打印内容/密钥）。
- 本票只改生产文件 `settings_dialog.py`（+新增测试文件）；未 commit、未 push、未做 deb。
