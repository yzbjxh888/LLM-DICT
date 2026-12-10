# 14（反馈003）: 规则设置表单改成「点卡片编辑才弹出」

**What to build:** 拦截页的「规则设置」四行表单（命中方式/正则/特征/说明）默认看不见；点某条规则卡上的「编辑」才弹出该表单，跟决策模型类别卡的编辑方式一致。规则内容、命中逻辑、保存都不变。

**Blocked by:** 13（已完成）

**Status:** done

- [x] 写代码前已用 vision_analyze 打开 `.factory/05-reference/ui-feedback-queue/003-policy-rule-form-before.png`
- [x] 规则表单（settings_dialog.py:2310-2332 四行 + 标题）收进容器，默认隐藏
- [x] 规则卡上挂「编辑」按钮，点选才 `setVisible(True)`；对照决策模型 `category_editor` 默认隐藏(2278)/点编辑弹出(2002/2013)
- [x] 未点编辑时表单不可见；点编辑后四行可改且写回同一条规则
- [x] `_flush_policy_rule` 接线、`policy_detector/pattern/feature/desc` 字段、`spec/builtin_policy.json` 数据源一律不动
- [x] TDD RED→GREEN；全量 pytest 不退化；冻结文件哈希不变；本票只改 `settings_dialog.py`
- [x] 真实配置 sha256 探针前后一致，未打印密钥

## 截图核对（vision_analyze，写代码前）

`003-policy-rule-form-before.png`：标题「规则设置」下连续四行——命中方式（值 `regex`）、
正则（占位「正则表达式（命中方式 = regex 时生效，忽略大小写）」）、特征（占位「特征名…」）、
说明（值「没有任何可解释的对象；纯图片不算空输入」）。画面里没有规则卡、没有按钮；
四行常显，与反馈一致。

## 实现要点

- `PolicyRuleCard`（本文件内的类，未改其它文件）：新增 `edit_requested = Signal(str)`，
  卡片行内加 `QPushButton("编辑")`（objectName `policyCardEdit`，accessibleName `编辑规则 {id}`），
  点击发信号带 `rule_id`。
- `_populate_policy_table` 把该信号接到新 `_start_edit_policy_rule(rid)`；该方法先复用原
  `_on_policy_selected(rid)` 回填，再 `policy_rule_editor.setVisible(True)`。
- 原「规则设置」标题 + 说明 + 四行 form 收进 `QWidget#policyRuleEditor`，
  `setVisible(False)` 默认隐藏；四个字段的创建、`textChanged/currentTextChanged → _flush_policy_rule`
  接线、字段键名、`_flush_policy_rule` 本体一行未动。
- 原来的 `card.selected → _on_policy_selected`（点卡片仍回填表单、高亮）保持不变；
  它**不会**打开编辑容器，只有「编辑」按钮会。规则编辑面板是共享的一个容器，
  与 `category_editor` 同模式；「就地展开」属于票据 15 的范围。
- `_populate_policy_table` 启动时自动选中首条规则仍只回填、不弹出面板。

## TDD 证据

新增 `tests/test_policy_rule_edit_popup_v14.py`（6 门）：

- A `test_rule_editor_is_hidden_and_owns_all_four_fields`（RED：容器缺失）
- B `test_every_rule_card_has_an_edit_button`（RED：卡片无编辑按钮）
- C `test_clicking_edit_opens_editor_and_loads_that_rule`（RED：点编辑无法弹出）
- F `test_selecting_card_body_alone_does_not_open_editor`（RED：容器缺失，GREEN 后验证只编辑按钮能弹）
- D `test_card_selection_still_loads_form_fields`（分类 GREEN at RED：只测原回填行为，不依赖新 UI）
- E `test_flush_policy_rule_still_writes_back_to_same_rule`（分类 GREEN at RED：只测原写回行为）

第一次 RED 出现 `5 failed`（D/E 因新容器/按钮缺失而在夹具处失败，不是行为失败）。
按技能要求修正门：把 D/E 改成不依赖新控件、只测原行为的回归守卫，另加 F 单测「点卡片不弹」，
重跑得到干净的 `4 failed, 2 passed`（A/B/C/F 按预期失败，D/E GREEN at RED），之后才写生产代码。

- GREEN：`6 passed`；连同 `test_policy_cards.py`、`test_studio_fixes.py` 与票据 12/13 的门：`83 passed`。
- 反证（临时改生产行、跑门、按字节还原，还原后 sha256 `d8f26f97…` 一致）：
  - 把 `_start_edit_policy_rule` 的 `setVisible(True)` 改成 `False` → C 具名失败；
  - 破坏 `_on_policy_selected` 的字段回填 → D 具名失败（C 同时失败，因其也依赖回填）；
  - 破坏 `_flush_policy_rule` 的 pattern 写回 → E 具名失败；
  - 临时标记 grep 命中 0。

## 全量验证（项目自身 runner）

- 改动前（票据 13 完成后）：`9 failed, 1082 passed, 183 subtests`
- 完成本票：`.venv/bin/python -m pytest -q` → `9 failed, 1088 passed, 183 subtests`
- 差值：passed +6（本票六门），failed 保持 9；9 条失败逐条与基线同名，无新增回归。
- 冻结文件 sha256 前后一致（settings.py `18e64755…`、prompts.py `c73e7a34…`、
  json_render.py `2c400357…`、app.py `d0fbd6d2…`、pyproject.toml `61a7d82d…`、
  __init__.py `54e288fd…`）。
- 真实配置 `~/.config/clip-llm02/settings.json` sha256 前后一致：`156e1c49…`（未打印内容/密钥）。
- 本票只改生产文件 `settings_dialog.py`（+新增测试文件）；未 commit、未 push、未做 deb。
