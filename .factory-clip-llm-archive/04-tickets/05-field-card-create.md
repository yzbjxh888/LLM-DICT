# 05: 模板页 — 新增字段卡（字段库 + 自建）

**What to build:** 用户在模板页选中类别，点「＋ 新增字段」打开字段库：列出出厂 10 类用过的 54 个字段（字段名 + 中文名 + 来源类别，数据来自 `spec/builtin_settings.json` 并集与 `json_render.py:FIELD_LABELS`），点一下即加入该类别；也允许自建字段（字段名 + 标题 + 读者问说明）。加入后 `fields` 与 `sections` 同序同集合。

**Blocked by:** 01（已 done）

**Status:** done

- [x] 字段库列出全部出厂字段，中文名与来源类别来自实测数据，无编造
- [x] 字段库可筛选/点选，选中即加入草稿；取消零改动
- [x] 自建字段可填字段名/标题/读者问，空字段名或重复→⚠不写盘
- [x] 新增后该类别 `fields` 与 `sections` 同序同集合，请求组装按新字段发写作要求

## 实现落点

- 新增 `src/clipllm02/studio/field_library.py` 的 `factory_field_library()`：
  从 `spec/builtin_settings.json` 的 routes.fields 取并集（实测 54），
  中文名取 `json_render.FIELD_LABELS`，来源类别由同一份 spec 反推，
  字段 id 排序、不硬编码任何字段。
- `src/clipllm02/studio/settings_dialog.py` 模板页：字段卡列表、＋新增字段 /
  ＋自建字段、字段库（可筛选列表 + 取消）、自建表单（字段名 / 显示标题 /
  读者问 + 确定 / 取消）与常驻⚠；切换类别时按当前路由重建卡片。
- 新增 `_rebuild_field_cards` / `_open_field_library` / `_filter_field_library` /
  `_pick_library_field` / `_open_custom_field` / `_cancel_field_panels` /
  `_confirm_custom_field` / `_apply_field_add`；写入统一复用票据 01 的
  `cards.add_field`，失败只显示⚠，取消零改动，右下角全局确定才写盘。
- 出厂数据里 `title` 在 `fields` 中但无 section；为满足契约「同序同集合」，
  在候选副本上补 `【标题】`（`_writing_requirement` 剥成空串，不产生额外写作要求），
  校验失败时原草稿一字不改；不是改冻结的 prompts.py / json_render.py。
- 字段卡变更后同步刷新路由 JSON 编辑区，避免旧 JSON 覆盖新字段。

## RED → GREEN 证据

- 闸门文件：`tests/test_field_card_create.py`，13 个用例（库数据 3 项：54 字段、
  中文名/来源实测、id 唯一有序；UI 10 项：按钮/卡片、54 项库、筛选、取消、
  点选入草稿、三个 Blocked、取消零改动、compose_prompt、写盘时机）。
- RED：`.venv/bin/python -m pytest -q --tb=line tests/test_field_card_create.py`
  → `13 failed / 0 passed`，数据闸门具名失败 `field_library must exist`，
  UI 闸门具名失败 `missing button: addFieldButton/customFieldButton`。
- GREEN：同一命令 `13 passed in 1.64s`。
- 修正两处测试自身错误（都是测试问题，不放宽实现）：原选的 `iupac` 只在
  FIELD_LABELS 里、并不在出厂 54 字段中，改用实测字段 `phonetic`；
  取消用例误点确定，改为只填字段不提交。
- 请求组装闸门用真实 `zh.legacy` 意图（prompt_override 为空）调
  `compose_prompt`，断言 `【字段写作要求（按此顺序）】`、新字段 id、
  `读者问` 正文与 `ComposedPrompt.fields` 全部到位；冻结的 prompts.py 未改。

## 全量验证

- 命令：`cd /home/zhang/Vault/Code/clip-llm0.2-dev-workbuddy && .venv/bin/python -m pytest -q 2>/dev/null`
- 起始（票据 04 后）：`9 failed, 1008 passed, 177 subtests`
- 完成（本票后）：`9 failed, 1021 passed, 177 subtests passed in 92.68s`
- 失败数持平 9，passed 增加 13（= 本票闸门数），无新增失败；9 项失败与交接基线
  同名同因：`test_baseline.py` 六项、`test_decision_fallback_and_label_v22.py` 一项、
  `test_decision_model_instructions.py` 一项、`test_unified_config.py` 一项。
- 冻结区核对：settings.py / prompts.py / json_render.py / app.py / pyproject.toml /
  `__init__.py` sha256 与 `baseline-values.txt` 逐个相同；真实用户配置 sha256 仍为
  `b01389b0…eb1`；`scripts/build_deb.sh` 无改动；HEAD 仍为 `6a2db33`。
- 未 commit、未 push、未制作 deb。
