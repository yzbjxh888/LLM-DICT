# 08: 模板页 — 字段卡排序（上移/下移）

**What to build:** 用户点字段卡的上移/下移，确定后：编辑框显示顺序、发给模型的字段写作要求顺序、结果页标题顺序三者一致（修复此前「模板顺序与返回顺序不一致」的问题）。

**Blocked by:** 05（已 done）

**Status:** done

- [x] 每张卡有上移/下移按钮，首/尾卡对应方向禁用
- [x] 排序后 `fields` 顺序更新，`sections` 编辑框展示同序
- [x] composed prompt 的字段写作要求顺序与 `fields` 一致（实测断言）
- [x] 结果页标题顺序与 `fields` 一致

## 实现落点

- `src/clipllm02/studio/settings_dialog.py`：每张字段卡新增「上移」「下移」按钮
  （objectName `fieldCardUp` / `fieldCardDown`，带 accessibleName）；首卡上移、
  尾卡下移禁用并带原因 tooltip；点击边界按钮无副作用。
- 新增 `_move_field_card`：候选副本先做中性 section 归一化，再走票据 01 的
  `cards.move_field`；更新草稿、重建卡片、同步刷新路由 JSON 编辑区；
  右下角全局确定才写盘。
- 冻结文件未改：`route_template_json`（既有按 fields 排 sections）、
  `compose_prompt`（既有按 fields 顺序发写作要求）、`render_json_result`
  （既有按返回 JSON 的键顺序画标题）都只被实测，没有被修改。

## RED → GREEN 证据

- 闸门文件：`tests/test_field_card_reorder.py`，8 个用例（按钮与边界禁用、上移、
  下移、边界空操作、编辑框同序、写作要求同序、结果页标题同序、写盘时机）。
- RED：`.venv/bin/python -m pytest -q --tb=line tests/test_field_card_reorder.py`
  → `8 failed / 0 passed`，统一具名失败 `no fieldCardUp on field card ...` /
  `card missing fieldCardUp`。
- GREEN：同一命令 `8 passed`；连同票据 01–07 的卡片闸门一起复测
  `70 passed in 10.39s`。
- 写作要求顺序断言限定在 `【字段写作要求（按此顺序）】` 区块，按 fields 过滤
  （`title` 的中性 section 剥成空串，本就不产生写作要求），实测顺序与 fields 一致。
- 结果页断言用真实 `render_json_result`：先按新 fields 顺序构造模型返回 JSON，
  再用 `section_label_map` 传入模板标题，断言 HTML 里三个顺序标记的出现位置递增；
  不改渲染逻辑，也未编造出厂字段。

## 全量验证

- 命令：`cd /home/zhang/Vault/Code/clip-llm0.2-dev-workbuddy && .venv/bin/python -m pytest -q 2>/dev/null`
- 起始（票据 07 后）：`9 failed, 1039 passed, 177 subtests`
- 完成（本票后）：`9 failed, 1047 passed, 177 subtests passed in 119.75s`
- 失败数持平 9，passed 增加 8（= 本票闸门数），无新增失败；9 项失败与交接基线
  同名同因：`test_baseline.py` 六项、`test_decision_fallback_and_label_v22.py` 一项、
  `test_decision_model_instructions.py` 一项、`test_unified_config.py` 一项。
- 冻结区核对：settings.py / prompts.py / json_render.py / app.py / pyproject.toml /
  `__init__.py` sha256 与 `baseline-values.txt` 逐个相同；真实用户配置 sha256 仍为
  `b01389b0…eb1`；`scripts/build_deb.sh` 无改动；HEAD 仍为 `6a2db33`。
- 未 commit、未 push、未制作 deb。
