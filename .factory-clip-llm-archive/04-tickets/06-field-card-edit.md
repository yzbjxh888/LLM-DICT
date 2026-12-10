# 06: 模板页 — 编辑字段卡（标题与读者问）

**What to build:** 用户点字段卡编辑【显示标题】与「读者问：…」说明，确定后：结果页标题跟随【】内文字（占位文案自动过滤），发给模型的是纯「读者问」要求，不夹带【】包装。新旧格式（读者问式 / 注释式）都兼容。

**Blocked by:** 05（已 done）

**Status:** done

- [x] 编辑标题/读者问后底部「确定」可点，取消零改动
- [x] 标题改为【它是什么】后结果页显示该标题；占位文案被过滤不显示
- [x] 请求正文含纯「读者问：…」要求，不含【】与旧「注释：」包装
- [x] 旧的「（注释：…）」模板仍可编辑且正常发请求，不失效

## 实现落点

- `src/clipllm02/studio/settings_dialog.py`：每张字段卡新增「编辑」按钮
  （objectName `fieldCardEdit`，accessibleName「编辑字段 X」）与独立编辑面板
  `fieldEditEditor`（显示标题 / 读者问说明 + 确定 / 取消）。
- 新增 `_split_section_text` / `_start_edit_field` / `_confirm_edit_field`：
  兼容 `【标题】读者问：…`、`【标题】（注释：…）` 与出厂的 `💡【读者问…】…`
  三种文本形态；保存走票据 01 的 `cards.edit_field`，空标题只显示⚠不写盘，
  取消零改动，右下角全局确定才写盘；字段卡变更后同步刷新路由 JSON 编辑区。
- 把票据 05 的候选副本归一化提成 `_normalized_field_candidate`，新增与编辑
  共用（补 `title` 的中性 section，保持 `fields` / `sections` 同序同集合）；
  原草稿在校验失败时一字不改。
- 冻结文件 `prompts.py` / `json_render.py` 一行未改：结果页标题用既有
  `section_label_map` 实测，请求正文用既有 `compose_prompt` 实测。

## RED → GREEN 证据

- 闸门文件：`tests/test_field_card_edit.py`，10 个用例（编辑按钮/预填/OK 可点、
  卡与两表更新、取消零改动、空标题 Blocked、标题跟随、占位过滤、
  纯读者问进请求、旧注释格式可编辑、写盘时机）。
- RED：`.venv/bin/python -m pytest -q --tb=line tests/test_field_card_edit.py`
  → `10 failed / 0 passed`，统一具名失败 `no 编辑 button on field card definition` /
  `field card is missing 编辑 button`。
- GREEN：同一命令（连同票据 05 闸门一起）`23 passed in 3.12s`。
- 一处测试修正（非实现放宽）：卡片按契约显示 `【标题】读者问：…` 整段，
  原断言误要求卡片列表里出现裸标题，改为断言详情行含 `【标题】` 与问题正文。
- 请求断言限定在 `【字段写作要求（按此顺序）】` 区块内目标字段那一行，
  避免主 prompt 自带的【】造成假失败；断言该行无【】、无「注释：」、无标题包装。
- 出厂 spec 中没有 `（注释：…）` 字段，旧格式用例在草稿中注入该文本后
  走真实编辑流程验证，未编造出厂数据。

## 全量验证

- 命令：`cd /home/zhang/Vault/Code/clip-llm0.2-dev-workbuddy && .venv/bin/python -m pytest -q 2>/dev/null`
- 起始（票据 05 后）：`9 failed, 1021 passed, 177 subtests`
- 完成（本票后）：`9 failed, 1031 passed, 177 subtests passed in 113.21s`
- 失败数持平 9，passed 增加 10（= 本票闸门数），无新增失败；9 项失败与交接基线
  同名同因：`test_baseline.py` 六项、`test_decision_fallback_and_label_v22.py` 一项、
  `test_decision_model_instructions.py` 一项、`test_unified_config.py` 一项。
- 冻结区核对：settings.py / prompts.py / json_render.py / app.py / pyproject.toml /
  `__init__.py` sha256 与 `baseline-values.txt` 逐个相同；真实用户配置 sha256 仍为
  `b01389b0…eb1`；`scripts/build_deb.sh` 无改动；HEAD 仍为 `6a2db33`。
- 未 commit、未 push、未制作 deb。
