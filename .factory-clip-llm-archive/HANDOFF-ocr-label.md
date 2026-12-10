# HANDOFF — 图片 OCR 显示名体现公式/LaTeX（交给 superpowers）

> 本文件自包含。新会话只需读本文件 + 它指向的 CHANGE。

## 1. 任务与用户拍板

用户发现复制图片后初判菜单第一位叫「提取图片中的文字」，看不出能识别公式，担心恢复出厂后别人不理解。查明：第一位一直是 `image.ocr`（没变过），只是 label 从老版的「公式识别」改成了「提取图片中的文字」。

clarify 确认：**把 label 改成「提取文字与公式（LaTeX）」，不改功能、不改 prompt**。

证据（根因调查 + 版本演变 + 实测）：`.factory/00-decisions/CHANGE-2026-12-01-ocr-label.md`。

## 2. 实施要点（极简 label 改动）

把 `image.ocr` 意图条目的 `label` 字段从「提取图片中的文字」改成「**提取文字与公式（LaTeX）**」，**只改这一处字段，三处**：
1. `spec/builtin_intents.json` 的 image.ocr 条目（约 856 行）
2. `spec/builtin_settings.json` 的 image.ocr 条目（约 1634 行）
3. 真实配置 `~/.config/clip-llm02/settings.json` 的 image.ocr 条目

**绝对不改**：prompt_override / hint / order / enabled / 任何其它字段；代码里 `app.py:1156`、`settings.py:515` 的注释不是显示来源，不动；菜单排序逻辑、`default_intent_policy`、票21/22 基线不动。改完用字节级替换（只替换 `"label": "提取图片中的文字"` 且确认只命中 image.ocr 这一条），别用脚本重排 JSON（会破坏 byte 级 round-trip）。

## 3. 验证标准

1. 三处 label 都是新文案，image.ocr 其它字段逐键不变；凭据哈希不变（不打印值）。
2. 菜单实测：纯图片输入 → 第一位 image.ocr、label 新文案、prompt 未变。
3. 全量 pytest 基线不退化（当前 9 failed/1143 passed，失败同名）；spec 凭据 0 命中；冻结 6 文件 + 判据三文件哈希不变。
4. 不 commit/push/deb。

## 4. 备份与回退

- 本票前：`~/.hermes/skills/.curator_backups/clip-label-fix-20261201-190255/`
- 当前 HEAD `6a2db33`，版本 0.2.56（已打包，本票是否重打包另行决定）。

## 5. 交互约束

只做这一票，不改功能，不提前合并。
