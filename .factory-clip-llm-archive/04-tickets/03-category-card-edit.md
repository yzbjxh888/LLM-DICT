# 03: 拦截页 — 编辑类别名与判别描述

**What to build:** 用户点类别卡的编辑，改类别名或判别描述，点确定后磁盘配置更新且下游模板的 label 同步；改名不产生孤儿路由。

**Blocked by:** 02（已 done）

**Status:** done

- [x] 编辑态可改类别名与判别描述，改后底部「确定」可点
- [x] 名称改重复/空→⚠不写盘；取消零改动
- [x] 改名后该类别的模板 label 与查询方式标签同步更新（无旧名残留）
- [x] 编辑不影响其它类别，其它卡片保持原样

## 实现落点

- `src/clipllm02/studio/settings_dialog.py`：每张类别卡带「编辑」按钮（objectName
  `categoryCardEdit`，accessibleName「编辑类别 X」）；点击后复用票据 02 的行内编辑器
  预填当前名/描述，`确定` 走编辑分支，`取消` 归零并退出编辑态。
- 新增 `_start_edit_category`，`_start_add_category` / `_cancel_add_category` 重置
  `_category_edit_id`，`_confirm_add_category` 按是否处于编辑态分别调
  `cards.add_category` / `cards.edit_category`；沿用同一套本地⚠，不改保存链。
- `src/clipllm02/cards.py` 的 `edit_category` 补两处实测发现的缺口：
  1. 派生查询方式的 `id` / `label` / `hint` 随类别改名一起搬走（原来只有
     `primary_route` 更新，界面仍显示旧名）；
  2. 改名**出厂**类别时给旧 id 写 `removed_decision_categories` 墓碑，
     否则 `load_settings` 的 deep_merge 会在下次启动复活旧类别。
- 冻结文件与打包链未动；项目 impact 已在票据 02 对相关方法执行（LOW）。

## RED → GREEN 证据

- 闸门文件：`tests/test_category_card_edit.py`，10 个用例（编辑按钮/预填/OK 可点、
  三个 Blocked、取消零改动、三处同名无旧名残留、其它类别不变、出厂改名重载、
  磁盘写盘时机）。
- RED：`.venv/bin/python -m pytest -q --tb=line tests/test_category_card_edit.py`
  → `10 failed / 0 passed`，统一具名失败 `no 编辑 button on card ...` /
  `card is missing its 编辑 button`。先修掉两处测试自身问题（取消用例误点确定、
  意图比较依赖列表顺序）后仍为具名 RED。
- GREEN：同一命令 `10 passed in 1.63s`。
- 关键闸门用真实 UI 流程：先用＋新增造一张派生卡，再改名，逐字段断言
  `routes[new].label`、`intents[].id/label/hint` 全为新名，且旧名在意图三字段中零残留；
  出厂类别改名经全局确定写盘后，用 `load_settings(disk)` 回读验证旧类/旧路由不复活。

## 全量验证

- 命令：`cd /home/zhang/Vault/Code/clip-llm0.2-dev-workbuddy && .venv/bin/python -m pytest -q 2>/dev/null`
- 起始（票据 02 后）：`9 failed, 987 passed, 177 subtests`
- 完成（本票后）：`9 failed, 997 passed, 177 subtests passed in 97.20s`
- 失败数持平 9，passed 增加 10（= 本票闸门数），无新增失败；9 项失败与交接基线
  同名同因：`test_baseline.py` 六项、`test_decision_fallback_and_label_v22.py` 一项、
  `test_decision_model_instructions.py` 一项、`test_unified_config.py` 一项。
- 冻结区核对：settings.py / prompts.py / json_render.py / app.py / pyproject.toml /
  `__init__.py` sha256 与 `baseline-values.txt` 逐个相同；真实用户配置 sha256 仍为
  `b01389b0…eb1`；`scripts/build_deb.sh` 无改动；HEAD 仍为 `6a2db33`。
- 未 commit、未 push、未制作 deb。
