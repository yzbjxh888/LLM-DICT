# 02: 拦截页 — 新增类别卡

**What to build:** 用户在拦截页点「＋ 新增类别」，填类别名与判别描述，点确定后：磁盘配置多一个类别，且派生出对应通用提示词模板与查询方式（现行派生链），设置页卡片即时出现。全程无手改 JSON。

**Blocked by:** 01（已 done）

**Status:** done

- [x] 「＋ 新增类别」按钮可见可点（默认态）
- [x] 类别名为空或重复时显示⚠且不写盘（Blocked 态）
- [x] 判别描述为空时显示⚠且不写盘
- [x] 确定后 `decision_model_categories`、routes、route_prompts、intents 数量同步 +1（实测断言）
- [x] 取消零改动；新增卡片可 Tab 聚焦

## 实现落点

- `src/clipllm02/studio/settings_dialog.py` 拦截页：新增类别卡列表（10 张出厂卡）、
  `addCategoryButton`、行内编辑器（类别名 / 判别描述 / 确定 / 取消）与常驻 ⚠ 标签。
- 新增 `_rebuild_category_cards` / `_start_add_category` / `_cancel_add_category` /
  `_confirm_add_category`；`_confirm_add_category` 调票据 01 的 `cards.add_category`
  做本地闸门与派生，失败只写 ⚠，不写盘；成功只改内存草稿，右下角「确定」才落盘。
- 保留既有平铺 JSON 框作为兼容入口，`_apply_decision_model_json` 成功后同步重建卡片，
  两页数据同源。
- 卡片 QWidget 设 `Qt.StrongFocus`，名称/描述 QLabel 带 accessibleName。
- 项目 `AGENTS.md` 的 impact 已对 `_build_policy`（LOW）、`_apply_decision_model_json`
  （LOW）执行；未改 `_apply`，未碰冻结文件与打包链。

## RED → GREEN 证据

- 闸门文件：`tests/test_category_card_create.py`，10 个用例（默认态、10 张卡、
  三个 Blocked、键入不改数据、取消零改动、四项计数 +1、磁盘写盘时机、Tab 聚焦）。
- RED：`.venv/bin/python -m pytest -q --tb=line tests/test_category_card_create.py`
  → `10 failed / 0 passed`，失败原因为具名断言 `missing button: addCategoryButton`
  或 `0 != 10`；修掉两处测试自身问题（漏 import QDialog、空列表 IndexError 改具名断言）
  后仍为具名 RED。
- GREEN：同一命令 `10 passed in 1.50s`。
- 闸门防呆：`test_confirm_does_not_write_disk_until_global_ok` 先在临时 XDG 配置目录
  断言卡片确定后配置文件不存在，再点全局确定，实测磁盘四项计数 +1。

## 中途回归及修复

- 首次全量为 `10 failed`：新增控件插在「决策模型配置」标题与总说明之间，触发
  `test_decision_config_merge_v13.py::TestMergedBlockStructure::test_general_note_sits_at_top_before_editor`
  （`4 != 1`，总说明必须紧贴标题）。
- 修复：把整块类别卡 UI 移到 JSON 编辑框/派生按钮之后、「拦截规则」之前，
  没有改旧测试、没有删旧断言。复测
  `tests/test_category_card_create.py tests/test_decision_config_merge_v13.py`
  → `18 passed`，之后全量回到 9 failed。

## 全量验证

- 命令：`cd /home/zhang/Vault/Code/clip-llm0.2-dev-workbuddy && .venv/bin/python -m pytest -q 2>/dev/null`
- 起始（票据 01 完成后）：`9 failed, 977 passed, 177 subtests`
- 完成（本票后）：`9 failed, 987 passed, 177 subtests passed in 96.32s`
- 失败数持平 9，passed 增加 10（= 本票闸门数），9 项失败与交接基线同名同因：
  `test_baseline.py` 六项、`test_decision_fallback_and_label_v22.py` 一项、
  `test_decision_model_instructions.py` 一项、`test_unified_config.py` 一项。
- 冻结区核对：settings.py / prompts.py / json_render.py / app.py / pyproject.toml /
  `__init__.py` sha256 与 `baseline-values.txt` 逐个相同；真实用户配置 sha256 仍为
  `b01389b0…eb1`；`scripts/build_deb.sh` 无改动；HEAD 仍为 `6a2db33`。
- 未 commit、未 push、未制作 deb。
