# 变更：删除模板保护补上 template_route 引用检查（2026-12-03）

## 问题
用户报告"命令行解释"模板（MLHJS）删不掉。排查发现 `_delete_route`（settings_dialog.py:1749）的引用检查只看 `primary_route` 和 `includes`，**漏了 `template_route`**——这是票 24 把"主路由"和"模板路由"拆成两个字段后的遗留。

后果：查询方式只通过 `template_route` 引用模板时（如 custom.1 主路由=代码、模板路由=MLHJS），删模板不会被拦，会留下悬空引用。

## 改动
`src/clipllm02/studio/settings_dialog.py:1749-1757`：
- `used` 检查加入 `or i.get("template_route") == route_id`
- 提示文案改为"请先在「查询方式」里把这些条目的主路由或所用模板改掉"

## TDD
新增 `tests/test_delete_route_template_route_guard.py`（2 门）：
1. `test_template_route_reference_blocks_delete`：只有 template_route 引用时应拦下
2. `test_no_reference_allows_delete`：无引用时应能删（防保护写过死）

- RED：1 failed（模板被误删）/1 passed
- GREEN：2 passed
- 反证：去掉 template_route 检查 → 1 failed / 1 passed；还原 → 2 passed

注：测试夹具需自建模板（出厂所有模板都带 `source_from_decision_model` 不可删），从"通用解析"深拷贝后去掉绑定标记。

## 哈希门禁同步
`tests/test_json_boxes_collapse.py` 里 settings_dialog.py 期望哈希：
`4353b692…3529d` → `bf18147e…6d42`

## 验证
- 相关套件 33 passed / 2 subtests
- 冻结门 13 passed / 8 subtests
- 全量两段：part1 8 failed/410 passed + part2 8 failed/762 passed
  - 16 失败全为长期基线 + v22/v23 真实配置漂移（本轮未动真实配置）
  - 与上轮失败清单逐条相同，无新增失败

## 边界
- 备份：`~/.hermes/skills/.curator_backups/clip-delroute-template-route-20261203-145459/settings_dialog.py`
- 未 commit/push/打包；未改真实配置；凭据未触碰
