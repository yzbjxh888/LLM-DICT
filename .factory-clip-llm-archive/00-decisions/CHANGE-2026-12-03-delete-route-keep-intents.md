# 变更：删模板改为保留查询方式、只清引用（2026-12-03 最终版）

## 背景：策略反复
- 我最初（14:5x）：删模板时若被引用则**拦截不让删**
- 15:07 另一会话：改成**连带删除整个查询方式**，并把 test_studio_fixes 老门也改成连带删断言
- 用户看后明确反对："不能连同意图一起删除"，并澄清：查询方式依赖决策模型路由；模板分"来自决策模型"和"自由模板"，自由模板可任意删除，删时只清除查询方式的子项，不删查询方式

## 用户最终拍板（本轮 clarify 确认）
- 来自决策模型的模板（出厂绑定）→ 不可删（保留原保护）
- 自由模板（自建）→ 可任意删除
- 删自由模板时：
  - 查询方式本身**一律保留**
  - `template_route` 指向被删模板 → 清空（回落主路由）
  - `primary_route` 指向被删模板 → 改指「通用解析」兜底
  - `includes` 里的子项 → 移除对应项，其它项保留

## 改动
`src/clipllm02/studio/settings_dialog.py::_delete_route`：
- 删掉"连带删除"分支（kept/cascaded）
- 改为遍历 intents 就地清理引用，计数 cleaned
- 提示语："已删除模板 X，N 个查询方式已保留并清除对该模板的引用。"

## TDD
`tests/test_delete_route_template_route_guard.py` 重写 3 门（TestDeleteRouteKeepsIntents）：
- 所有查询方式保留 + 引用清/降级、无引用可删、出厂模板仍不可删
- RED 1 failed → GREEN 3 passed → 反证（不降级）RED → 还原 GREEN

`tests/test_studio_fixes.py::test_add_and_delete_route_template` 老门同步更新：
- 从"引用它的查询方式应被连带删除"改为"保留 + primary_route 降级通用解析 + template_route 清除"
- 复验 1 passed

## 哈希门禁
`tests/test_json_boxes_collapse.py` settings_dialog.py 期望：
`d0155430…04c8`（连带删版）→ `50b5c2ac…48f9`（保留版）

## 验证
- 相关套件 + 冻结门：47 passed / 10 subtests
- 全量两段：part1 8 failed/411 passed + part2 8 failed/762 passed
  - 0 新增失败；失败全为长期基线 + v22/v23 真实配置漂移（本轮未动真实配置）

## 边界
- 备份：`~/.hermes/skills/.curator_backups/clip-delroute-keep-intents-20261203-151902/`
- 未 commit/push/打包；未改真实配置；凭据未触碰
