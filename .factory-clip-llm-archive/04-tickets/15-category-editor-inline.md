# 15（反馈004）: 决策模型编辑面板改成「条目就地弹出」

**What to build:** 拦截页点某张类别卡的「编辑」后，编辑面板直接在**那张卡片的正下方**展开，不再需要翻到整页底部。改完保存/派生的行为不变。

**Blocked by:** 14（已完成）

**Status:** done

- [x] 编辑面板从整页末尾（settings_dialog.py:2279 `layout.addWidget(self.category_editor)`）移到被点卡片正下方就地展开（同一卡片容器内插入，或每张卡自带面板）
- [x] 点任意一张卡（含第一张和最后一张）的编辑，面板都在该卡附近出现，不翻页
- [x] 编辑按钮 `1976-1978`、`_start_edit_category`/`_stop_edit_category`、保存与派生链逻辑不动（只改面板插入位置与父容器）
- [x] 与票据 14 的联动：14 已让规则卡也可点编辑弹出，两处独立；改决策模型时不得破坏规则卡编辑
- [x] TDD RED→GREEN；全量 pytest 不退化；冻结文件哈希不变；本票只改 `settings_dialog.py`
- [x] 真实配置 sha256 探针前后一致，未打印密钥

## 实现要点（只改父容器与插入位置）

- `category_editor` 从整页 `layout` 末尾改挂 `category_cards_layout`（卡片容器内），默认仍隐藏。
- `_rebuild_category_cards()` 清空卡片时**跳过** `category_editor`（复用的面板不能 `deleteLater`），
  重建完再 `layout.addWidget(editor)` 放回容器末尾；否则第一次编辑/确认后面板会被删掉。
- 卡片「编辑」按钮改接新 `_edit_category_inline(cid)`：它先原样调用 `_start_edit_category(cid)`，
  再由 `_place_category_editor_after(cid)` 把面板 `removeWidget` 后 `insertWidget(card_index+1, editor)`。
  `_start_edit_category` / `_stop_edit_category` / 编辑按钮本身 / 保存与派生链一行未改。
- 已 grep 确认既有测试按 objectName `categoryCard` 找卡，编辑面板叫 `categoryCardEditor`，
  不会被当成卡片计数；票 14 的规则编辑容器完全独立。

## TDD 证据

新增 `tests/test_category_editor_inline_v15.py`（6 门）：

- A `test_editor_parent_is_the_cards_container`（RED：parent 仍是整页）
- B `test_edit_first_card_opens_editor_directly_below_it`（RED：面板不在第一张卡下方）
- C `test_edit_last_card_opens_editor_directly_below_it`（RED：面板仍在页尾）
- D `test_editor_hidden_by_default`（GREEN at RED）
- E `test_start_edit_category_still_fills_fields`（GREEN at RED）
- F `test_ticket14_rule_card_edit_still_works`（GREEN at RED，跨票回归）

首轮 RED 因夹具写错 tab 属性（`intercept_tab` 不存在）全 6 条报 `AttributeError`；
改为正确的 `policy_tab` 并把 C 的越界 `None` 改成具名断言后，重跑得到干净的
`3 failed, 2 passed`（修正后为 `3 failed, 3 passed`），A/B/C 具名失败，D/E/F GREEN at RED。
GREEN：`6 passed`；连同类别卡新增/编辑/删除、票 14 规则门与 `test_policy_cards.py`：`60 passed`。

反证（临时改生产行、跑门、按字节还原，还原后 sha256 `37b5c97b…` 一致）：
- 把 `insertWidget(target+1, editor)` 改成 `addWidget` → **B** 具名失败；C 仍绿，
  因为「追加到末尾」和「插到最后一张卡下方」在最后一张卡上位置重合——真正守住就地插入的是 B，已记录。
- 构造时把面板设为可见 → D 具名失败；
- 破坏类别名回填 → E 具名失败；
- 破坏票 14 规则面板的 `setVisible(True)` → F 具名失败；
- 临时标记 grep 命中 0。

## 全量验证（项目自身 runner）

- 改动前（票据 14 完成后）：`9 failed, 1088 passed, 183 subtests`
- 完成本票：`.venv/bin/python -m pytest -q` → `9 failed, 1094 passed, 183 subtests`
- 差值：passed +6（本票六门），failed 保持 9；9 条失败逐条与基线同名，无新增回归。
- 冻结文件 sha256 前后一致（settings.py `18e64755…`、prompts.py `c73e7a34…`、
  json_render.py `2c400357…`、app.py `d0fbd6d2…`、pyproject.toml `61a7d82d…`、
  __init__.py `54e288fd…`）。
- 真实配置 `~/.config/clip-llm02/settings.json` sha256 前后一致：`156e1c49…`（未打印内容/密钥）。
- 本票只改生产文件 `settings_dialog.py`（+新增测试文件）；未 commit、未 push、未做 deb。
