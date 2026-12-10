# 01: S2 门禁与卡片操作数据原语

**What to build:** 在动任何 UI 之前，先把 `.factory/02-contract/category-field-cards.md` 的门禁与数据原语做实：打开设置与保存一次，行为与改动前完全一致（回归基线）；数据层具备「类别增/删/改」与「字段增/删/改/排序」的纯函数，且字段卡的任何改动会自动重写该类别的 `fields` 与 `sections`，不再依赖手改两份清单。

**Blocked by:** None（can start immediately）

**Status:** done

- [x] 全量 pytest 基线为 `9 failed, 951 passed, 177 subtests`（改动前既有失败数，不多不少）
- [x] 契约 `.factory/02-contract/category-field-cards.md` 的六态/冻结区/触发时机逐条核对，未决项为零
- [x] 数据原语有红绿测试：类别增/删/改、字段增/删/改/上下移
- [x] 字段增删/排序后，该类别 `fields` 与 `sections` 同序同集合（用实测断言，不看注释）
- [x] 标题提取/占位过滤沿用 `json_render.py`，本票不改它

## 实现落点

- 新增 `src/clipllm02/cards.py`（纯函数，无 UI / 无写盘 / 无网络）：
  `add_category` / `edit_category` / `delete_category`；
  `add_field` / `edit_field` / `delete_field` / `move_field`；
  统一 `CardValidationError` 作为契约 §3 的本地闸门失败信号。
- 类别增删沿用冻结的 `sync_decision_model_templates` 做下游派生；出厂类别删除写
  `removed_decision_categories` 墓碑，防止 `deep_merge` 复活；`通用解析` 拒绝删除。
- 字段的全部写操作走唯一 `_rewrite` 出口：`sections` 严格跟随 `fields` 的键集合与顺序，
  不残留孤儿 section；空「读者问」允许，只写 `【标题】`。
- 未导出到 `clipllm02/__init__.py`，未改任何既有函数/类；冻结文件哈希逐个不变。

## RED → GREEN 证据

- 闸门文件：`tests/test_category_field_cards_primitives.py`，26 个用例，每个验收行为一个。
- RED（模块尚不存在）：`.venv/bin/python -m pytest -q --tb=line tests/test_category_field_cards_primitives.py`
  → `26 failed`，失败原因统一为具名断言 `clipllm02.cards must exist for ticket 01 primitives`，
  `PASSED` 0 项；无 ImportError / 拼写错误型RED。
- GREEN（实现后同一命令）：`26 passed in 0.06s`。
- 闸门防呆：断言逐字段比对 `list(sections) == fields` 且检查返回值不是入参别名；
  输入用 `copy.deepcopy` 前后比对证明纯函数无原地修改。
- 一处测试修正（非实现放宽）：新增类别的派生通用模板 `fields` 含 `title` 而 `sections` 不含，
  原断言把「派生路由两清单完全同序」写成了验收项；契约只对**字段卡操作**要求同序同集合，
  故改为断言派生 sections 是 fields 的子集，字段同序仍由 7 个字段闸门独立保证。

## 全量验证

- 命令：`cd /home/zhang/Vault/Code/clip-llm0.2-dev-workbuddy && .venv/bin/python -m pytest -q 2>/dev/null`
- 基线（任何改动前）：`9 failed, 951 passed, 177 subtests passed in 95.85s`
- 完成（本票后）：`9 failed, 977 passed, 177 subtests passed in 86.70s`
- 失败数持平 9，passed 增加 26（= 新增闸门数），无新增失败。
- 9 项失败逐条核对，与基线同名、同因，均为改动前遗留的旧队列制品缺失：
  1. `test_baseline.py::test_baseline_record_exists_with_all_three_sections`
  2. `test_baseline.py::test_target_paths_match_reality`
  3. `test_baseline.py::test_package_modules_are_real`
  4. `test_baseline.py::test_regression_assertions_reference_real_test_methods`
  5. `test_baseline.py::test_success_criteria_have_independently_executable_commands`
  6. `test_baseline.py::test_baseline_records_src_untouched_at_ticket_01`
  7. `test_decision_fallback_and_label_v22.py::TestDocsSyncedToFallback::test_docs_readme_and_spec_carry_v22_contract`
  8. `test_decision_model_instructions.py::TestSchemaField::test_schema_declares_instructions_field`
  9. `test_unified_config.py::TestT040PlanFinalAcceptance::test_plan_has_complexity_tracking_and_final_result`
- 冻结区核对：settings.py / prompts.py / json_render.py / app.py / settings_dialog.py /
  pyproject.toml / `__init__.py` 的 sha256 与 `baseline-values.txt` 逐个相同；
  `scripts/build_deb.sh` 无改动；真实用户配置 sha256 仍为 `b01389b0…eb1`。
- 项目 `AGENTS.md` 要求的 impact 分析已对 `sync_decision_model_templates` 执行（risk LOW，
  3 impacted，2 processes）；本票未修改任何既有函数/类，不需 detect-changes（不 commit）。
