# 核实记录：方案 X 已由其它会话实施（2026-12-04）

## 重要：本次会话没有实施 X，只做了核实 + GOLDEN 更新

用户选 X 后，我读代码发现三处改动**已经存在**（git status 显示未提交）：
- `prompts.py:256-270`：删掉 `if not intent.prompt_override.strip()`，有 override 时也发字段要求 ✅
- `settings_dialog.py:1731`：`_add_route` 调用 `_fill_generic_fields(pack)` ✅
- `settings_dialog.py:1696`：`_add_route` 校验放宽为中文 ID（挡 `: , |` 空格）✅
- 新测试 `tests/test_align_manual_paths.py`（3 门）已存在

**结论**：X 已由别的会话/superpowers 实施，我未冒领。本轮只做验证和修复一个副作用。

## 发现并修复：票 24 GOLDEN 快照失效

- 现象：`tests/test_template_route_split.py::TestGate1Compatibility::test_no_override_prompts_are_byte_identical_to_pre_change` 稳定失败（`chem.naming` hash `72298f20…` != 实际 `a9cbdfeb…`）
- 诊断（实测）：
  - X 让 26 个"有 override"意图的 prompt 增加字段写作要求段
  - 去掉这段后 hash 精确还原 GOLDEN 值 → **X 只加字段要求，无破坏**
  - GOLDEN 是票 24 在 X 之前录的快照，X 主动改变了前提 → 快照需更新
- 处理：脚本更新 `tests/_template_route_golden.py` 里 26 个 hash（只改 hash，`query_type`/`fields` 断言不动）
- 备份：`~/.hermes/skills/.curator_backups/clip-align-x-20261204/_template_route_golden.py.before`
- 结果：票 24 门 19 passed / 2 subtests 全绿

## 验证结果
- 对齐门 `test_align_manual_paths.py`：3 passed
- 票 24 门 `test_template_route_split.py`：19 passed
- 冻结哈希门 `test_json_boxes_collapse.py`：13 passed / 8 subtests
- 全量两段：part1 8 failed/416 passed/129 subtests + part2 8 failed/754 passed/58 subtests
  - 全部失败为 v22/v23 真实配置漂移（真实配置 label '提取文字与公式' vs spec '提取文字与公式（LaTeX）'、sha 67186917ad8b）+ 长期基线
  - 收集总数 1186（比之前多 26 个新门，分段边界变了，passed 数不可直接比）
  - 与本轮 GOLDEN 更新无关

## 边界
- 本轮只改：`tests/_template_route_golden.py`（26 hash）
- 未 commit/push/打包；HEAD f71172d；0.2.59 包是旧的（不含 X/票24）
