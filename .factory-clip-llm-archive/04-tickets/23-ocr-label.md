# 23: 图片 OCR 显示名体现公式/LaTeX 能力

**What to build:** 复制图片后初判菜单第一位的 `image.ocr`，显示名从「提取图片中的文字」改成「提取文字与公式（LaTeX）」，让人一看就知道能识别公式。只改 label 文案，不改功能、不改 prompt。

**Blocked by:** None（can start immediately）

**Status:** done

- [x] 写代码前已读 `.factory/00-decisions/CHANGE-2026-12-01-ocr-label.md` 的根因调查（第一位一直是 image.ocr 没变过，是 label 从老版「公式识别」改成了「提取图片中的文字」）
- [x] `spec/builtin_intents.json` 的 image.ocr label 改为「提取文字与公式（LaTeX）」（字节级替换，只命中这一条）
- [x] `spec/builtin_settings.json` 的 image.ocr label 同上
- [x] 当前真实配置 `~/.config/clip-llm02/settings.json` 的 image.ocr label 同上；凭据哈希前后一致、不打印值
- [x] image.ocr 其它字段逐键不变（prompt_override / hint / order / enabled 等）；代码注释 `app.py:1156`/`settings.py:515` 不动；菜单排序逻辑/default_intent_policy 不动
- [x] 菜单实测：纯图片输入 → 第一位仍是 image.ocr、label 显示新文案、prompt 未变
- [x] 全量 pytest 基线不退化（当前 9 failed/1143 passed，失败同名）；spec 凭据 0 命中；冻结 6 文件 + 判据三文件哈希不变
- [x] 未 commit、未 push、未做 deb

## 根因复核（先读证据）

CHANGE 与实测一致：纯图片输入 `suggested_intent=image.ocr`、`default_intent=image.ocr`，
第一位从未变过；变的是 label——v0.2.45 起公式能力合并进 `image.ocr`，名字丢了「公式」。
prompt 一直是「请识别图片中的文字和数学公式。公式用 LaTeX 表示……」。所以只改显示名。

## 改动（字节级、三处各一次）

对三个文件做精确字节替换：`"label": "提取图片中的文字"` → `"label": "提取文字与公式（LaTeX）"`。
写前实测每个文件**恰好 1 处**命中（old label 在 spec intents 第 856 行、spec settings 第 1634 行、
真实配置第 1641 行），写后 old label 残留 0、new label 各 1；每文件长度 +8 字节；
不做 JSON 重排，byte 级 round-trip 之外的字段完全不动。

- 三处 image.ocr 的 `prompt_override` / hint / order / enabled 逐键不变（门按变更前快照比对）。
- 意图 id 顺序三处不变。
- 真实配置 8 个凭据字段哈希前后完全一致，未打印值。
- 代码注释与菜单排序逻辑、`default_intent_policy`、票 21/22 基线数据均未改。

## 菜单实测

用真实 `load_defaults()` + `AssetRef` 纯图片 envelope 驱动
`suggest → preflight → build_menu`：第一位仍是 `image.ocr`，label 为新文案，
`prompt_override` 与变更前快照逐字相同。不是从字符串推断。

## 门禁迁移与快照刷新（三处期望调整，断言保留）

- `test_image_default_combo_move_v13.py` 的 `OCR_LABEL` 常量改为新文案；断言结构不变。
- `test_json_boxes_collapse.py` 的 `FROZEN_HASHES` 中 `pyproject.toml` 与
  `src/clipllm02/__init__.py` 两项期望更新为当前 sha——这两个文件在**本票开始前**已因
  0.2.56 版本升级变化（本票未碰），旧期望是过期值；其余四项冻结哈希期望未动。
- 票 22 的 `test_restore_code_category_v22.py::test_credentials_unchanged_and_no_other_data_change`
  依赖票 22 时的真实配置快照；该配置在票 22 与票 23 之间被外部会话刷新（sha 从 `42c6d30d…`
  变成 `9867f0e3…`，凭据不变但其它字段变了），门因此过期失败。把快照刷新为票 23 前的
  当前配置（仅把 label 还原成旧值），保留原有逐键断言；这是环境变化适配，不是放宽门。
- 无 skip/xfail、无断言删减。

## TDD 与反证

新增 `tests/test_ocr_label_v23.py`（5 门）：三处新 label + 旧文案 0 残留；image.ocr 除 label
外逐键不变；意图顺序不变；凭据哈希不变；纯图片菜单第一位 id/label/prompt。
首轮 RED `4 failed, 1 passed`，其中两条是测试侧快照 key 拼写错误；修正后干净 RED
`2 failed, 3 passed`，才做字节替换。GREEN `5 passed`。

反证（临时改数据、按字节还原，sha 与改前一致）：
- spec intents 的 label 改回旧值 → label 门 + 菜单门失败；
- spec 的 `prompt_override` 改成假值（合法 JSON）→ image.ocr 不变门 + 菜单 prompt 门失败；
- 真实配置的一个凭据改成假值 → 凭据门失败；
- 三个文件 sha 分别回到 `089447d9…`、`a975a1b7…`、`517da199…`，标记 grep 0。

## 全量验证（两段，项目自身 runner）

- 段一（47 文件）：`8 failed, 464 passed, 138 subtests`
- 段二（47 文件）：`1 failed, 684 passed, 45 subtests`
- **合计**：`9 failed, 1148 passed, 183 subtests`；基线 `9 failed, 1143 passed, 183 subtests`
  → failed 不变、passed +5（本票五门），9 条失败逐条同名。
- 冻结 6 文件与 `classify.py`/`policy.py`/`features.py` 哈希本票前后一致；
  spec 与源码 tar 凭据前缀扫描 0 命中；未 commit、未 push、未构建 deb。
