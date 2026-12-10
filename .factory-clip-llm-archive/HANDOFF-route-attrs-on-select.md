# HANDOFF — 提示词模板属性区「选中后才显示」（交给 superpowers）

> 本文件自包含。新会话只需读本文件 + 它指向的 CHANGE/截图，不需要读本会话对话。
> **本轮只处理这一张图、这一问题；用户还有其它图，后续逐张处理，不要提前合并。**

## 0. 强制门禁（UI 改动）

写代码前用 vision_analyze 打开 `.factory/05-reference/ui-route-selection/before-route-attrs-always-visible.png`，确认「现状：这块属性区常显」长什么样。

## 1. 任务与用户拍板

用户问「这个区域是不是选中提示词模板后在显示比较合理？」，原话「这些内容属于提示词的属性。在没有选择提示词时就显示会觉得有些不美观。我觉得应该在选中提示词的下面进行显示。并且尽量不占用那么大布局。」

clarify 确认：**去掉默认选中，没选中时整块不显示，点选模板后才显示。** 「压缩布局」不在本轮范围（下一张图另说）。

完整证据（file + line + exact content）与根因见 `.factory/00-decisions/CHANGE-2026-12-01-route-attrs-show-on-select.md`。

## 2. 关键代码位置

- `src/clipllm02/studio/settings_dialog.py`
  - `1216-1226`：模板下拉框 `route_combo`（在这块正上方，页面固定头部）
  - `1234-1257` + `1330-1349`：属性区各控件（字段卡、＋新增/自建字段、field_warning、field_disabled_hint、显示名行、高级设置开关、route_prompt）
  - `1005-1008`：字段卡数据取 `route_combo.currentData()`
  - `1503-1506`：`_load_route_prompt`，`not route_id` 时当前只 `return`
  - `1379-1406`：`_rebuild_route_combo`，**无占位项、无 setCurrentIndex(-1)**，QComboBox 自动选中首条模板

## 3. 实现约束

1. 下拉框插入占位项 `请选择模板`（data=None），重建后无有效 rid 时停在占位项；分组标题仍 disabled。
2. 把属性区控件包进一个容器 widget，只切 `setVisible(bool(route_id))`。
3. `_load_route_prompt`：`not route_id` → 隐藏属性区（只隐藏，不动数据草稿）；有 rid → 显示。
4. 其余 `textChanged` / `setPlainText` / `blockSignals` / 保存与派生链**一行不动**。
5. 不动票据 10 的折叠逻辑（高级设置默认收起保持）。
6. 「尽量不占用那么大布局」本轮不做。

## 4. 权威文件与命令

- 仓库根：`/home/zhang/Vault/Code/clip-llm0.2-dev-workbuddy`
- 测试：`.venv/bin/python -m pytest -q` — 基线 **`9 failed, 1066 passed, 183 subtests`**（9 项既有失败不算回归）
- 冻结（哈希不得变）：`settings.py` / `prompts.py` / `json_render.py` / `app.py` / `pyproject.toml` / `__init__.py`

## 5. 完成标准

1. 截图门禁已执行。
2. 打开设置页模板 tab：下拉停「请选择模板」，属性区整块不可见。
3. 选一条模板 → 属性区显示且内容正确；切回「请选择」→ 再次隐藏，无报错无误 dirty。
4. 选中态下所有编辑/新增/折叠/保存照旧生效。
5. TDD RED→GREEN；全量 failed 不超基线 9、passed 不减。
6. 冻结文件哈希相对改动前备份逐一相同；本票只改 `settings_dialog.py`。
7. 真实配置 sha256 探针前后一致，不打印密钥。
8. 不 commit、不 push、不做 deb。

## 6. 备份与回退

- 改动前：`~/.hermes/skills/.curator_backups/clip-ui-feedback-20261201-b/`（源码 239 项 + 配置）
- 9 票基线：`bash ~/.hermes/cache/scratch/clip-cards-rollback-20261201/rollback.sh`
- 当前 HEAD `6a2db33`，版本 0.2.55。

## 7. 交互约束

- 一次一张图一个问题，本轮只做这一项；决策前 clarify、贴原文证据；没回答≠同意。
