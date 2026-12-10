# 13（反馈002）: 「图片默认排最前」移到「模型与图片」页

**What to build:** 「图片默认排最前 + 提取图片中的文字」那一行不再出现在提示词模板页的属性区里，而是出现在「模型与图片」页「启用图片识别」勾选框的下面，全软件只此一处。选图片方式的行为、保存的值都不变。

**Blocked by:** 12（已完成）

**Status:** done

- [x] 写代码前已用 vision_analyze 打开 `.factory/05-reference/ui-feedback-queue/002-image-default-combo-before.png`
- [x] `vision_row`（标签 + `image_default_combo`）从 `attr_layout`（settings_dialog.py:1365-1374）摘除，挂到「模型与图片」页 `vision_enabled_check`（1916-1921）之下同一 form
- [x] 提示词模板页不再出现该控件；模型与图片页在「启用图片识别」下出现，且只此一处
- [x] `_image_intents()` 数据源、`_save_vision_intent()` 接线、`desktop_vision_intent` 键名一律不动，只挪父布局（1425/1545 保持不变）
- [x] 增删模板/选中模板后该下拉选项仍正确刷新
- [x] TDD RED→GREEN；全量 pytest 不退化；冻结文件哈希不变；本票只改 `settings_dialog.py`
- [x] 真实配置 sha256 探针前后一致，未打印密钥

## 截图核对（vision_analyze，写代码前）

`002-image-default-combo-before.png`：画面中部仅一行——左侧标签「图片默认排最前」，
右侧浅灰蓝下拉框显示「提取图片中的文字」（约 y=71–135）；无其他中文标签。与证据清单一致。

## 实测结构（只读探针）

`probe_t13_form.py`：模型页 1 个 QFormLayout，14 行，`vision_enabled_check` 在第 10 行，
其下原为「剪贴板图片超过此大小不弹窗（MB）」。标签「图片默认排最前」在全对话框仅 1 个，
RED 时位于提示词模板页。新增/删除模板均走 `_rebuild_route_combo()`（1691/1718），
选中模板也走该函数，因此「刷新后选项仍正确」由一次 rebuild 门覆盖。

## 改动（只改父布局）

- `_build_prompts`：删除整段 `vision_row`（标签 + `image_default_combo` 的创建与接线），
  保留票据 12 的 `layout.addStretch(1)`；只留下说明性注释。
- `_build_model`：在 `form.addRow(self.vision_enabled_check)` 之后，用原样代码创建 combo
  （`_image_intents()` 填充、`desktop_vision_intent` 回填、`currentIndexChanged` 接
  `_save_vision_intent`），再 `form.addRow("图片默认排最前", self.image_default_combo)`。
- `_image_intents()` / `_save_vision_intent()` / `desktop_vision_intent` / 保存链：一行未动。

注意：`_build_prompts`（330 行）先于 `_build_model`（338 行）构造，构造期
`_load_route_prompt` 里 `hasattr` 守卫使提示语暂时不带「当前默认排在最前…」；
之后选模板/刷新会正常带上。无测试依赖构造期那句文案（已 grep 确认）。

## TDD 证据

新增 `tests/test_image_default_combo_move_v13.py`（5 门）：

- A `test_combo_and_label_live_on_model_tab_not_prompts_page`（RED：combo 父链不含 model_tab）
- B `test_combo_is_form_row_directly_below_vision_enabled_check`（RED：下一行是「剪贴板图片…」）
- C `test_prompts_page_has_no_image_default_control_at_all`（RED：提示词页仍有该标签）
- D `test_options_and_save_wiring_untouched`（GREEN at RED：选项字面量 + 写回桌面键）
- E `test_options_stay_correct_after_template_select_and_rebuild`（GREEN at RED）

- RED（改生产代码前）：`3 failed, 2 passed`，A/B/C 按预期失败，D/E 按分类 GREEN。
- GREEN：`5 passed`；连同票据 12（3 门）与票据 11（8 门）：`16 passed`。
- 反证（临时改生产代码、跑门、按字节还原，还原后 sha256 `62a48b5b…` 一致）：
  - 把保存值改成 `"t13_broken"` → D 具名失败（`1 failed, 4 passed`）；
  - 在 `_rebuild_route_combo` 注入 `image_default_combo.clear()` → E 具名失败（`1 failed, 4 passed`）；
  - 临时标记 grep 命中 0。A/B/C 由改动前的 watched RED 证明其有效性。

## 全量验证（项目自身 runner）

- 改动前（票据 12 完成后）：`9 failed, 1077 passed, 183 subtests`
- 完成本票：`.venv/bin/python -m pytest -q` → `9 failed, 1082 passed, 183 subtests`
- 差值：passed +5（本票五门），failed 保持 9；9 条失败逐条与基线同名，无新增回归。
- 冻结文件 sha256 前后一致（settings.py `18e64755…`、prompts.py `c73e7a34…`、
  json_render.py `2c400357…`、app.py `d0fbd6d2…`、pyproject.toml `61a7d82d…`、
  __init__.py `54e288fd…`）。
- 真实配置 `~/.config/clip-llm02/settings.json` sha256 前后一致：`156e1c49…`（未打印内容/密钥）。
- 本票只改生产文件 `settings_dialog.py`（+新增测试文件）；未 commit、未 push、未做 deb。
