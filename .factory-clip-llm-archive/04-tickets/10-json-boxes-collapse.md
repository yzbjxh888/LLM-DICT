# 10: 两个 JSON 编辑框改为「高级设置」折叠区

**What to build:** 用户打开设置时，「决策模型配置」的 JSON 框+说明+派生按钮、以及模板页的 JSON 框，都默认收在一个可展开的「高级设置」区里；点一下展开，外观与展开态行为和现在完全一样。类别卡、字段卡、显示名照常可见。隐藏的只是视觉占位，`_instructions`、`prompt` 正文、`query_type` 三个字段的编辑与保存能力一点不少。

**Blocked by:** None（can start immediately）

**Status:** done

- [x] 写代码前已用 vision_analyze 打开 `.factory/05-reference/ui-collapse-json-boxes/` 下两张 before 截图（强制门禁）
- [x] 两处折叠区默认收起，点击标题可展开/收起，展开态与现状视觉一致
- [x] 决策页：`决策模型配置` 标题与类别卡常显；说明文字+平铺 JSON 框+`保存并派生模板` 按钮收进折叠区且仍可用
- [x] 模板页：显示名 QLineEdit 与字段卡常显；`route_prompt` JSON 框收进折叠区，`prompt` 与 `query_type` 仍可改并保存生效
- [x] 折叠只改 `setVisible`；`textChanged` 接线、`setPlainText` 回填、`blockSignals`、保存/派生链均未改
- [x] 折叠/展开不触发误 dirty，不影响字段卡操作
- [x] TDD RED→GREEN；全量 pytest `9 failed, 1053 passed, 177 subtests` 不退化
- [x] 冻结文件（settings/prompts/json_render/app/pyproject/__init__）哈希与基线相同
- [x] 真实配置 sha256 探针前后一致，未打印密钥

## 验证记录（2026-12-01）

- 截图门禁：已用 vision_analyze 打开两张 before 图；现状是常显、无折叠控件的纯文本 JSON 面板。
- 落地方式：两处 checkable「高级设置」按钮放进子布局；被折叠的控件仍是各自页面的顶层 widget，只按 `setVisible` 切换。这样默认收起，同时不破坏 v13/v14 的顶层顺序门禁。
- 改动文件：`src/clipllm02/studio/settings_dialog.py`（仅 UI 容器、两个 toggle 槽）、`tests/test_json_boxes_collapse.py`（新增 13 个门禁）。冻结文件一行未动。
- TDD：RED `8 failed, 5 passed, 6 subtests`（8 项均具名「缺少折叠控件」）；修正两处测试夹具（路由下拉初始无选中）后 GREEN `13 passed, 6 subtests`。
- 反证：临时破坏 7 处生产行（两处 hide、两处 setVisible、objectName、派生按钮接线、模板保存接线）均得到具名失败；逐次还原后 settings_dialog.py 的 sha256 与破坏前一致（e01aac45…5494fd8），`COUNTERPROOF_REMOVE` grep 0 命中。
- 全量 pytest：基线 `9 failed, 1053 passed, 177 subtests` → 最终 `9 failed, 1066 passed, 183 subtests`。failed 数持平（同为既有 9 项，均是缺失旧队列 `.factory` 制品），passed +13、subtests +6。命令：`QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest -q 2>/dev/null`。
- 冻结哈希：6 个冻结文件前后 sha256 逐一相同，并由门禁 `test_frozen_file_hashes_match_baseline` 独立守护。
- 真实配置：`~/.config/clip-llm02/settings.json` 的 sha256 前后一致（d174951c…a5f5b），mtime 未变；全程未打印配置内容或密钥。
- 六态：默认收起 / 展开 / 空内容 / 成功保存 / 错误常驻 ⚠ / 禁用态不回归，均有对应可运行门禁。
- 未 commit、未 push、未做 deb。
