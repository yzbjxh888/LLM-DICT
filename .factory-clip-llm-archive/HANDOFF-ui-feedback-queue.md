# HANDOFF — UI 反馈汇总 5 条（交给 superpowers）

> 本文件自包含。新会话只需读本文件 + 它指向的汇总清单/截图，不需要读本会话对话。

## 1. 来源与用户拍板

用户一次一张图提了 5 条 UI 反馈，每张只记录不改代码，最后说「汇总一下出票」。已拍板：
- **一条一票**：12–16 共 5 张，对应反馈 001–005；
- **按编号串行**：12 → 13 → 14 → 15 → 16，每张独立 RED→GREEN，做完一张停下给用户看，再下一张。

## 2. 权威文件（先读）

1. **反馈清单**：`.factory/00-decisions/UI-FEEDBACK-QUEUE.md` — 5 条的原文证据（file+line+exact content）、根因、修法、clarify 结论。
2. **票据**：`.factory/04-tickets/12-*.md` 到 `16-*.md` — 每张的验收标准。
3. 各条截图：`.factory/05-reference/ui-feedback-queue/`（001/002/003/005 各一张 before 图；004 无截图，靠文本证据）。

## 3. 五条一句话摘要

| 票 | 反馈 | 页面 | 做什么 |
|---|---|---|---|
| 12 | 001 | 提示词模板 | 标题与「请选择模板」行距离太远 → 内容贴顶 |
| 13 | 002 | 提示词模板→模型与图片 | 「图片默认排最前」下拉移到「启用图片识别」下，只留一处 |
| 14 | 003 | 拦截 | 规则四行表单默认隐藏，点规则卡编辑才弹 |
| 15 | 004 | 拦截 | 决策模型编辑面板从页尾移到被点卡片正下方就地展开 |
| 16 | 005 | 拦截 | 「展开决策配置」开关移到「决策模型配置」标题右侧同行 |

## 4. 关键约束

- 每条都是**布局/显隐**改动：`textChanged` / `setPlainText` / `blockSignals` / 保存与派生链 / 数据键名一律不动。
- 12 的根因（widgetResizable 拉伸）**必须在票内实测确认**，不凭当时推断；离屏 mapTo 算坐标不可靠，别用我先前那个探针结论。
- 14/15/16 都在拦截页，有布局冲突风险——严格串行，每张 GREEN 后做下一张；16 不得破坏 15 的就地展开，15 不得破坏 14 的规则卡编辑。
- 冻结文件（哈希不得变）：`settings.py` / `prompts.py` / `json_render.py` / `app.py` / `pyproject.toml` / `__init__.py`。本批只改 `settings_dialog.py`。

## 5. 命令与基线

- 仓库根：`/home/zhang/Vault/Code/clip-llm0.2-dev-workbuddy`；venv `.venv/bin/python`
- 测试：`.venv/bin/python -m pytest -q` — 基线 **`9 failed, 1074 passed, 183 subtests`**（9 项既有失败不算回归）
- HEAD `6a2db33`，版本 0.2.55。

## 6. 备份与回退

- 本批前：`~/.hermes/skills/.curator_backups/clip-ui-queue-20261201/`（源码 251 项 + 配置）
- 票据 11 前：`~/.hermes/skills/.curator_backups/clip-ui-feedback-20261201-b/`
- 9 票基线：`bash ~/.hermes/cache/scratch/clip-cards-rollback-20261201/rollback.sh`

## 7. 完成标准（每张票）

1. 有截图的票先 vision_analyze 看图。
2. TDD RED→GREEN；全量 failed 不超基线 9、passed 不减。
3. 六态接线；失败不弹错用常驻⚠；真实配置 sha256 前后一致，不打印密钥。
4. 做完一张停下给用户看，再做下一张。不 commit、不 push、不做 deb。

## 8. 交互约束

决策前 clarify、先贴原文证据；没回答≠同意；一次一票，不提前合并。
