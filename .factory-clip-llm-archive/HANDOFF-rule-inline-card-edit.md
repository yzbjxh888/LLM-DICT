# HANDOFF — 规则编辑改成卡片就地编辑（修正票 17，交给 superpowers）

> 本文件自包含。新会话只需读本文件 + 它指向的 CHANGE，不需要读本会话对话。

## 1. 任务与用户拍板（含对票 17 的修正）

用户看了票 17 的截图后说「我说的一致是与这样一致」并附**决策模型类别编辑面板**截图。澄清：用户说的「与决策模型一致」指的是**类别编辑面板（点卡编辑→卡片下方就地弹出→取消/确定）**，不是票 17 做的「高级设置开关→标题下统一展开」。**票 17 理解偏了，本票修正它。**

clarify 确认：完整照搬类别编辑——点规则卡「编辑」→ 卡片下方就地弹出面板 + 取消/确定，取消不写、确定才写。

证据（file + line + exact content）：`.factory/00-decisions/CHANGE-2026-12-01-rule-inline-card-edit.md`。

## 2. 参照（决策模型类别编辑，票 15）

`settings_dialog.py:2293-2323`：`category_editor` 是 QFrame、含 `类别名`/`判别描述` 两行 + `取消`/`确定` 按钮（`2313/2317`）、挂在 `category_cards_layout`（2323）；`_edit_category_inline` = `_start_edit_category(...)` + `_place_category_editor_after(...)`（插到被点卡片正下方）。

## 3. 现状（票 17，要修正）

`settings_dialog.py:2354-2400`：标题 + 同行 `policy_rule_toggle` + 统一 `policy_rule_editor` 挂标题下页面布局；`2467 _start_edit_policy_rule` 只 `toggle.setChecked(True)`；字段是 `textChanged` 即时 `_flush_policy_rule`（无取消/确定）。

## 4. 实现约束

1. 点规则卡「编辑」→ 面板插到**该卡正下方**就地展开（照 `_place_category_editor_after` 手法）。
2. 面板四行字段 + 取消/确定；**取消＝不写草稿、只收起**；**确定＝写回该规则草稿**（行为变化，用户已确认）。
3. 字段从 textChanged 即时写改为确定时才写——注意别破坏规则校验；`_flush_policy_rule` 可改造成「确定时调用」或新增确认路径。
4. 票 17 的统一开关/标题下展开如何处理，由实现方在票内说明（移除或保留隐藏兼容），以不破坏既有门禁为前提。
5. 规则增删/撤销链、`spec/builtin_policy.json` 数据源、字段归属不动。
6. 票 14/15/16/17 既有门不改写仍绿；若冲突，票内说明并只做必要适配，不删保护。
7. 参照图视觉：白底、窄标签列+宽输入列、字段自身浅灰圆角条、**无外层卡片边框**、右下取消/确定。

## 5. 权威文件与命令

- 仓库根：`/home/zhang/Vault/Code/clip-llm0.2-dev-workbuddy`；venv `.venv/bin/python`
- 测试：`.venv/bin/python -m pytest -q` — 基线 **`9 failed, 1108 passed, 183 subtests`**（9 项既有失败不算回归）
- **注意**：本机单次全量在 ~87% 会被运行时 SIGTERM(143)，用分两段跑拿计数（按测试文件列表前后各半），两段 failed/passed/subtests 相加。
- 冻结（哈希不得变）：`settings.py`/`prompts.py`/`json_render.py`/`app.py`/`pyproject.toml`/`__init__.py`。本票只改 `settings_dialog.py`。

## 6. 完成标准

1. 点规则卡编辑→面板在该卡下方、白底无卡片边框；改字段不改草稿；确定才写、取消不写。
2. 点另一张卡编辑→面板移到那张卡下方。
3. TDD RED→GREEN；两段全量合计 failed 不超 9、passed 不减；14/15/16/17 门不改写仍绿（或票内说明适配）。
4. 冻结文件哈希相同；真实配置 sha256 前后一致，不打印密钥。
5. 不 commit、不 push、不做 deb。

## 7. 备份与回退

- 改动前：`~/.hermes/skills/.curator_backups/clip-rule-inline-card-20261201/`（源码 266 项 + 配置）
- 9 票基线：`bash ~/.hermes/cache/scratch/clip-cards-rollback-20261201/rollback.sh`
- 当前 HEAD `6a2db33`，版本 0.2.55，`settings_dialog.py` sha `68bc27be…387507`。

## 8. 交互约束

决策前 clarify、先贴原文证据；没回答≠同意；只做这一票，不提前合并其它。
