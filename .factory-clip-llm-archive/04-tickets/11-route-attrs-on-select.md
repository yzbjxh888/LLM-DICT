# 11: 提示词模板属性区「选中后才显示」

**What to build:** 打开设置的「提示词模板」页时，下拉框停在「请选择模板」，下面那块属性区（字段卡、＋新增/自建字段、显示名、高级设置）整块看不见；用户点选一条模板后，这块才显示且内容属于那条模板；切回「请选择」又隐藏。外观与展开态行为不变，所有编辑/保存照旧。

**Blocked by:** None（can start immediately）

**Status:** done

- [x] 写代码前已用 vision_analyze 打开 `.factory/05-reference/ui-route-selection/before-route-attrs-always-visible.png`
- [x] 下拉框插入「请选择模板」占位项（data=None），无有效选中时停在占位项
- [x] 属性区包进容器 widget，只切 `setVisible(bool(route_id))`，未选中整块隐藏
- [x] `_load_route_prompt` 在 `not route_id` 时隐藏属性区（不动数据草稿），有 rid 时显示
- [x] 选中一条模板后属性区显示且内容正确；切回「请选择」再隐藏，无报错、无误 dirty
- [x] 选中态下新增字段/自建字段/改名/高级设置折叠/保存全部照旧生效；`textChanged`/`setPlainText`/`blockSignals`/保存派生链一行未动
- [x] 票据 10 的高级设置默认收起保持，未改动
- [x] TDD RED→GREEN；全量 pytest `9 failed, 1066 passed, 183 subtests` 不退化
- [x] 冻结文件（settings/prompts/json_render/app/pyproject/__init__）哈希与基线相同；本票只改 `settings_dialog.py`
- [x] 真实配置 sha256 探针前后一致，未打印密钥

> 本轮只做这一张图这一问题。「尽量不占用那么大布局」是下一张图的事，不要提前合并。

## 验证记录（2026-12-01，superpowers）

### 截图门禁
- `vision_analyze` 打开 `.factory/05-reference/ui-route-selection/before-route-attrs-always-visible.png` 的降采样 RGB/JPEG 副本（1290×268 → 1100×228；原图未改动）。
- 读到的现状字面量：`+ 新增字段`、`+ 自建字段`、`至少保留 1 个字段；仅剩 1 个时删除按钮禁用。`、`显示名`、`LaTeX 公式`、`高级设置 ▸（展开模板 JSON）`；属性区在无模板选择时整块可见。

### 前置与备份
- 备份 `~/.hermes/skills/.curator_backups/clip-ui-feedback-20261201-b/`：`gzip -t` 两个归档均 OK；`source.tar.gz` 含源码树、`user-config.tar.gz` 含 `./settings.json`；stat 3686621/195281 字节，2026-12-01 14:27:23 +0800。
- 改动前 6 个冻结文件哈希逐一等于归档副本；真实配置 sha256 `156e1c49ba9103bc836fe160cbf6da8dc00cd36ab514fc2c1a9240cd053613dd` 等于归档内 settings.json。
- 改动前 `settings_dialog.py` sha256 `e01aac452f842bd49462c995a45f6776f5fb41dce6044513d87d0d0dc5494fd8`，与 CHANGE §二 的 `e01aac45…5494fd8` 一致。

### 编辑前风险告知（项目 AGENTS.md 要求）
- GitNexus `impact _load_route_prompt --direction upstream`：`risk: HIGH`，direct 3，影响 `__init__`/`_apply`/`_save_route_prompt` 三条流程；`_rebuild_route_combo`：HIGH，direct 5，同类流程；`_build_prompts`：LOW，direct 1。均为 `epistemic: exact`。改动严格限于这两个方法 + `_build_prompts` 的容器接线。

### TDD
- 新增闸门 `tests/test_route_attrs_on_select.py`（8 项）。
- RED（`.venv/bin/python -m pytest -v tests/test_route_attrs_on_select.py`，4 failed / 2 passed）：
  - `test_placeholder_is_default_selection_with_no_route_data` → `'—— 文本模板（分类器判定）——' != '请选择模板'`
  - `test_all_attribute_controls_share_one_hidden_container` / `test_header_stays_visible_while_attribute_block_is_hidden` / `test_select_shows_content_then_placeholder_hides_without_draft_change` → `缺少属性区容器 routeAttributePanel（票据11）`
  - 两项回归守卫（高级设置默认收起、选中态自建字段并保存）按设计 GREEN at RED。
- GREEN：仅改 `settings_dialog.py`（容器 objectName=`routeAttributePanel`；占位项 `请选择模板`/data=None 置首；`setVisible(bool(route_id))`；当前 rid 失效回占位项）。闸门 6/6 通过；补入字段库新增与改名两项 offscreen 守卫后 8/8 通过。
- 反证（每次临时改坏一处 → 跑闸门 → 字节级还原；源文件 sha 每次均回到 `6ac3c7489a5da09c286b457f412b6db40ba50b5d244fbdca1dc896cb3809facd`）：
  - 去掉占位项 → 占位闸门失败（并连带容器/往返闸门）；
  - `panel.setVisible(True)` → 容器隐藏闸门 + 往返闸门失败；
  - 把 `field_cards` 移出容器 → 成员闸门 + 往返闸门失败；
  - 隐藏 `route_combo` → 固定头部守卫失败；
  - 断开 `customFieldOk` → 自建字段保存守卫失败；
  - 高级设置默认 `setChecked(True)` → 票据10 守卫失败；
  - 断开字段库 `itemClicked` → 字段库新增守卫失败；
  - 断开 `route_label_edit.textChanged` → 改名同步守卫失败。
  - `grep -rn '__T11_BREAK' src tests` → 0 命中（exit 1）。

### 全量套件（`.venv/bin/python -m pytest -q 2>/dev/null`）
- 改动前：`9 failed, 1066 passed, 183 subtests passed in 115.73s`，exit 1。
- 改动后（最终 bare 运行）：`9 failed, 1074 passed, 183 subtests passed in 110.05s`，exit 1；passed +8，failed 不变。
- 9 项既有失败逐一相同：`tests/test_baseline.py` 6 项（指向不存在的 `~/.hermes/workspace/.factory/04-tickets/01-baseline.json`，属旧队列陈旧闸门）、`tests/test_decision_fallback_and_label_v22.py::TestDocsSyncedToFallback::test_docs_readme_and_spec_carry_v22_contract`、`tests/test_decision_model_instructions.py::TestSchemaField::test_schema_declares_instructions_field`、`tests/test_unified_config.py::TestT040PlanFinalAcceptance::test_plan_has_complexity_tracking_and_final_result`。未修改或伪造这些制品来降低计数。

### 收尾探针
- 6 个冻结文件哈希仍为 `61a7d82d…29cc8` / `54e288fd…9413` / `18e64755…168eb` / `c73e7a34…aff9` / `d0fbd6d2…c5221` / `2c400357…0ef72`，与本票备份逐一相同。
- 真实配置 sha256 仍为 `156e1c49…613dd`，未打印密钥。
- 生产树仅 `settings_dialog.py` 被本票改动（最终 sha `6ac3c7489a5da09c286b457f412b6db40ba50b5d244fbdca1dc896cb3809facd`）；新增测试文件 `tests/test_route_attrs_on_select.py`。其余 uncommitted 文件为先前票据的既有基线，未触碰。
- 未 commit、未 push、未做 deb；只处理这一张图，未合并「压缩布局」。
