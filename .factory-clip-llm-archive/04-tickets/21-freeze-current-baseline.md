# 21: 把当前配置固化为新出厂基线（9 类、脱敏凭据、恢复按钮重指向）

**What to build:** 「恢复初始设置」以后回到**你现在调好的这份配置**（9 类无「代码」），不再是旧的出厂 10 类；但新出厂基线里**不含 apikey / base_url / api_url**（清空），恢复时再把当前凭据回填，不会把模型配置抹掉连不上模型。

**Blocked by:** None（can start immediately）

**Status:** done

- [x] 写代码前已读 `.factory/00-decisions/CHANGE-2026-12-01-buttons-and-baseline-freeze.md` 的基线差异盘点段落，以及 factory-change-verify 的 `references/baseline-freezing.md`
- [x] 以当前真实配置为源固化进 spec：9 类（无「代码」）、10 路由、35 意图、当前提示词/阈值/开关/字段值；**只**脱敏 api_key/base_url/api_url，max_tokens/hotkeys 等保留
- [x] 凭据脱敏验证：spec 与源码 tar 扫描真实凭据前缀 **0 命中**（deb 未构建，见披露）
- [x] 恢复按钮 `_confirm_factory_reset` 从 `load_defaults().as_dict()` 重建 + 回填当前凭据；凭据字段定义放**单一数据表**
- [x] 端到端（临时 config home）：污染提示词 → 点恢复 → 调好的定型回来且每个凭据字段都在
- [x] 门禁迁移：固定值期望改、断言保留、票内记录；不放宽质量带
- [x] 票内明确披露语义变化
- [x] TDD RED→GREEN；两段全量合计 `9 failed, 1118 passed, 183 subtests` 不退化（本票后 1136 passed）；真实用户配置未被冻结改写
- [x] 打包 tar 后扫凭据 0 命中；未 commit、未 push、未做 deb

## 备份与前置校验

- `~/.hermes/skills/.curator_backups/clip-baseline-freeze-20261201/`：`builtin_settings.json.before`、`source-before-freeze.tar.gz`、`user-config-before-freeze.tar.gz` 三个都在；
  `gzip -t` 两个 tar 均 OK，`tar tzf` 能看到 `src/…` 与 `settings.json`，`stat` 记录尺寸/时间。
- spec 改写前 sha：`builtin_settings.json adffdf39…712`；真实配置 `d501f498…637`。
- 改写前实测差异：spec 10 类/11 路由/0 意图（由 41 条派生）/无墓碑；真实配置 9 类/10 路由/35 意图/墓碑 `['代码']`。
  精确差异只有 `代码` 类别、`代码` 路由和 6 条 `code.*` 意图（`code.comments/complexity/legacy/rewrite/security/tests`）；policy 12 条规则不变。

## 固化内容

以真实配置为源，按仓库的 `json.dumps(..., ensure_ascii=False, indent=2)`（无末尾换行，改写前验证过 byte 级 round-trip）写入四个 spec 文件：

- `spec/builtin_settings.json`（`e4e9fcd9…963`）：9 类 / 10 路由 / 墓碑 `['代码']` / `desktop_*`、`json_escape_rules`、`legacy_rules`、`hotkeys` 等调好的运行时默认值；`desktop_max_tokens` 保留。
- `spec/builtin_intents.json`（`31d98284…060`）：35 条意图。
- `spec/builtin_policy.json`（`45f12e4d…ac0`）：12 条规则（与旧 spec 规则名集合完全相同）。
- `spec/builtin_search_providers.json`（`28284b23…06e`）：7 个 provider。
- 脱敏只清 8 个字段：`main_model_config.main_model_key/main_model_api_url`、
  `decision_model_config.main_model_key/main_model_api_url`、`desktop_api_key/api_url`、
  `desktop_vision_api_key/api_url`；不碰 `desktop_max_tokens`、hotkeys、rule 名里的 `secret/token_blob`。
- 扫描注意：URL 值的前 8 字符是 `https://`，会在 schema 里假命中。凭据扫描采用
  **scheme-aware 前缀**（有 `://` 则取 scheme 后 8 字符，否则取前 8 字符）：
  spec 全部 JSON **0 命中**；新建源码 tar（src/spec/tests，1.6 MB）**0 命中**。
- 未构建 deb（按用户「不做 deb」）：`dist/` 里的 0.2.46–0.2.55 都是既有旧包，不含本次 spec，不能作为本次扫描证据。

## 恢复按钮

`_confirm_factory_reset` / `_reset_to_baseline` 在票 20 前已是「从 `load_defaults().as_dict()` 重建 +
`_RESET_KEEP_CREDENTIALS` 单一数据表回填（草稿→磁盘回退）」的实现；本票不改这段逻辑，只把
二次确认文案里的「回到出厂 10 类」改成「回到出厂 9 类」（`settings_dialog.py:3100`）——
子代理迁移的 `test_factory_reset_confirm` 期望 9 类后仍失败，这是唯一一处生产字面量迁移。

## 门禁迁移（改期望值、保断言）

只改测试期望，不删断言、不加 skip/xfail、不放宽质量带。迁移后的事实：9 类 / 10 路由 / 35 意图 / 49 个出厂字段；代码类文本归入 `通用解析`；短内容初判默认 `decision_model`。

- 并行迁移（子代理，每批仅改自己列出的测试文件）：
  - `test_pedagogical_templates_v28.py`、`test_prompt_unify_v27.py`、`test_factory_template_restore_v9.py`
    → 从 EXPECTED/路由集合里去掉 `代码`（9→8 模板、10→9 路由），相关注释/方法名同步；提示词语义标记断言保留。
  - `test_decision_model_source_tag_v11.py`、`test_decision_category_delete_chain.py`、`test_chinese_ids.py`、
    `test_decision_model_json.py`、`test_domain_chips_v12_core.py`、`test_systemone_interface.py`
    → 类别 10→9、badge/tag 11→10、把已退役的 `代码` 删除目标换成仍在出厂里的 `中文词语`，四环删除断言保留。
  - `test_category_card_create.py`、`test_category_card_delete.py`、`test_category_card_edit.py`、
    `test_factory_reset_confirm.py`、`test_field_card_create.py`、`test_studio_fixes.py`
    → 卡片数 10→9、确认文案 10 类→9 类、字段库 54→49、意图下限 40→35。
  - `test_content_dimensions.py`、`test_code_formula_corpus.py`、`test_vision_prompt.py`、
    `test_short_classifier_switch.py`、`test_remove_domain_classifier_v21.py`、`test_studio_hardening.py`、
    `test_removed_decision_categories_tombstone.py`
    → 代码文本期望 `代码`→`通用解析`，工厂计数 11/41→10/35，墓碑用例主体改为仍在出厂的 `化学物质`；
      `test_short_classifier_switch` 的非法值回退期望改为 `decision_model`。
  - 我补充迁移一处子代理没覆盖的 subtest：`test_vision_flow.py` 的 OCR 代码样例 `代码`→`通用解析`
    （首次两段合计 10 failed，定位到该 SUBFAILED 后修正，才回到 9）。
- 子代理结果由我复核：跑了完整两段而非只信其自报；抽查 `test_studio_hardening.py` /
  `test_content_dimensions.py` 的 diff，确认只换期望值和用例主体、断言数量未减少。

## 语义变化披露（用户可见）

1. 新出厂**没有「代码」类别/路由**，6 条 `code.*` 意图也不再随出厂提供；代码类输入现在落到兜底 `通用解析`。
2. 新出厂 `short_classifier_source = decision_model`、`decision_model_enabled = True`、
   `local_classifier_enabled = False`：全新安装与「恢复初始设置」后的短文本初判依赖环境变量提供的模型密钥；
   这不是回归，是固化当前配置带来的默认值变化，可回退但需另开票。
3. 新出厂携带 `removed_decision_categories = ['代码']` 墓碑；该类别已不存在，墓碑仅保留迁移语义。
4. 凭据仍为空，恢复时会从当前草稿/磁盘回填；真实用户配置未被本次冻结改写。

## TDD 与反证

新增 `tests/test_baseline_freeze_v21.py`（6 门）：
- RED 3 门：出厂 9/10/35 且无 `代码`；墓碑含 `代码`；spec 无真实凭据前缀。
- GREEN at RED 3 门：端到端恢复回定型 + 每个凭据字段保留；凭据表覆盖全部 8 字段。

RED：`3 failed, 3 passed`（干净具名失败）。GREEN `6 passed`。
反证（临时改生产/spec、按字节还原）：
- 把恢复基线改成当前草稿 → 恢复形状门失败；
- 从凭据表删两个字段 → 覆盖门失败；修正门禁后（期望值改为硬编码常量而非从生产表派生）再删 →
  **同时**使凭据保留门失败，证明它不再「空==空」虚假绿；
- 在 spec 的合法 JSON 字符串里注入一个真实凭据前缀 → 仅扫描门失败；
- 还原后 dialog sha `244d6c25…d720`、spec sha `e4e9fcd9…963` 与改前一致，标记 grep 0。

## 全量验证（两段，项目自身 runner）

- 段一（47 文件）：`8 failed, 457 passed, 136 subtests`
- 段二（47 文件）：`1 failed, 679 passed, 47 subtests`
- **合计**：`9 failed, 1136 passed, 183 subtests`；基线 `9 failed, 1130 passed, 183 subtests`
  → failed 不变、passed +6（本票六门）。9 条失败逐条与基线同名。
- 冻结 6 文件 sha256 与基线一致；真实配置 sha256 `d501f498…637` 前后一致（未打印密钥）。
- 未 commit、未 push、未构建 deb。
