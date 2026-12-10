# CHANGE：修复自建模板字段无法编辑（2026-12-03）

## 用户现象（截图）
提示词模板页新增空白模板 `my_route` 后：
- 底部红色横幅「类别不存在：my_route」
- 自建字段失败
- 「+新增字段/自建字段」都无效，字段无法调节
- 用户本想通过"自建字段 + 查询方式复用模板"绕开，但字段层卡死

## 根因（实测铁证）
`cards.py:169` 的 `_require_route`：
```python
def _require_route(data, category_id):
    cid = str(category_id or "").strip()
    _require_category(data, cid)      # ← 罪魁
    pack = (data.get("routes") or {}).get(cid)
```
4 个字段操作函数（add_field/edit_field/delete_field/move_field）全走 `_require_route`，都先要求 route_id 也是 `decision_model_categories` 的键。

- `+新增模板`（settings_dialog.py:1680）允许自由命名 route（`my_route`）→ 合法 route
- 但 `my_route` 不是 category → `_require_category` 抛「类别不存在：my_route」→ 字段操作全废
- 内置模板没事：10 个类别恰好是 10 个 route（图片识别另路），所以 `_require_category` 都通过

架构 bug：模板页允许自由新建 route，字段层却强制 route_id ∈ 类别。

## 修复
`cards.py` 的 `_require_route` 去掉 `_require_category`，改为只验证 route 存在：
```python
pack = (data.get("routes") or {}).get(cid)
if not isinstance(pack, dict):
    _reject(f"类别不存在：{cid}")   # 措辞不变，兼容既有测试/调用方
```
- 自建模板 `my_route` 的增/改/删/排序字段全部放行
- 不存在的 ID 仍拒绝（措辞保持"类别不存在"）
- 不动任何配置、不动 UI、不动类别-模板同步逻辑

## 验证
- 新门 `tests/test_custom_route_field_edit.py` 4 个：自建 route 的 add/edit/delete 成功、不存在 ID 仍拒绝
- RED 3 failed（全是"类别不存在：my_route"）→ GREEN 4 passed
- 反证：恢复旧代码 3 failed、还原修复 4 passed，sha 一致
- 相关套件 69 passed（含旧门 test_category_field_cards_primitives 26 passed——旧行为未破坏）
- 端到端（offscreen Qt）：自建 route 加字段成功 + 自动出现在模板下拉（查询方式可复用）
- 全量 part1 8 failed/428 passed + part2 3 failed/725 passed
  - 失败为外部会话改真实配置导致的 v22/v23 门漂移（意图数 41↔42、label 无 LaTeX、sha 反复变）与 1 个长期基线，与本改动无关

## 边界
- 只改 `cards.py` + 新测试（README/pyproject/init/json_render/test_json_boxes_collapse 的改动是本次会话更早的 0.2.58 打包遗留，非本票）
- 未 commit/push/打包
- 备份：`~/.hermes/skills/.curator_backups/clip-custom-route-field-20261203-121051/`
