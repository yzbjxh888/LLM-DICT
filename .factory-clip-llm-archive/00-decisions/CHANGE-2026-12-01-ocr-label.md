# CHANGE：图片 OCR 显示名体现公式/LaTeX 能力

状态：已按用户 clarify 确认
日期：2026-12-01
仓库：/home/zhang/Vault/Code/clip-llm0.2-dev-workbuddy

## 一、用户诉求（原文）

> 为什么图片识别的latex组装排在第一位的设置没了？
> 在复制图片或截图后会进入初判界面，而之前排在第一位的是图像识别后进行文本提示词组装的公式识别功能。...虽然我也可以在查询方式中自己组装，但如果恢复出厂设置的时候我怕别人无法理解。

clarify 确认：**把 image.ocr 的显示名改成「提取文字与公式（LaTeX）」，不改功能、不改 prompt**。

## 二、根因调查（不是 bug，是历史改名 + 标签误导）

菜单第一位机制 `suggest.py:357-366`：`menu.default_intent_policy="last_used"`，第一位优先取「上次用的」，首次取 `suggested_intent`。实测纯图片输入 `suggested_intent=image.ocr`、`default_intent=image.ocr`——**公式识别一直排第一位，没变过**。

变的只是**显示名（label）**：
- 最老 v0.2.6：图片意图有独立的 `image.formula`（识别公式并解释，order 20）、`image.ocr`、`image.translate`、`math.legacy`（综合公式解析 LaTeX 模板）。
- v0.2.45 起：`image.formula/translate/chart` 被删，公式能力合并进 `image.ocr`，其 label 变成「提取图片中的文字」——**看不出能识别公式**。
- `image.ocr` 的 prompt 一直写着「请识别图片中的文字和数学公式，以 LaTeX 格式输出」——功能在，只是名字误导。

所以用户记忆里「以前第一位是公式识别」= 老版独立的公式项；现在第一位还是同一个位置（image.ocr），只是名字看不出来。诉求是恢复出厂后「别人一看就懂」。

## 三、决定

1. 把 `image.ocr` 的 `label` 从「提取图片中的文字」改成「**提取文字与公式（LaTeX）**」。
2. 只改 label 字段，三处：
   - `spec/builtin_intents.json` 的 image.ocr 条目（约 856 行）
   - `spec/builtin_settings.json` 的 image.ocr 条目（约 1634 行）
   - 当前真实配置 `~/.config/clip-llm02/settings.json` 的 image.ocr 条目
3. **不改** prompt_override / hint / 功能 / order / enabled / 任何其它字段；代码里的两处注释（`app.py:1156`、`settings.py:515`）不是显示来源，不动。
4. 不改菜单排序逻辑，不改 default_intent_policy，不动票 21/22 的基线。

## 四、验证标准

1. 三处 image.ocr 的 label 都是「提取文字与公式（LaTeX）」；其它字段逐键不变（凭据哈希不变、不打印值）。
2. 菜单实测：纯图片输入 → 第一位仍是 image.ocr、label 显示新文案；prompt 未变。
3. 全量 pytest 基线不退化（当前 9 failed/1143 passed，失败项同名）。
4. spec 凭据扫描 0 命中；冻结 6 文件 + 判据三文件哈希不变。
5. 未 commit、未 push、未做 deb（本票只改 label，是否重新打包另行决定）。

## 五、备份

- 本票前：`~/.hermes/skills/.curator_backups/clip-label-fix-20261201-190255/`（源码 + 配置）
