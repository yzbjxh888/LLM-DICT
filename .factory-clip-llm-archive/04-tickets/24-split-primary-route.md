# 24: 拆开主路由与提示词模板来源（template_route）

**What to build:** 主路由只决定查询方式归到哪个类别标签下；提示词模板来源独立可选。新增 template_route 字段，向后兼容——老配置自动 = primary_route，行为零变化，用户主动改模板下拉时才分离。

**Blocked by:** None（can start immediately）

**Status:** done

- [x] 已读 `.factory/00-decisions/CHANGE-2026-12-03-split-primary-route.md` 和 HANDOFF；理解 12 个无 override 意图靠 primary_route 兜底、必须零回归
- [x] `models.py`：IntentOption 加 `template_route: str | None`，as_dict / from_dict 带上
- [x] `settings.py`：升级时为无 template_route 的意图补 `template_route = primary_route`；保存校验 template_route 指向存在的 route
- [x] `prompts.py:236-250`：compose_prompt 用 `template_route or primary_route` 取 primary（prompt/fields/sections/query_type 全走它）
- [x] `settings_dialog.py:656` 附近：「主路由（提示词来源）」拆成「类别归属」(primary_route) +「提示词模板」(template_route) 两个下拉；_flush_intent 写两个字段、_load_intent 回填两个
- [x] 不动：is_vision_intent / 菜单分组(policy/suggest) / 拦截 / 缓存 / 墓碑 / includes——它们继续用 primary_route（全部有具名回归门 + 反证）
- [x] TDD：门1 兼容（老配置零回归、逐字一致）→ 门2 拆分（A 类别下用 B 模板）→ 门3 图片不受影响；RED→GREEN→反证→还原 sha 一致
- [x] 全量 pytest 不退化（实测基线 part1 8 failed/428 passed + part2 8 failed/720 passed；失败为外部配置漂移/缺快照与本票无关的长期门，与本票无关。最终 part1 8/428、part2 8/739 = 基线 + 19 新门，失败名单逐条相同）
- [x] 冻结哈希门同步（models/settings/prompts/settings_dialog 期望值更新，断言不动）
- [x] 备份改动前源码+配置；叠加在已有的 0.2.59 未提交修复之上，不覆盖；未 commit/push/打包

## 实现摘要

- `models.py`：`IntentOption.template_route` 字段；`from_dict` 老配置回退 primary_route；`as_dict` 输出该字段。
- `settings.py`：`migrate_template_routes()` 幂等补字段（排在视觉路由迁移之后，取最终 primary_route）；`_validate_intents()` 校验 template_route 必须存在；`_derived_query_method()` 新派生方式带该字段；旧 id 迁移与路由改名同步搬 template_route。
- `studio/config.py`：`load_config()` 把迁移折进 `changed` 谓词，升级随正常写盘持久化；二次加载幂等。**未 bump CONFIG_VERSION**（仍为 14）——已有票据硬编码断言版本 14，bump 会制造与本票无关的门失败；改用独立迁移布尔量。
- `prompts.py`：`template_route_id = intent.template_route or intent.primary_route`，route_prompts / main_prompt / fields / sections / query_type 全走它；free_input_only 早退仍用 primary_route。
- `studio/settings_dialog.py`：一个下拉拆为「类别归属」+「提示词模板」；两个下拉共用模板选项池（图片方式仅图片模板）；`_flush_intent`/`_load_intent`/`_set_editor_enabled`/`_add_intent` 全部覆盖两个字段；`_reload_tree`、followup、视觉判定继续按 primary_route。
- `cards.py`：路由改名同步搬 template_route（全量套件发现并单独 RED 修复，否则改名后保存校验误拦）。

## TDD 证据

新门文件：`tests/test_template_route_split.py`（19 tests）+ 基线快照 `tests/_template_route_golden.py`（改造前逐字哈希）。

- RED（门1）：`test_old_config_backfills_template_route_from_primary_route`（缺字段，具名）、`test_field_survives_as_dict_from_dict_roundtrip`（缺字段）；`test_no_override_prompts_are_byte_identical_to_pre_change` 为设计上的 GREEN-at-RED 回归门。
- RED（门2）：拆分 prompt/fields/query_type、用户编辑模板、保存校验（SUBFAILED）、派生方式字段、UI 两个下拉标签/回填/新建意图，共 7 项具名失败；菜单分组门 GREEN-at-RED。
- RED（门3，全为 GREEN-at-RED 回归门，逐条反证）：图片兜底、视觉判定忽略 template_route、图片提示词字节、图片下拉池。
- RED（改名，全量套件发现）：`test_rename_does_not_write_disk_until_global_ok` 由 Accepted 变 Rejected → 新增 3 条改名门，先 RED 再修。

反证（每个门临时破坏具体生产行 → 具名失败 → 字节级还原 sha 一致 → 临时标记 grep 0 命中）：
- models from_dict 回退 → 2 门失败；settings 迁移调用 → 兜底门失败；config `changed` 谓词 → 持久化门失败；prompts 模板查找 → 逐字门失败。
- prompts 忽略 template_route → 2 拆分门失败；prompts 常量查找 → 逐字门 + 拆分门失败；保存校验删除 → 校验门 SUBFAILED；派生字段删除 → 派生门失败。
- dialog 标签/flush/load/新建意图 → 各自具名失败；`_reload_tree` 改用 template_route → 菜单分组门失败。
- `is_vision_intent` 改用 template_route → 视觉门失败；兜底跳过 image.* → 图片兜底门失败；图片下拉取消 image_only → 图片下拉门失败；查询类型破坏 → 图片字节门失败。
- cards/settings 改名不再搬 template_route → 3 条改名门各自失败。
- 反证过程中发现两条弱门（`image.ocr` 的 id 前缀掩盖视觉判定、模型层回退掩盖原始 dict 漏迁移），已按规则修门后重跑同一反证，均产生预期具名失败。

## 验证（真实执行）

- 备份：`~/.hermes/skills/.curator_backups/clip-ticket24-20261203-124841/`（source.tar.gz gzip -t OK、关键文件在包内、real-settings.json 133210 B；git HEAD/status/哈希清单）。
- 命令（项目 venv `.venv/bin/python`，两段拆分）：
  - `xargs -a clip_part1_files.txt .venv/bin/python -m pytest -q --disable-warnings`
  - `xargs -a clip_part2_files.txt .venv/bin/python -m pytest -q --disable-warnings`
  - `.venv/bin/python -m pytest -q --disable-warnings tests/test_template_route_split.py`
  - `.venv/bin/python -m pytest -q --disable-warnings tests/test_json_boxes_collapse.py::TestFrozenArtifacts`
- 基线（改动前实测）：part1 `8 failed/428 passed/130 subtests`；part2 `8 failed/720 passed/53 subtests`。
- 最终：part1 `8 failed/428 passed/132 subtests`（+2 subtests 来自冻结门新增 2 个纳管文件）；part2 `8 failed/739 passed/55 subtests`（+19 passed/+2 subtests 恰为新门文件）。失败名单与基线逐条相同，无新增回归。
- 交接文档写的 part2 基线 `3 failed/725 passed` 与本次实测不符：多出的 5 项全在 `test_ocr_label_v23.py`，因 pruned scratch 快照 `ocr-label-before.json` 缺失；该快照属更早票据，未擅自补造或改真实配置，只如实记录为外部漂移。
- 冻结门：`1 passed, 8 subtests passed`；只改 FROZEN_HASHES 字典（settings/prompts 刷新，models/settings_dialog 新纳入），断言逻辑未动；0.2.59 的 json_render/pyproject/__init__ 期望值保留。
- 真实配置：sha256 `a3a9600675ec...54c6e`、size `133210`、mtime 与开工前一致，全程未改写。
- 0.2.59 未提交修复：json_render 空 dict/空 list 修复与 cards `_require_route` 修复均原样保留。
- 未 commit / push / 打包。
