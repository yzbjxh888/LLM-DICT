# HANDOFF — 类别卡/字段卡卡片化管理（交给 superpowers）

> 本文件自包含。新会话只需读本文件 + 它指向的契约/票据，不需要读本会话对话。

## 1. 任务来源与用户拍板

用户（张哥）在 clip-llm02 项目提出：
- 决策模型的字段设置与提示词模板的字段设置要封装成**卡片**，可任意增删；
- 用户不知道「有哪些字段可选、各字段功能」（原话）；
- 已拍板：**分两页**（拦截页管类别卡，模板页管字段卡）；**恢复出厂全量覆盖**（回到出厂 10 类，密钥/接口地址保留）；**9 张细票**（每页的新增/删除/编辑/排序各一张）。

## 2. 权威文件（按优先级读）

1. **交互契约**：`.factory/02-contract/category-field-cards.md` — 状态机、触发时机、六态、冻结区、删除/复位二次确认。**改交互前先改它。**
2. **票据**：`.factory/04-tickets/01..09-*.md` — 9 张垂直票，按 Blocked by 顺序执行（01 无阻塞；09 需 04+08）。
3. **决策记录**：`.factory/00-decisions/CHANGE-2026-12-01-*.md` — 既有改动背景（尤其 reader-question-format / guidance-clean-and-order / section-titles）。

## 3. 代码位置与命令

- 仓库根：`/home/zhang/Vault/Code/clip-llm0.2-dev-workbuddy`
- venv：`.venv/bin/python`（Python 3.14.4）
- 测试：`.venv/bin/python -m pytest -q`（**基线：9 failed, 951 passed, 177 subtests**；9 项是改动前既有失败，不算回归）
- 主要文件：`src/clipllm02/studio/settings_dialog.py`（UI + 保存链）、`src/clipllm02/settings.py`（Settings 数据层 + 派生/墓碑）、`src/clipllm02/prompts.py`（请求组装 + `_writing_requirement`）、`src/clipllm02/studio/json_render.py`（结果页标题 + `FIELD_LABELS`）、`src/clipllm02/studio/app.py`（渲染调用点）
- 字段库数据源：`spec/builtin_settings.json` 中出厂 10 类 `fields` 并集（实测 54 字段）+ `json_render.py:FIELD_LABELS` 中文名

## 4. 备份与回退（已完成，实测校验）

- 回退目录：`/home/zhang/.hermes/cache/scratch/clip-cards-rollback-20261201/`
- 内含：17 文件快照（7 源码 + 用户配置 + .factory 制品）、`HEAD.txt`、`baseline-values.txt`（哈希 + 基线测试数）、`full-source-backup.tar.gz`、`user-config-backup.tar.gz`、**可执行的 `rollback.sh`**（语法已通过 `bash -n`）
- 回退命令：`bash /home/zhang/.hermes/cache/scratch/clip-cards-rollback-20261201/rollback.sh`（恢复所有文件并重跑全量测试）
- 当前基线：git HEAD `6a2db33`、版本 `0.2.54`、测试 `9 failed, 951 passed`、配置 sha256 `b01389b0…eb1`（真实值见 baseline-values.txt，已脱敏）

## 5. 完成标准（每张票都要）

- TDD 红→绿，先有失败测试再改代码
- 全量 pytest 的 failed 数不超过基线 9；passed 数只增不减
- 六态逐条接线：默认/空/成功/错误/禁用 + 无加载态（全本地）；失败不弹错，用常驻⚠
- 删除与恢复出厂必须有二次确认，取消零改动
- 冻结区不得改动（见契约第 6 节）
- 不改打包脚本 `scripts/build_deb.sh`

## 6. 交互约束（用户偏好，必须遵守）

- 决策前先用 clarify 做场景访谈；选项写「你会看到什么/体验代价」，不抛未解释术语
- 一轮最多 3–7 个 consequential 选项；倒计时由平台决定，不在工具调用里写 timeout
- 每个决策点先贴原文证据全文再提问；没回答≠同意
- 用户要求：一个 UI 反馈项做完再等下一项，不要一次改多个反馈点

## 7. 不在本交接范围

- 不 commit、不 push、不制作新 deb（等用户测试后决定）
- 不碰 profile 配置、不复制技能/MCP
