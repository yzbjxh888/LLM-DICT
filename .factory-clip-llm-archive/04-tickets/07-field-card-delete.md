# 07: 模板页 — 删除字段卡（二次确认）

**What to build:** 用户点字段卡的删除，弹确认框列明将删除的字段；取消零改动，确认后该字段从 `fields` 与 `sections` 同步移除，输出契约与请求不再包含它。最后一个字段不可删（至少保留 1 个），禁用并说明原因。

**Blocked by:** 05（已 done）

**Status:** done

- [x] 删除字段弹二次确认，列明字段名；取消零改动
- [x] 确认后 `fields` 与 `sections` 同步移除，输出契约字段范围同步减少
- [x] 发给模型的写作要求不再含被删字段
- [x] 仅剩 1 个字段时删除按钮禁用并说明「至少保留 1 个」

## 实现落点

- `src/clipllm02/studio/settings_dialog.py`：每张字段卡新增「删除」按钮
  （objectName `fieldCardDelete`，accessibleName「删除字段 X」）；仅剩 1 个字段时
  按钮禁用、tooltip 与常驻 QLabel（`fieldCardDisabledHint`）写明「至少保留 1 个」，
  点击无效。
- 复用票据 04 的同一套 `cardConfirm` 二次确认框：正文列明「将删除字段「X」」
  及契约/写作要求同步移除；把 `_open_card_confirm` 泛化为可指定被禁用卡片区
  （`category_cards` / `field_cards`），取消恢复且零改动。
- 确认后走票据 01 的 `cards.delete_field`（候选副本先做中性 section 归一化，
  保持 `fields` / `sections` 同序同集合），刷新字段卡与路由 JSON 编辑区；
  右下角全局确定才写盘。冻结的 prompts.py / json_render.py 未改。

## RED → GREEN 证据

- 闸门文件：`tests/test_field_card_delete.py`，8 个用例（删除按钮、最后字段禁用
  与常驻原因/点击无效、确认正文与禁用恢复、两表同步移除、输出契约字段范围、
  写作要求区块、其它路由/字段不变、写盘时机）。
- RED：`.venv/bin/python -m pytest -q --tb=line tests/test_field_card_delete.py`
  → `8 failed / 0 passed`，统一具名失败 `no 删除 button on field card definition`
  / `missing persistent field-disabled reason`。
- GREEN：同一命令 `8 passed`；连同票据 01–06 的卡片闸门一起复测
  `62 passed in 9.18s`。
- 一处测试修正（非实现放宽）：原断言假设出厂每个字段都有 section，
  但 `title` 在 fields 中无 section；改为对无原始 section 的字段只断言归一化后的
  中性 section 存在。
- 请求断言限定在 `3. 字段范围：` 行与 `【字段写作要求（按此顺序）】` 区块，
  不把主 prompt 自带文字算作残留。

## 全量验证

- 命令：`cd /home/zhang/Vault/Code/clip-llm0.2-dev-workbuddy && .venv/bin/python -m pytest -q 2>/dev/null`
- 起始（票据 06 后）：`9 failed, 1031 passed, 177 subtests`
- 完成（本票后）：`9 failed, 1039 passed, 177 subtests passed in 97.23s`
- 失败数持平 9，passed 增加 8（= 本票闸门数），无新增失败；9 项失败与交接基线
  同名同因：`test_baseline.py` 六项、`test_decision_fallback_and_label_v22.py` 一项、
  `test_decision_model_instructions.py` 一项、`test_unified_config.py` 一项。
- 冻结区核对：settings.py / prompts.py / json_render.py / app.py / pyproject.toml /
  `__init__.py` sha256 与 `baseline-values.txt` 逐个相同；真实用户配置 sha256 仍为
  `b01389b0…eb1`；`scripts/build_deb.sh` 无改动；HEAD 仍为 `6a2db33`。
- 未 commit、未 push、未制作 deb。
