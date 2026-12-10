# HANDOFF — 恢复「代码」类别（撤销票21部分固化，交给 superpowers）

> 本文件自包含。新会话只需读本文件 + 它指向的 CHANGE，不需要读本会话对话。

## 1. 任务与用户拍板

用户发现「大于 80 字符的代码块以前走本地分类器立刻弹窗，现在走通用解析」。查明是票 21 把「代码」类别从配置删了（9 类、墓碑），而 `classify.py:190` 的代码放行判据要求 `category=="代码"`——类别没了，本地快速放行永远不通过。

clarify 确认：**恢复「代码」类别到出厂（回到 10 类），出厂 + 当前真实配置都恢复**，代码分流立刻生效。

证据（file + line + exact content + 实测对照表）：`.factory/00-decisions/CHANGE-2026-12-01-restore-code-category.md`。

## 2. 实施要点

1. **出厂 spec**：从 `~/.hermes/skills/.curator_backups/clip-baseline-freeze-20261201/builtin_settings.json.before` 取回「代码」类别（描述「代码片段或程序代码」）、`代码` 路由、墓碑清空；`builtin_intents.json` 取回 6 条 `code.*`（`code.legacy/rewrite/complexity/comments/tests/security`）。**凭据仍全空、扫描 0 命中**。
2. **当前真实配置**（`~/.config/clip-llm02/settings.json`）：加回同上三样、清墓碑「代码」；**凭据字段哈希前后一致、不打印值**；实测当前无其它自建类别，恢复干净。
3. **门禁回退**：票 21 迁移过的类别数 9→10、路由 10→11、意图 35→41、墓碑、提示词长度带等期望值改回；保留断言、票内记录原因。
4. **classifier 三开关保持票 21 值**（short_classifier_source=decision_model、decision_model_enabled=True、local_classifier_enabled=False）——管短段≤80，不影响中段放行。
5. 披露：撤销票 21 的一部分，新出厂恢复 10 类含「代码」，其余固化内容保留。

## 3. 权威文件与命令

- 仓库根：`/home/zhang/Vault/Code/clip-llm0.2-dev-workbuddy`；venv `.venv/bin/python`
- 测试：分两段跑（单次全量 ~87% 被 SIGTERM），票 21 后基线 `9 failed, 1136 passed, 183 subtests`
- 关键代码：`src/clipllm02/classify.py:179-194`（`content_kind_of`，本票**不改代码**，只恢复配置数据）

## 4. 完成标准

1. 出厂 10 类含代码、11 路由、41 意图、墓碑无代码；凭据全空、扫描 0 命中。
2. 真实配置 10 类含代码、11 路由、41 意图、墓碑清空；凭据哈希不变、其它数据不变。
3. 端到端：155 字符代码块 → category=代码、reason=code_block、kind=code_block、中段本地放行 True、硬拦截 False；LaTeX 同理。
4. TDD RED→GREEN；两段全量 failed 不超基线 9、passed 不减；冻结 6 文件哈希不变。
5. 不 commit、不 push、不做 deb。

## 5. 备份与回退

- 本票前：`~/.hermes/skills/.curator_backups/clip-restore-code-cat-20261201/`（源码 280 项 + 配置）
- 冻结前 10 类原件：`~/.hermes/skills/.curator_backups/clip-baseline-freeze-20261201/builtin_settings.json.before`
- 9 票基线：`bash ~/.hermes/cache/scratch/clip-cards-rollback-20261201/rollback.sh`
- 当前 HEAD `6a2db33`，版本 0.2.55。

## 6. 交互约束

决策前 clarify、先贴原文证据；没回答≠同意；只做这一票，不提前合并。
