# 旧 QT 界面剥离地图 v2（核实版，按断言分类，不动代码）

生成 2026-12-10。扫描 tests/ 全部 .py，按真实断言而非文件名分类。HEAD=8e82e64。

## 与 v1 的关键差异（为什么重做）

- v1 第 4 节自述"按文件名业务域分组"——这违反 skill「classify by assertion, not import/filename」，是其错误根源。

- 数字口径（此前混用导致 59/64/87 三个数看着矛盾，其实都对）：
  - **59** = 引用旧 UI 类（import/出现）的文件 —— v1 记的就是这个，数目没错，错的是它"按文件名分组"的方法。
  - **55** = 其中真正实例化旧 UI（`ClassName(...)`）的文件。
  - **64** = 含决策模型关键词的文件。
  - **36** = 两者交集；**23** = 仅 UI 引用；**28** = 仅决策模型。
  - **87** = UI 引用 ∪ 决策模型关键词 = 本 v2 地图的覆盖范围（962 个测试方法）。
- v1 的错不在文件数，在分类方法（按文件名而非断言）与 3 个虚构文件名。

- v1 声称的 3 个文件名（`test_b_json_saved_v18` / `test_decision_json_feedback_v28` / `test_route_prompt_separation_v29`）在测试树中不存在，系虚构。

- v2 全部文件名来自 `os.listdir(tests/)`，逐文件读源码提取断言，不凭记忆。


## 口径说明

每个测试方法按断言性质分三类（正则粗筛 + 抽样人工核对）：

- **pure**：断言调用纯函数（load_defaults/deep_merge/apply_*/migrate_*/compose_prompt 等）、无 QWidget 属性访问 → 可直接迁到纯函数测试。

- **ui**：断言访问 widget 属性（isChecked/text/findChild/status_hint/click…）→ UI 外观/交互，旧壳退役后删。

- **other**：既无纯函数调用也无 widget 属性（多为文档/哈希/字符串契约断言）→ 需人工判断。

注意：正则只是粗筛。`other` 占比大不代表难迁，很多是测试源码字符串/文档约定；抽样核对见文末。


## 一、实例化旧 UI 的文件（55 个，必须逐方法迁/删）


| 文件 | 测试数 | pure(迁) | ui(删) | other | 实例化 |
|---|---|---|---|---|---|

| test_studio_hardening.py | 182 | 19 | 56 | 107 | SettingsDialog,QueryTab,MainWindow |

| test_studio_fixes.py | 52 | 17 | 11 | 24 | SettingsDialog,QueryTab,MainWindow |

| test_studio.py | 27 | 5 | 13 | 9 | SettingsDialog,QueryTab,MainWindow |

| test_template_naming_groups_v15.py | 24 | 1 | 12 | 11 | SettingsDialog |

| test_intent_delete_tombstone_v16.py | 21 | 2 | 6 | 13 | SettingsDialog |

| test_remove_domain_classifier_v21.py | 20 | 6 | 1 | 13 | SettingsDialog,QueryTab |

| test_decision_model_json.py | 19 | 16 | 3 | 0 | SettingsDialog |

| test_template_route_split.py | 19 | 8 | 3 | 8 | SettingsDialog |

| test_policy_cards.py | 17 | 2 | 9 | 6 | SettingsDialog |

| test_decision_model_source_tag_v11.py | 16 | 3 | 7 | 6 | SettingsDialog |

| test_json_template_editor_v10.py | 15 | 4 | 4 | 7 | SettingsDialog |

| test_suggest_menu.py | 15 | 2 | 0 | 13 | QueryTab |

| test_generic_template_v8.py | 14 | 6 | 4 | 4 | SettingsDialog |

| test_json_boxes_collapse.py | 14 | 0 | 12 | 2 | SettingsDialog |

| test_unified_decision_json_v14.py | 14 | 1 | 11 | 2 | SettingsDialog |

| test_field_card_create.py | 13 | 1 | 10 | 2 | SettingsDialog |

| test_category_card_delete.py | 11 | 0 | 11 | 0 | SettingsDialog |

| test_category_card_create.py | 10 | 0 | 7 | 3 | SettingsDialog |

| test_category_card_edit.py | 10 | 0 | 7 | 3 | SettingsDialog |

| test_field_card_edit.py | 10 | 0 | 7 | 3 | SettingsDialog |

| test_rule_inline_card_edit_v18.py | 10 | 0 | 10 | 0 | SettingsDialog |

| test_derived_label_text_template_v19.py | 9 | 0 | 1 | 8 | SettingsDialog |

| test_factory_template_restore_v9.py | 9 | 2 | 3 | 4 | SettingsDialog |

| test_decision_config_merge_v13.py | 8 | 0 | 7 | 1 | SettingsDialog |

| test_decision_fallback_and_label_v22.py | 8 | 1 | 2 | 5 | QueryTab |

| test_field_card_delete.py | 8 | 0 | 8 | 0 | SettingsDialog |

| test_field_card_reorder.py | 8 | 0 | 4 | 4 | SettingsDialog |

| test_route_attrs_on_select.py | 8 | 0 | 8 | 0 | SettingsDialog |

| test_rule_editor_inline_v17.py | 8 | 0 | 5 | 3 | SettingsDialog |

| test_unified_config.py | 8 | 6 | 0 | 2 | SettingsDialog |

| test_desktop_core_v20.py | 7 | 2 | 0 | 5 | QueryTab |

| test_ocr_delete_guard_v19.py | 7 | 1 | 2 | 4 | SettingsDialog |

| test_rule_residue_cleanup_v19.py | 7 | 0 | 7 | 0 | SettingsDialog |

| test_baseline_freeze_v21.py | 6 | 2 | 1 | 3 | SettingsDialog |

| test_category_editor_inline_v15.py | 6 | 0 | 5 | 1 | SettingsDialog |

| test_decision_model_instructions.py | 6 | 4 | 1 | 1 | SettingsDialog |

| test_factory_reset_confirm.py | 6 | 0 | 6 | 0 | SettingsDialog |

| test_policy_advance_inline_title_v16.py | 6 | 0 | 3 | 3 | SettingsDialog |

| test_policy_rule_edit_popup_v14.py | 6 | 0 | 6 | 0 | SettingsDialog |

| test_save_button_wiring.py | 6 | 0 | 5 | 1 | SettingsDialog |

| test_auto_continue_removed_v18.py | 5 | 0 | 2 | 3 | SettingsDialog |

| test_decision_model_config_visibility.py | 5 | 3 | 2 | 0 | SettingsDialog |

| test_decision_model_query_method.py | 5 | 2 | 1 | 2 | SettingsDialog |

| test_image_default_combo_move_v13.py | 5 | 0 | 3 | 2 | SettingsDialog |

| test_save_button_no_close_v20.py | 5 | 0 | 5 | 0 | SettingsDialog |

| test_save_blocked_visibility.py | 4 | 0 | 4 | 0 | SettingsDialog |

| test_template_edit_rollback.py | 4 | 1 | 0 | 3 | SettingsDialog |

| test_vision_route_robustness_v18.py | 4 | 2 | 1 | 1 | SettingsDialog |

| test_delete_route_template_route_guard.py | 3 | 0 | 3 | 0 | SettingsDialog |

| test_free_template_out_of_categories.py | 3 | 0 | 1 | 2 | SettingsDialog |

| test_library_intro_short_v17.py | 3 | 0 | 2 | 1 | SettingsDialog |

| test_model_config_visibility.py | 3 | 1 | 2 | 0 | SettingsDialog |

| test_restore_button_ui_v27.py | 3 | 0 | 3 | 0 | SettingsDialog |

| test_ticket35_decision_key.py | 3 | 2 | 1 | 0 | SettingsDialog |

| test_title_selector_gap_v12.py | 3 | 0 | 3 | 0 | SettingsDialog |


## 二、仅引用决策模型关键词、无 UI 实例化（32 个，多数已 OK 或易迁）


| 文件 | 测试数 | pure | ui | other |
|---|---|---|---|---|

| test_category_field_cards_primitives.py | 26 | 1 | 0 | 25 |

| test_clean_render_v30.py | 15 | 0 | 5 | 10 |

| test_entry_flow_skeleton.py | 14 | 3 | 0 | 11 |

| test_settings_full_expose.py | 11 | 6 | 0 | 5 |

| test_settings_web_exposure.py | 11 | 3 | 0 | 8 |

| test_decision_router.py | 10 | 6 | 0 | 4 |

| test_systemone_interface.py | 10 | 3 | 0 | 7 |

| test_chinese_ids.py | 9 | 3 | 0 | 6 |

| test_freeform_source_of_truth.py | 9 | 5 | 0 | 4 |

| test_short_classifier_switch.py | 9 | 2 | 2 | 5 |

| test_json_edit_entry.py | 8 | 3 | 0 | 5 |

| test_template_reuse_background.py | 8 | 2 | 0 | 6 |

| test_ticket38_detect.py | 8 | 0 | 3 | 5 |

| test_legacy_ports_s0.py | 7 | 0 | 0 | 7 |

| test_restore_code_category_v22.py | 7 | 3 | 0 | 4 |

| test_route_selection_persist.py | 7 | 5 | 0 | 2 |

| test_category_query_tree.py | 6 | 5 | 1 | 0 |

| test_short_judgment_integration.py | 6 | 0 | 0 | 6 |

| test_ticket38_settings.py | 6 | 4 | 0 | 2 |

| test_custom_route_field_edit.py | 5 | 4 | 0 | 1 |

| test_other_views_universal.py | 5 | 0 | 0 | 5 |

| test_decision_category_delete_chain.py | 4 | 4 | 0 | 0 |

| test_empty_template_guard.py | 4 | 2 | 0 | 2 |

| test_fill_in_blank_template.py | 4 | 1 | 0 | 3 |

| test_guidance_clean_and_order.py | 4 | 4 | 0 | 0 |

| test_new_template_no_generic_copy.py | 4 | 0 | 1 | 3 |

| test_template_text_effective.py | 4 | 3 | 0 | 1 |

| test_align_manual_paths.py | 3 | 2 | 1 | 0 |

| test_removed_decision_categories_tombstone.py | 3 | 2 | 0 | 1 |

| test_section_guidance_in_prompt.py | 3 | 2 | 1 | 0 |

| test_custom_intent_scope.py | 2 | 2 | 0 | 0 |

| test_return_slots_wiring.py | 2 | 0 | 0 | 2 |


## 三、抽样人工核对（验证分类方法）

- `test_decision_model_json.py`（19测）：16 pure + 2 边界 + 1 ui(status_hint 文字)。前 3 类直接测 load_defaults/deep_merge/systemone_categories，未实例化 UI。→ 迁。

- `test_json_boxes_collapse.py`（14测）：11 ui（折叠/展开/widget flag/哈希守卫），零业务规则。→ 整文件可删。

- `test_unified_config.py`（8测）：6 pure + 2 文档契约，widget=0。虽 import SettingsDialog 但断言不用它。→ 迁。


## 四、修正后的剥离顺序（v1 的 S3 一票被证明不可行）

- v1 把 S3「决策模型配置簇」当 9 文件一票，实际这是 64 文件 752 测试的大工程，必须按 skill「一票一垂直切片、一票一全套回归」拆。

- **S3a 样板（先做）**：`test_decision_model_json.py` —— 唯一已全文精读的文件，19 测里 16 纯规则可迁、1 纯 UI 可删、2 边界保留。用它验证「去 UI 依赖、断言原样保留」方法可行。

- S3b：其余 UI 实例化文件中 ui 占比 ≥70% 的整文件删（test_category_card_* / test_route_attrs_on_select / test_factory_reset_confirm / test_save_button_no_close_v20 等 11 个）。

- S3c：混合大文件逐方法迁（test_studio_hardening 182 / test_studio_fixes 52 等）——最硬，依赖 S0 端口。

- 皮肤簇已确认为连体（settings_skin 被 dialog import），随最终删除，不单独前置。


## 五、关键不确定性（诚实标注）

- `other` 共 435 个：正则未识别，需逐文件人工判定，可能含文档契约/哈希守卫（不可删）。

- S0 端口能否覆盖 test_studio_hardening 的 182 测票据语义未验证——这是最大风险点。

- 每票删测试数必须与全套基线 delta 精确对账（skill 第 45 行），防止「删测试=假绿」。

- theme_tokens.py 8 处共用（window_base/json_render）→ 保留，不删。
