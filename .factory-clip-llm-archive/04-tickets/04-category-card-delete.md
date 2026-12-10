# 04: 拦截页 — 删除类别卡（二次确认）

**What to build:** 用户点类别卡的删除，弹出确认框列明「将同时删除该类别的模板、查询方式」；点取消零改动，点确认后类别、模板、查询方式一起删除并写入墓碑（重启/保存不再复活）。`通用解析` 兜底类别的删除按钮禁用并说明原因。

**Blocked by:** 02（已 done）

**Status:** done

- [x] 删除类别弹出二次确认，列明将连带删除的内容
- [x] 取消→零改动，确认→类别/模板/查询方式同步移除，悬空引用清理
- [x] 墓碑写入 `removed_decision_categories`，重启后不复活
- [x] `通用解析` 删除按钮禁用，禁用原因常驻可见
- [x] 确认框打开时底层卡片禁用，取消后恢复

## 实现落点

- `src/clipllm02/studio/settings_dialog.py`：每张类别卡新增「删除」按钮
  （objectName `categoryCardDelete`，accessibleName「删除类别 X」）；`通用解析`
  的按钮禁用，tooltip 与常驻 QLabel（`categoryCardDisabledHint`）都写明
  「兜底类别不可删」。
- 复用式二次确认框 `cardConfirm`（惰性创建、之后复用）：正文列明类别名与
  「将同时删除该类别的模板、查询方式」；打开时 `category_cards.setEnabled(False)`，
  取消/确认后恢复。取消只清空待执行动作，不改数据；确认才调
  `cards.delete_category`。该确认框供票据 09 的恢复出厂复用。
- 数据层沿用票据 01 的 `delete_category`：出厂类别写 `removed_decision_categories`
  墓碑，连带删除 routes / route_prompts / intents，并清理 followup/includes 悬空引用。
- 冻结文件、JSON 兼容框的 dirty/保存链、打包链均未改。

## RED → GREEN 证据

- 闸门文件：`tests/test_category_card_delete.py`，11 个用例（删除按钮/兜底禁用与
  常驻原因/点击禁用按钮无反应/确认正文/打开时禁用与取消恢复/取消无墓碑/确认四项
  清理与悬空引用/出厂墓碑重载/磁盘写盘时机/其它类别不变/确认框复用）。
- RED：`.venv/bin/python -m pytest -q --tb=line tests/test_category_card_delete.py`
  → `11 failed / 0 passed`，统一具名失败 `no 删除 button on card ...` /
  `card is missing its 删除 button`。补齐测试漏 import 的 QLineEdit 后仍为具名 RED。
- GREEN：同一命令 `11 passed in 1.76s`。
- 关键闸门：确认删除前先人造 `followup_route` 与 `includes` 悬空引用，确认后逐项断言
  已清理且无关的 `英语单词` 引用保留；出厂类别删除经全局确定写盘后，用
  `load_settings(disk)` 回读确认旧类别/旧路由不复活。

## 全量验证

- 命令：`cd /home/zhang/Vault/Code/clip-llm0.2-dev-workbuddy && .venv/bin/python -m pytest -q 2>/dev/null`
- 起始（票据 03 后）：`9 failed, 997 passed, 177 subtests`
- 完成（本票后）：`9 failed, 1008 passed, 177 subtests passed in 97.46s`
- 失败数持平 9，passed 增加 11（= 本票闸门数），无新增失败；9 项失败与交接基线
  同名同因：`test_baseline.py` 六项、`test_decision_fallback_and_label_v22.py` 一项、
  `test_decision_model_instructions.py` 一项、`test_unified_config.py` 一项。
- 冻结区核对：settings.py / prompts.py / json_render.py / app.py / pyproject.toml /
  `__init__.py` sha256 与 `baseline-values.txt` 逐个相同；真实用户配置 sha256 仍为
  `b01389b0…eb1`；`scripts/build_deb.sh` 无改动；HEAD 仍为 `6a2db33`。
- 未 commit、未 push、未制作 deb。
