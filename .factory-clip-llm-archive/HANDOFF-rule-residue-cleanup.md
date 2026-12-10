# HANDOFF — 清除规则设置残留 + 通用解析提示空白占位（交给 superpowers）

> 本文件自包含。新会话只需读本文件 + 它指向的 CHANGE，不需要读本会话对话。

## 1. 任务与用户拍板

用户给两张截图，说「底部规则设置有残留内容。通用解析那个区域可以设置为空行。」

clarify 确认：
1. **把底部整个「规则设置」标题+开关+旧容器都移除**（票 17 遗留的兼容外壳，票 18 已不用它编辑了）。
2. 通用解析提示 **保留一行空白占位**（文字清空但保留高度，版面不跳动）。

证据（file + line + exact content）：`.factory/00-decisions/CHANGE-2026-12-01-rule-residue-cleanup.md`。

## 2. 关键约束：不能物理删除旧容器

实测：`policyRuleEditor` / `policy_detector/pattern/feature/desc` / `policyRuleToggle` 被 **7 个测试文件、22 处**引用——票 14（6）、票 17（8）、票 18（5）、还有 test_category_editor_inline_v15 / test_policy_cards / test_studio_fixes 各 1。物理删除容器会让这些门大面积失败，违反「既有门不改写仍绿」。

**做法**：保留容器与字段对象，但整块从可见界面移除（`layout.removeWidget` / `setParent(None)` / 移到不可见宿主均可），让界面无残留、门仍能按 objectName 找到对象。实现方在票内说明具体手法并实测 22 处门全绿。

## 3. 代码位置

- 残留外壳：`settings_dialog.py:2409-2448` 建 `policyRuleEditor` + 四字段；底部标题+开关在票 17 加的那段（搜 `_section_title("规则设置")` 与 `policy_rule_toggle`）；`2508 _toggle_rule_editor` 控制展开。
- 通用解析提示：`settings_dialog.py:2287-2288` 写 `category_disabled_hint` 文案。
- 票 18 的就地编辑面板：`policyRuleCardEditor`（2337+），不受影响。

## 4. 实现约束

1. 界面上彻底移除底部「规则设置」标题、`policyRuleToggle` 开关、`policyRuleEditor` 旧容器；对象保留兼容测试。
2. `category_disabled_hint` 文字清空 `""`，保留 QLabel 与一行高度（setMinimumHeight 或 retain size policy），版面不跳动。
3. 票 18 的规则卡就地编辑（取消/确定）不变，是唯一可见编辑入口。
4. 数据源、增删/撤销链、写回逻辑不动。
5. 票 14/15/16/17/18 既有门不改写仍绿。

## 5. 权威文件与命令

- 仓库根：`/home/zhang/Vault/Code/clip-llm0.2-dev-workbuddy`；venv `.venv/bin/python`
- 测试：分两段跑（单次全量在 ~87% 被 SIGTERM）：按测试文件列表前后各半，两段 failed/passed/subtests 相加。基线 **`9 failed, 1118 passed, 183 subtests`**。
- 冻结（哈希不得变）：`settings.py`/`prompts.py`/`json_render.py`/`app.py`/`pyproject.toml`/`__init__.py`。本票只改 `settings_dialog.py`。

## 6. 完成标准

1. 截图 1 的残留（底部标题+开关+四个孤立标签）在界面消失。
2. 点规则卡编辑仍就地弹出面板+取消/确定（票 18 行为不变）。
3. 决策模型「通用解析」提示文字为空、保留一行高度。
4. TDD RED→GREEN；两段合计 failed 不超 9、passed 不减；14/15/16/17/18 门不改写仍绿（22 处引用全绿）。
5. 冻结文件哈希相同；真实配置 sha256 前后一致，不打印密钥。
6. 不 commit、不 push、不做 deb。

## 7. 备份与回退

- 改动前：`~/.hermes/skills/.curator_backups/clip-rule-residue-20261201/`（源码 270 项 + 配置）
- 9 票基线：`bash ~/.hermes/cache/scratch/clip-cards-rollback-20261201/rollback.sh`
- 当前 HEAD `6a2db33`，版本 0.2.55，`settings_dialog.py` sha `83986af4…390c92`。

## 8. 交互约束

决策前 clarify、先贴原文证据；没回答≠同意；只做这一票，不提前合并。
