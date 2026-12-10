# HANDOFF — 拦截规则表单改成决策模型那种就地展开（交给 superpowers）

> 本文件自包含。新会话只需读本文件 + 它指向的 CHANGE，不需要读本会话对话。

## 1. 任务与用户拍板

用户问「拦截规则下标签的弹出方式能与现有的决策模型配置标签的弹出方式一致吗？像上面一样与背景形成一种整体，而不是单独的卡片，也是在标签下弹出而不是底部。」

clarify 确认：**照搬决策模型：规则设置标题固定 + 同行开关，点开在标题下就地展开，去掉独立 QWidget 卡片感。** 用户另确认：直接出票现在做（不攒批）。

证据（file + line + exact content）见 `.factory/00-decisions/CHANGE-2026-12-01-rule-editor-inline.md`。

## 2. 参照样式（决策模型，票 10/16 后）

`settings_dialog.py:2233-2250`：标题 `self._section_title(...)` 挂 `QHBoxLayout(title)`，开关 `policy_advanced_toggle` 在标题布局右侧（`addStretch` + `addWidget`），标题是页面第一个直接子控件；`_toggle_policy_advanced` 对 `_policy_advanced_widgets` 逐个 `setVisible(expanded)`，在标题下就地展开、与背景同层。

## 3. 现状（拦截规则，票 14）

`settings_dialog.py:2349-2383`：`policy_rule_editor` 是独立 QWidget，自带 `_section_title("规则设置")` 标题，挂在整页 `layout` 末尾（`2383 addWidget`），点规则卡编辑才显示 → 独立卡片块、在底部。

## 4. 实现约束

1. 规则设置区照决策模型结构：`规则设置` 标题固定为页面第一个直接子控件、与开关同行（照票16 `QHBoxLayout(title)` 手法），标题右侧同行开关（如「展开规则设置」）。
2. 表单四行从 `policy_rule_editor` 迁到标题下方页面布局，去掉独立卡片边框与自带标题，与背景一体。
3. 保留两条展开入口：点开关 + 点规则卡「编辑」（票14），都要展开同一表单且不冲突。
4. `_flush_policy_rule` 接线、`policy_detector/pattern/feature/desc` 字段、`spec/builtin_policy.json` 数据源、规则增删/撤销链一律不动。
5. 不破坏票据 14（规则点编辑弹出）、15（决策编辑就地展开）、16（标题同行）的既有门禁——它们应不改自绿。

## 5. 权威文件与命令

- 仓库根：`/home/zhang/Vault/Code/clip-llm0.2-dev-workbuddy`；venv `.venv/bin/python`
- 测试：`.venv/bin/python -m pytest -q` — 基线 **`9 failed, 1100 passed, 183 subtests`**（9 项既有失败不算回归）
- 冻结（哈希不得变）：`settings.py` / `prompts.py` / `json_render.py` / `app.py` / `pyproject.toml` / `__init__.py`。本票只改 `settings_dialog.py`。

## 6. 完成标准

1. 标题固定 + 同行开关；未展开表单不可见；点开关在标题下就地展开、无卡片边框。
2. 点规则卡「编辑」也展开同一表单并载入该规则，两条入口不冲突。
3. 四行表单可改、写回同规则；保存派生链不变。
4. TDD RED→GREEN；全量 failed 不超基线 9、passed 不减；票 14/15/16 门不改写仍绿。
5. 冻结文件哈希相同；真实配置 sha256 前后一致，不打印密钥。
6. 六态接线；不 commit、不 push、不做 deb。

## 7. 备份与回退

- 改动前：`~/.hermes/skills/.curator_backups/clip-rule-editor-20261201/`（源码 262 项 + 配置）
- 9 票基线：`bash ~/.hermes/cache/scratch/clip-cards-rollback-20261201/rollback.sh`
- 当前 HEAD `6a2db33`，版本 0.2.55，`settings_dialog.py` sha `b468ee99…415e`。

## 8. 交互约束

决策前 clarify、先贴原文证据；没回答≠同意；只做这一条，不提前合并其它。
