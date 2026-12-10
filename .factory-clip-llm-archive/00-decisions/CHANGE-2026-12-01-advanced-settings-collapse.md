# CHANGE：两个 JSON 编辑框改为「高级设置」折叠区

状态：待用户看原文确认（用户已在 clarify 选定方案：高级设置折叠区）
日期：2026-12-01
仓库：/home/zhang/Vault/Code/clip-llm0.2-dev-workbuddy

## 一、用户诉求与截图

用户给两张截图，问「这两个区域是否可以隐藏起来？」
- 截图 A：`显示名 物理学` + 其下的 `route_prompt` JSON 框（字段卡上方）。
- 截图 B：`决策模型配置` 标题 + 说明文字 + 平铺 JSON 框 + `保存并派生模板` 按钮。
- 原图归档：`.factory/05-reference/ui-collapse-json-boxes/before-template-json-box.png`、`before-decision-model-json-box.png`

## 二、实测依赖图（为什么不能直接隐藏）

| 区域 | 代码位置 | 卡片是否覆盖 | 只能靠该框改的字段 |
|---|---|---|---|
| 决策模型配置框 | `settings_dialog.py:2147-2170` `_build_policy` | 类别卡（`2172-2183`）覆盖「有哪些类别/描述」 | ① `_instructions`（判别指令，唯一写入点 `1423/1456/1458`）；② `保存并派生模板` 派生按钮（`2167-2170`） |
| 模板 JSON 框 | `settings_dialog.py:1330-1339` `_build_routes` | 字段卡覆盖 `fields`/`sections`；显示名有独立 QLineEdit（`1332`） | ① `prompt` 正文（如「你是通用解析专家…」）；② `query_type`（如 `free`） |

- `intent_prompt`（`639`）与 `other_prompt_edit`（`1729`）分别是**查询方式**和**其它视角**的提示词，不是模板正文——已排除为替代入口。
- `route_prompt.textChanged` 直连 `_save_route_prompt`（`1338`），是模板的活保存入口；`decision_model_json_edit.textChanged` 直连 dirty 门控（`2165`）。
- 代码注释 `2172`：`类别卡：拦截页的上游输入。JSON 框保留为既有兼容入口，两者数据同源。` —— 两框是「怎么判/怎么答」层，卡片是「有哪些类/字段」层，不是冗余。

## 三、决定（用户 clarify 选定）

**加「高级设置」折叠区：默认收起，点一下展开。** 卡片照常显示，`_instructions` / `prompt` / `query_type` 三字段的编辑入口一个不少，零功能损失。

- 决策页：保留 `决策模型配置` 标题与类别卡；把「说明文字 + 平铺 JSON 框 + 保存并派生模板按钮」装进一个默认收起的折叠容器。
- 模板页：保留显示名 QLineEdit 与字段卡；把 `route_prompt` JSON 框装进一个默认收起的折叠容器。
- 折叠只改 `setVisible`，不改任何 `textChanged` 接线、`setPlainText` 回填、`blockSignals` 保护或保存链。

## 四、验证标准

1. 打开设置：两处折叠区默认收起，卡片与显示名正常可见。
2. 点开决策页高级区：能改 `_instructions` 与类别 JSON，`保存并派生模板` 仍可点且派生链生效。
3. 点开模板页高级区：能改 `prompt` 正文与 `query_type`，保存后结果页/请求组装按新值生效。
4. 折叠/展开不影响字段卡操作，也不触发误 dirty（沿用 `blockSignals`）。
5. 全量 pytest 基线不退化：`9 failed, 1053 passed, 177 subtests`（改动前既有失败 9 项不算回归）。
6. 冻结文件哈希不变：`settings.py` / `prompts.py` / `json_render.py` / `app.py` / `pyproject.toml` / `__init__.py`。
7. 真实配置 sha256 在探针前后一致（凭据不打印）。

## 五、回退与备份

- 改动前备份：`~/.hermes/skills/.curator_backups/clip-json-collapse-20261201/`（源码 tar 3.6M + 配置 tar 191K，均已校验）。
- 9 票基线回退脚本仍在：`~/.hermes/cache/scratch/clip-cards-rollback-20261201/rollback.sh`。
- 未 commit、未 push；0.2.55 包已打（本改动若发布需新版本）。
