# 旧 QT 原生界面剥离地图（丙：只分析，不动代码）

生成：2026-12-10。基于真实代码/测试扫描，不靠记忆。HEAD=cba2a71。

## 0. 一句话结论

规则层（cards/settings/config/field_descriptor/models）已经是零 Qt 依赖的纯函数；旧 QT 界面（settings_dialog/query_tab/main_window/settings_skin）是"薄壳 + 少量真 UI 逻辑"。剥离的难点不在"抽规则"（规则已独立），而在两处：①59 个测试文件借壳验证规则/外观，要逐个决定迁还是删；②app.py 主流程仍用 `window.current_tab()` / QueryTab 的票据校验，要先把这几处逻辑抽成不依赖 QWidget 的纯函数。

## 1. 运行时可达性（真实调用链）

- `app.open_settings → input_bridge.request_settings → input_host(mode=settings) → SettingsDialog`：全项目搜不到 `settings_requested` 连到原生，零调用方 → SettingsDialog 运行时死链。
- `app.py:1302` 的 `_on_vision_done` 用 QueryTab 做票据校验（`request_generation` / `env.envelope_id` / closed-tab 判断）→ QueryTab 逻辑仍活。
- `main_window.py` 是根容器，WebShell 嵌在里面；`app.py` 十几处 `window.current_tab()` → MainWindow 仍活。
- `settings_skin.py` 只被 settings_dialog 及其测试用 → 连体，可同批删。
- `theme_tokens.py` 被 8 处引用（含桌面基座 window_base、json_render）→ 共用模块，**不删**。

## 2. 规则层已独立（零 Qt 依赖，实测）

| 模块 | 行数 | 顶层纯函数 | 说明 |
|---|---|---|---|
| cards.py | 561 | 29 | add_category/edit_field/bg_add_field/bg_insert_field… 全纯逻辑 |
| settings.py | 1607 | 47 | deep_merge/migrate_*/restore_*/load_* 全纯逻辑 |
| field_descriptor.py | 292 | 15 | validate/normalize/descriptors_to_json_schema |
| studio/config.py | 276 | 8 | load_config/save_config/settings_from_data |
| models.py | 560 | 3 | Category/IntentOption/SearchProvider 等纯数据类 |

→ 绝大多数"借壳测规则"的测试，迁到直接测这些纯函数即可，不用重写断言。

## 3. 旧 UI 文件的真实体量

| 文件 | 行数 | 私有方法 | 性质 |
|---|---|---|---|
| settings_dialog.py | 3265 | 124 | 薄壳为主；`_add_intent`/`_flush_policy_rule`/`_reload_tree` 等约 15 个含真 UI 交互逻辑 |
| query_tab.py | 854 | 26 | 票据校验/渲染/右键菜单；app.py 仍依赖其票据逻辑 |
| main_window.py | 361 | 10 | 根容器 + 标签管理；app.py 依赖 current_tab |
| settings_skin.py | 538 | 2 | 纯皮肤，连体删除 |

## 4. 59 个测试文件分簇（真实 import + 借壳方法）

分组按文件名业务域；“借壳方法”是测试通过 UI 实例调用的方法，迁时需映射到纯函数或改写。

### A. 决策模型配置/类别 B（9 文件）
`test_decision_config_merge_v13`(8) `test_decision_fallback_and_label_v22`(8) `test_decision_model_config_visibility`(5) `test_decision_model_instructions`(6) `test_decision_model_json`(19) `test_decision_model_query_method`(5) `test_decision_model_source_tag_v11`(16) `test_short_classifier_switch`(9) `test_ticket35_decision_key`(3)
借壳方法：`_rebuild_route_combo` / `_fallback_categories` / `findChild().text()`
规则真身：`settings.deep_merge` / `gateway.systemone_categories` / `load_defaults`（抽查 test_decision_model_json 前 3 个测试直接测这些，未实例化 UI）→ **多数可删 import 保留断言**。

### B. 类别卡片/类别编辑（7 文件）
`test_baseline_freeze_v21`(6) `test_category_card_create`(10) `test_category_card_delete`(11) `test_category_card_edit`(10) `test_category_editor_inline_v15`(6) `test_free_template_out_of_categories`(3) `test_model_config_visibility`(3)
借壳：`_start_edit_category` / `findChild` / `result()`；断言多为"按钮文字/卡片数量/空名警告"——**部分真 UI（可删），部分测规则（add_category/delete_category 已在 cards.py）**。

### C. 字段卡片/字段结构（4 文件）
`test_field_card_create`(13) `test_field_card_delete`(8) `test_field_card_edit`(10) `test_field_card_reorder`(8)
借壳：`_rebuild_field_cards` / `findChildren`；规则真身 `cards.bg_add_field/bg_delete_field/bg_edit_field/bg_move_field`（已纯）→ **迁到纯函数**。

### D. 规则/策略编辑（6 文件）
`test_policy_advance_inline_title_v16`(6) `test_policy_cards`(17) `test_policy_rule_edit_popup_v14`(6) `test_rule_editor_inline_v17`(8) `test_rule_inline_card_edit_v18`(10) `test_rule_residue_cleanup_v19`(7)
借壳：`_add_policy_rule`/`_delete_policy_rule`/`_flush_policy_rule`/`_on_policy_selected`；这些是 settings_dialog 里的真 UI 逻辑（规则真身 `settings.migrate_policy` + `_validate_policy` 已在 settings.py）→ **UI 交互测试删，规则断言迁**。

### E. 模板编辑/回滚/恢复（13 文件）
`test_delete_route_template_route_guard`(3) `test_derived_label_text_template_v19`(9) `test_factory_reset_confirm`(6) `test_factory_template_restore_v9`(9) `test_generic_template_v8`(14) `test_json_boxes_collapse`(14) `test_json_template_editor_v10`(15) `test_restore_button_ui_v27`(3) `test_restore_code_category_v22`(7) `test_template_edit_rollback`(4) `test_template_naming_groups_v15`(24) `test_template_route_split`(19) `test_title_selector_gap_v12`(3)
借壳：`_reload_tree`/`_load_intent`/`_flush_intent`/`_intent_by_id`/`findChild`；规则真身 `settings.restore_*/load_factory_route_templates` + `prompts.GENERIC_TEMPLATE`（抽查 test_generic_template_v8 直接测 prompts.py）→ **多数可迁/删 import，少数真 UI**。

### F. 查询方式/意图（5 文件）
`test_auto_continue_removed_v18`(5) `test_image_default_combo_move_v13`(5) `test_intent_delete_tombstone_v16`(21) `test_ocr_delete_guard_v19`(7) `test_suggest_menu`(15)
借壳：`_reload_tree`/`_rebuild_route_combo`/`set_context`；规则真身 `settings.migrate_intents` + `suggest` 模块 → 迁。

### G. 查询/渲染/票据 QueryTab+MainWindow（6 文件）
`test_clean_render_v30`(15) `test_desktop_core_v20`(7) `test_remove_domain_classifier_v21`(20) `test_studio`(27) `test_studio_fixes`(52) `test_studio_hardening`(182)
借壳：`current_tab`/`env.envelope_id`/`request_generation`/`_submit_intent`/`_fallback_categories`；**这是最硬的一组**——测的是异步回填票据/窗口行为，规则真身部分在 app.py（on_intent/on_new_tab），需先把票据校验抽成纯函数（如 `request_token(env, generation)`）再迁。test_studio_hardening 单文件 182 测试，是全项目最大回归簇。

### H. 保存按钮/可见性（6 文件）
`test_library_intro_short_v17`(3) `test_save_blocked_visibility`(5) `test_save_button_no_close_v20`(5) `test_save_button_wiring`(6) `test_unified_config`(8) `test_unified_decision_json_v14`(14)
借壳：`_flag_blocked`/`findChild`/`result()`；多为 Web 保存按钮接线（已迁 HTML），UI 测试可删、规则断言迁。

### I. 皮肤（1 文件）
`test_settings_skin`(20)：纯皮肤测试（nav/tabs/badges/qss），随 settings_skin.py 一起删。

### J. 其他（2 文件）
`test_route_attrs_on_select`(8) `test_vision_route_robustness_v18`(4)：借壳 `_rebuild_followup_options`/`findChild`，迁到 settings 规则。

## 5. 建议剥离顺序（可迁/可删判定见各簇）

| 票 | 动作 | 涉及文件 | 风险 |
|---|---|---|---|
| S0 | 端口层地基：建 `studio/legacy_ports.py`，把 app.py 用到的 QueryTab 票据校验抽成纯函数；Web 侧不改（界面零变化） | app.py 新增调用点 | 中 |
| S1 | 删运行时死链：input_host settings 模式 / input_bridge.request_settings / app.open_settings | 3 文件，零测试引用 | 低 |
| S2 | 皮肤簇：删 settings_skin.py + test_settings_skin.py | I 簇 | 低 |
| S3 | 决策模型配置簇（迁规则断言、删 UI 断言） | A 簇 9 文件 | 中 |
| S4 | 类别卡片簇 | B 簇 7 文件 | 中 |
| S5 | 字段卡片簇 | C 簇 4 文件 | 中 |
| S6 | 规则/策略簇 | D 簇 6 文件 | 中 |
| S7 | 模板编辑簇（拆两票：简单/复杂） | E 簇 13 文件 | 中-高 |
| S8 | 查询方式簇 | F 簇 5 文件 | 中 |
| S9 | 保存/可见性簇 | H 簇 6 文件 + J 簇 2 文件 | 中 |
| S10 | QueryTab/MainWindow 票据簇（依赖 S0 端口） | G 簇 6 文件 | 高 |
| S11 | 收尾：删 settings_dialog.py/query_tab.py/main_window.py（确认无引用后）+ 清 CHANGE_LEDGER | 3 文件 | 高 |
| — | theme_tokens.py **不删**（8 处共用） | — | — |

**合计约 12-13 票**（含 S7 拆两票）。每票 TDD + 全套回归；冻结账本（models/json_render/pyproject/__init__）不碰，涉及时续哈希链。

## 6. 关键不确定性（诚实标注）

- G 簇（尤其 test_studio_hardening 182 测试）迁移动作最重，取决于 S0 端口能否覆盖票据语义；若不能，可能要保留 app.py 一层薄适配。
- 各簇里"迁 vs 删"的最终判定要逐测试看断言（本地图按 import + 借壳方法 + 抽查断言推断），实做时可能有 ±2-3 个测试反转。
- 每票的测试数变化要核对全套基线，避免"删测试 = 假绿"。

## 7. 证据可复现命令

- 找引用：`grep -rl "from clipllm02.studio.\(settings_dialog\|query_tab\|main_window\|settings_skin\)" tests/`
- 规则层 Qt 依赖：AST 检查各模块顶层 import 无 PySide6
- 借壳方法：正则 `(dialog|tab|win|d|shell)\.(\w+)\(` 统计
