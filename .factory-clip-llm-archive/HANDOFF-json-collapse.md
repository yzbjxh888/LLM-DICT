# HANDOFF — 两个 JSON 框改为「高级设置」折叠区（交给 superpowers）

> 本文件自包含。新会话只需读本文件 + 它指向的 CHANGE/截图，不需要读本会话对话。

## 0. 强制门禁（UI 改动，先做这一步）

**写代码前必须先看这两张截图**（用 vision_analyze 打开，理解「现状长什么样」）：
- `.factory/05-reference/ui-collapse-json-boxes/before-template-json-box.png` — 显示名「物理学」+ 模板 JSON 框
- `.factory/05-reference/ui-collapse-json-boxes/before-decision-model-json-box.png` — 决策模型配置 JSON 框 + 保存并派生模板

只看文字规格会做错视觉，务必先看图。

## 1. 任务与用户拍板

用户问「这两个区域是否可以隐藏」，明确选定：**加「高级设置」折叠区：默认收起，点一下展开，三个字段的编辑入口一个不少，零功能损失。** 详见 `.factory/00-decisions/CHANGE-2026-12-01-advanced-settings-collapse.md`（含完整依赖图与代码行号）。

## 2. 为什么不能直接删（依赖图摘要）

| 区域 | 代码位置 | 卡片覆盖 | 只能靠该框改 |
|---|---|---|---|
| 决策模型配置框 | `settings_dialog.py:2147-2170` `_build_policy` | 类别卡 `2172-2183` | `_instructions`（唯一写入点 1423/1456/1458）+ 派生按钮 2167-2170 |
| 模板 JSON 框 | `settings_dialog.py:1330-1339` `_build_routes` | 字段卡 + 显示名 QLineEdit(1332) | `prompt` 正文 + `query_type` |

`intent_prompt`(639)/`other_prompt_edit`(1729) 是查询方式/其它视角的提示词，不是模板正文，不可作替代入口。

## 3. 实现约束

- 折叠只改 `setVisible`（Qt 无原生 QCollapsible，用 QToolButton/QPushButton + QWidget 容器，或 QGroupBox checkable），**不碰** `textChanged` 接线、`setPlainText` 回填、`blockSignals` 保护、保存链与派生链。
- 默认收起；展开态与现状一致（标题、说明文字、按钮、字段顺序都不变）。
- 决策页：`决策模型配置` 标题与类别卡常显；仅「说明文字 + 平铺 JSON 框 + 保存并派生模板按钮」进折叠区。
- 模板页：显示名 QLineEdit 与字段卡常显；仅 `route_prompt` JSON 框进折叠区。

## 4. 权威文件与命令

- 仓库根：`/home/zhang/Vault/Code/clip-llm0.2-dev-workbuddy`
- venv：`.venv/bin/python`（Python 3.14.4）
- 测试：`.venv/bin/python -m pytest -q` — **基线 `9 failed, 1053 passed, 177 subtests`**（9 项既有失败不算回归）
- 主要文件：`src/clipllm02/studio/settings_dialog.py`
- 冻结（哈希不得变）：`settings.py` / `prompts.py` / `json_render.py` / `app.py` / `pyproject.toml` / `__init__.py`

## 5. 完成标准

1. 截图门禁已执行（vision_analyze 打开两张 before 图）。
2. 默认收起、点开展开，两处折叠区视觉与现状一致。
3. `_instructions` / `prompt` / `query_type` 三字段仍可编辑且保存生效；派生按钮仍生效。
4. 折叠/展开不触发误 dirty、不影响字段卡。
5. TDD：先 RED（具名失败）再 GREEN；全量 failed 数不超基线 9、passed 不减。
6. 真实配置 sha256 探针前后一致，不打印任何密钥。
7. 六态：默认收起/展开/空/成功/错误/禁用都接线；失败不弹错用常驻⚠。
8. 不 commit、不 push、不做 deb（若发布需新版本，用户另定）。

## 6. 备份与回退

- 改动前：`~/.hermes/skills/.curator_backups/clip-json-collapse-20261201/`（source-before-collapse.tar.gz + user-config.tar.gz）
- 9 票基线：`bash ~/.hermes/cache/scratch/clip-cards-rollback-20261201/rollback.sh`
- 当前 HEAD `6a2db33`，版本 0.2.55，配置 sha256 以 CHANGE 为准（试 UI 中，可能再变）

## 7. 交互约束

- 一个 UI 反馈项做完再等下一项；决策前 clarify、贴原文证据；没回答≠同意。
