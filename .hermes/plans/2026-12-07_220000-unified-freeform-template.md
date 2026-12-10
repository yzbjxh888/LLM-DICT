# 自由模板单一事实源 + 字段驱动结构 + 生图链路 + 旧 HTML4 剥离 实施计划

> **For Hermes:** Use subagent-driven-development skill to implement this plan task-by-task.

**Goal:** 让 `FREEFORM_TEMPLATE`（提示词页那张可增删字段、可改字段写作要求的卡）成为全项目唯一的提示词结构事实源；决策模型只做路由；固定契约由字段描述对象渲染出来；模型返回的字段 JSON 同时驱动结果页与 md 结构；生图两段链路走同一张卡；最后剥离旧 HTML4/QTextBrowser 界面。

**Architecture:**
1. 在 `settings.data["freeform_template"]` 存唯一权威：`{prompt, fields, sections}`。字段是 `FieldDescriptor`（name/type/display_instruction/children），五种 type 决定请求形态和呈现形态。
2. `routes` 降级为路由预设（label / query_type / enabled / vision / domains），不再持有权威 prompt/fields/sections；迁移期保留只读 legacy 副本，清理阶段删除。
3. 所有入口（自定义、决策派生、新建子项/其他视角、普通查询、生图第一段）都从这一个权威取正文与字段，输出契约统一由 `CONTRACT_TEMPLATE.format(fields=render_field_descriptors(...))` 生成。
4. 结果页与知识库 md 各自新增一层"按字段 type 呈现"的渲染，不再按 JSON 值形状猜；`json_render.py` 冻结不动，仅作为 legacy 兜底。
5. 生图链路：第一段按通用契约请求 → 返回 JSON → 本地把 JSON 转成图表数据简报 → 第二段喂固定生图模板 → 结果页渲染，D 方案（纯概念随机/确定性示意值 + 说明）保留。

**Tech Stack:** Python 3.14 + PySide6/QWebEngine + QWebChannel，pytest，pyside6-rcc，GitNexus 图分析（项目 AGENTS.md 强制要求）。

---

## 0. 前置约束（每个任务都必须遵守）

- 工作目录：`/home/zhang/Vault/Code/桌面词典2`。所有 pytest / rcc 命令用项目 venv：`.venv/bin/python`、`.venv/bin/pyside6-rcc`。
- Git 仓库根在 `/home/zhang/Vault`（项目只是子目录）。提交时只用 `git add -- <本项目明确路径>`，禁止 `git add -A`，避免把 Vault 里的 Obsidian/book 文件带进去。
- 项目 AGENTS.md 要求：**改任何函数/类前先做 GitNexus impact，提交前做 detect-changes**。每个涉及代码的任务开头执行：
  ```bash
  cd /home/zhang/Vault/Code/桌面词典2
  node .gitnexus/run.cjs impact "符号名" --direction upstream --repo .
  ```
  提交前：
  ```bash
  node .gitnexus/run.cjs detect-changes --scope all --repo .
  ```
  出现 `partial: true` / `truncated: true` 必须重跑；HIGH/CRITICAL 风险要显式告警；`risk: UNKNOWN` 要用文本搜索复核，不许当"没人用"。
- 冻结主干（`tests/test_json_boxes_collapse.py:56-65`，**永不刷新哈希**）：
  - `src/clipllm02/models.py`
  - `src/clipllm02/studio/json_render.py` ← 这就是旧 HTML4/QTextBrowser 渲染器
  - `pyproject.toml`
  - `src/clipllm02/__init__.py`
- 变更登记制（同文件 `:72-201`）：`prompts.py`（票 32）、`settings.py`（票 32）、`settings_dialog.py`（票 32/35）、`app.py`（票 35/36/37/38/40/43/44/46，链尾 `7105d7ab…`）。凡改这四个文件，必须在对应 `changes` 追加一条：`ticket=47`、理由、before=上一条 after、after=改后实测 sha256，保持账连续。
- 任何返回给 JS 的 `@Slot` 必须声明 `result=str`（`src/clipllm02/studio/web/bridge.py`），否则 QWebChannel 按 void 处理，JS 拿到 null。
- 改过 `src/clipllm02/studio/web/pages/*.html` 必须重编 qrc：
  ```bash
  cd src/clipllm02/studio/web
  /home/zhang/Vault/Code/桌面词典2/.venv/bin/pyside6-rcc resources.qrc -o resources_rc.py
  ```
  并用 `QFile(":/pages/settings.html")` 与源文件逐字节比对；测试必须覆盖 qrc URL，不能只测 `file://`。
- 还原点：`dist/clipllm02-2026-12-07-2126-pre-unified-template-src.tar.gz`（21:26 备份，改动前）。每个阶段结束另打一份时间戳快照。
- 本轮不做视觉美化；只做语义、结构、呈现映射。

### 0.1 路由不变量（本计划不得触碰）

已取证：`policy.py:33-39` 的长度分流只看文本长度（0–80 短段、81–2000 中段、>2000 拦截），与提示词无关；`classify.py:230-287` 的 `classify_text` 走 `CATEGORY_RULES` 正则/特征，不读 `prompt`/`fields`；`desktop/gateway.py:469` / `:488-512` 的决策模型请求只发 `state` + 类别清单（id/label），不发提示词；`suggest.py:187-192` 限定决策模型只在短段启用，81–2000 与图片走本地分类、`state_sent=False`。

因此下列内容**禁止修改**，改了就是动路由事实源，超出本计划授权：

- `length_tier_of` 的三个阈值（`SHORT_TIER_MAX=80`、`MID_TIER_MAX=2000`）。
- `CATEGORY_RULES`、`content_kind_of`、`content_kind_allowlist`、`preflight` 的拦截规则。
- `routes` 的 `id` / `label` / `enabled` / `vision` / `domains` 字段，以及 `available_categories()` / `enabled_route_ids()` 的取值逻辑。
- 决策派生新类别时只可写入 `prompt` / `fields` / `sections`，不得改变类别 id 与判定规则。

本计划影响的是**路由决定之后**的三件事：发给模型的提示词正文与字段契约（`compose_prompt`）、结果页与 md 的呈现映射、生图第一段组装。81–2000 字符的查询判定路径完全不变，只是组装出的提示词与返回后的渲染改变。

阶段 A 完成时必须跑一条不变量回归：对同一批样本（短段 40 字、中段 150 字与 1900 字、超长 2100 字、图片）比较改动前后的 `FlowDecision`（length_tier / hard_block / classification_result）、`Suggestion.category`、`MenuModel` 推荐区与类别选项，要求逐字段相等。另记一处预期变化：`composition_hash` / `cache_key` 因字段来源改变而变化，首轮缓存未命中属正常，不算回归。

---

## 1. 阶段 A：唯一事实源的数据模型与迁移

### Task A1：新增 `freeform_template` 配置节 + 默认值

**Objective:** 在 settings 数据里建立唯一权威对象，默认取自 `FREEFORM_TEMPLATE`。

**Files:**
- Modify: `src/clipllm02/settings.py`（登记制）
- Modify: `spec/settings.schema.json`
- Test: `tests/test_freeform_source_of_truth.py`（新建）

**Step 1 — 写失败测试：**
```python
from clipllm02.settings import load_defaults

def test_freeform_template_is_canonical():
    d = load_defaults().data
    tpl = d["freeform_template"]
    assert "{custom_instruction}" in tpl["prompt"]
    assert isinstance(tpl["fields"], list) and tpl["fields"]
    assert set(tpl["sections"]) == {f["name"] for f in tpl["fields"]}
```

**Step 2 — 验证失败：**
```bash
.venv/bin/python -m pytest tests/test_freeform_source_of_truth.py -q
# 预期 FAIL: KeyError: 'freeform_template'
```

**Step 3 — 最小实现：**
在 `settings.py` 增加：
```python
def default_freeform_template() -> dict:
    from .prompts import FREEFORM_TEMPLATE
    fields = [{"name": "title", "type": "text"},
              {"name": "answer", "type": "text"},
              {"name": "sections", "type": "list"}]
    sections = {f["name"]: "" for f in fields}
    return {"prompt": FREEFORM_TEMPLATE, "fields": fields,
            "sections": sections}
```
在 `load_defaults()` 构造配置后调用 `data.setdefault("freeform_template", default_freeform_template())`；`spec/settings.schema.json` 的 `properties` 加 `"freeform_template": {"type": "object"}`。

**Step 4 — 转绿：**
```bash
.venv/bin/python -m pytest tests/test_freeform_source_of_truth.py -q
# 预期 1 passed
```

### Task A2：幂等迁移旧用户配置

**Objective:** 老配置缺 `freeform_template` 时从旧 `route_prompts` / `routes[*].fields` 一次性导入，用户已有权威对象绝不覆盖。

**Files:**
- Modify: `src/clipllm02/settings.py`（登记制）
- Test: `tests/test_freeform_source_of_truth.py`

**Step 1 — 测试：**
```python
def test_migration_imports_legacy_fields_once():
    data = {"routes": {"中文词语": {"fields": [
                {"name": "新字段", "type": "list"}]}},
            "route_prompts": {"中文词语": "用户写的提示词"}}
    out = migrate_freeform_template(data)
    assert out["freeform_template"]["fields"][0]["name"] == "新字段"
    out2 = migrate_freeform_template(out)
    assert out2 == out  # 幂等
```

**Step 2 — 预期 FAIL（函数不存在）。**

**Step 3 — 实现：** `migrate_freeform_template(data)`：权威缺失时用 `default_freeform_template()` 起步；若 `route_prompts` 有非空用户文本，写进 `tpl["prompt"]`；把第一个带非空 fields 的 `routes[*].fields/sections` 导入（只做一次，导入后打标 `freeform_template["migrated"] = True`）；在 `load_config()` 的迁移链里调用它，与 `migrate_template_routes()` 并列。注意：`migrate_template_routes` 仍保留，但阶段 B 起不再参与提示词来源。

**Step 4 — 验证：**
```bash
.venv/bin/python -m pytest tests/test_freeform_source_of_truth.py -q
# 预期 2 passed
```

### Task A3：`freeform_prompt()` 改读权威字段

**Objective:** 自定义/自由输入不再用写死的 `title/answer/sections`。

**Files:**
- Modify: `src/clipllm02/prompts.py`（登记制，`:382-432`）
- Test: `tests/test_freeform_source_of_truth.py`

**Step 1 — 测试：**
```python
def test_freeform_contract_uses_edited_fields(settings_with_edited_fields):
    c = freeform_prompt("解释欧式空间", settings=settings_with_edited_fields)
    assert "新字段(list)" in c.prompt
    assert "sections(text)" not in c.prompt
    assert c.query_type == "freeform"
    assert "新字段" in c.fields
```

**Step 2 — 预期 FAIL。**

**Step 3 — 实现：** 在 `freeform_prompt()` 内：
```python
tpl = (getattr(settings, "data", {}) or {}).get(
    "freeform_template") or default_freeform_template()
descriptors = normalize_fields(tpl.get("fields") or [])
body = FREEFORM_TEMPLATE.format(custom_instruction=custom,
    content=content or "（见随请求附带的输入内容）",
    style_hint=hint or "无") if mode == "instruction" else custom
contract = CONTRACT_TEMPLATE.format(
    query_type="freeform",
    fields=render_field_descriptors(descriptors))
composition_hash = hashlib.sha256(
    (custom + json.dumps(descriptors, ensure_ascii=False, sort_keys=True)
     + str(tpl.get("prompt") or "")).encode("utf-8")).hexdigest()
```
保留 `CONTRACT_MARKERS` 剥离子用户输入那段（prompts.py:399-402）不动；`fields` 用 `field_names(descriptors)`。

**Step 4 — 验证：** `2 passed`（含新增）。注意旧断言 `test_prompts.py:35` 仍应通过，因为默认字段未变。

### Task A4：决策模型派生路由改用权威模板

**Objective:** `sync_decision_model_templates` 与 `_fill_generic_fields` 不再写第二套字段。

**Files:**
- Modify: `src/clipllm02/settings.py`（登记制，`:802-807`、`:891-902`）
- Test: `tests/test_freeform_source_of_truth.py`

**Step 1 — 测试：** 派生一个类别后断言 `routes[rid]` 只有路由元数据、`freeform_template` 未被复制一份、派生意图的 `template_route` 指向 `general` 或空且 `compose_prompt` 仍出契约。

**Step 2 — FAIL。**

**Step 3 — 实现：** `sync_route_templates()` 不再给新路由注入 `new_template_prompt()`；派生路由不再 `_fill_generic_fields()` 复制 `GENERIC_TEMPLATE["fields"]`，只保留 `label/query_type/enabled/domains/vision/derived_template_source`。`GENERIC_TEMPLATE` 保留为兼容导出，但代码里只允许 `default_freeform_template()` 引用它一次（如果决定默认字段取 8 字段，则在这里改常量，别在别处改）。

**Step 4 — 相关测试**：
```bash
.venv/bin/python -m pytest tests/test_freeform_source_of_truth.py tests/test_decision_router.py tests/test_prompt_unify_v27.py -q
```
预期全绿；若旧测试断言出厂 8 字段，按新语义改写断言并说明理由。

### Task A5：四个入口统一到权威

**Objective:** 新建自由词、查询方式新增子项、新建其他视角、普通查询都从权威取正文/字段。

**Files:**
- Modify: `src/clipllm02/studio/web/settings_actions.py`（`:94-160`）
- Modify: `src/clipllm02/studio/web/pages/settings.html`（新增入口表单）
- Modify: `src/clipllm02/prompts.py`（`compose_prompt` 的 `template_route_id` 取值）
- Test: `tests/test_freeform_source_of_truth.py`

**Step 1 — 测试：** 分别新增子项/其他视角/自由词，断言落盘配置里没有重复 prompt 正文，只有 `freeform_template` 一份；`compose_prompt(intent, settings)` 的 `fields` 等于权威字段。

**Step 2 — FAIL。**

**Step 3 — 实现要点：**
- `settings_actions.addSettingItem` 的 `intent` 分支：`template_route` 默认 `""`（不再被 `migrate_template_routes` 填成类别）；`prompt_override` 默认 `""`。
- `view.*` 分支：`other_views[].prompt` 作为 `custom_instruction` 注入 `FREEFORM_TEMPLATE`，不再单独返回 `title/answer` 契约（prompts.py:262-273 的特例删除或改写）。**风险：** 与既有 `test_other_view_own_prompt.py` 冲突，需在实现时按新语义改写断言，并在提交信息里注明。
- `compose_prompt()`：正文取 `data["freeform_template"]["prompt"]`（若用户编辑过 `route_prompts[template_route]` 则视为 legacy 并在迁移阶段 A2 已并入权威，之后不再读）；字段取权威；`query_type` 取当前路由预设的 `query_type`，默认 `"freeform"`。

**Step 4 — 验证：** 相关测试 + qrc 重编后真页面点新增入口取证。

### Task A6：阶段 A 门禁

```bash
.venv/bin/python -m pytest tests/test_freeform_source_of_truth.py tests/test_prompts.py tests/test_decision_router.py tests/test_other_view_own_prompt.py tests/test_settings.py -q
node .gitnexus/run.cjs detect-changes --scope all --repo .
```
要求：无 `partial/truncated`；prompts.py / settings.py 账本已续票 47；全量 pytest 通过（基线 1475 passed，允许新增用例带来的增长）。

---

## 2. 阶段 B：字段三要素 + 设置页可编辑结构

> 你说的"字段三个选项"= ①【】里的字段名 ②描述/写作要求 ③数据类型结构（text/list/object/code/html，object 可挂 children）。①和②已可编辑，③要补。

### Task B1：把完整描述符送进 HTML

**Objective:** `routes_brief[]` 除 `fields`（名字数组）外再给 `field_specs`（完整 FieldDescriptor 数组）。

**Files:**
- Modify: `src/clipllm02/studio/web/settings_io.py:384-415`
- Test: `tests/test_field_structure_ui.py`（新建）

**Step 1 — 测试：**
```python
payload = build_settings_payload(settings)
pack = next(r for r in payload["routes"] if r["id"] == "中文词语")
spec = next(f for f in pack["field_specs"] if f["name"] == "义项")
assert spec["type"] == "object"
assert spec["children"]
```
**Step 2 — FAIL。**
**Step 3 — 实现：** `routes_brief.append({..., "field_specs": pack.get("fields") or []})`，gen.* 合成路由同样带；`fields` 名字数组保留，避免打断现有 DOM 测试。
**Step 4 — PASS。**

### Task B2：字段卡加类型下拉 + object 子字段编辑

**Objective:** 设置页提示词标签里能改每一字段的 type，并能增删 object 的 children。

**Files:**
- Modify: `src/clipllm02/studio/web/pages/settings.html:450-508`（`renderFieldCards`）
- Modify: `src/clipllm02/studio/web/bridge.py`（新增 `editSettingItem` slot）
- Modify: `src/clipllm02/studio/web/settings_actions.py`（新增 `edit_item` 的 `field` 分支）
- Modify: `src/clipllm02/cards.py`（新增 `edit_field_structure`）
- Test: `tests/test_field_structure_ui.py`

**Step 1 — DOM 测试（qrc URL，不是 file）：**
```python
# 用 QWebEngineView 加载 qrc:/pages/settings.html，喂 build_settings_payload
# 断言：每张字段卡有 select[data-field-type]，value 来自 field_specs
# 选 object 后出现 children 编辑区；点保存后桥接收到 editSettingItem('field', '中文词语:义项', {...})
```
**Step 2 — FAIL。**

**Step 3 — 实现：**
- HTML：每张卡加 `<select data-field-type>`，五个 option；`onchange` 调 `callSlot('editSettingItem', ['field', routeId+':'+fid, JSON.stringify({type, children})])`，再 `requestSettingsRefresh`。object 卡增加子字段文本域（每行 `name|type|写作要求`）。
- bridge.py：
  ```python
  @Slot(str, str, str)
  def editSettingItem(self, kind, ident, payload_json):
      self.editSettingItemRequested.emit(kind, ident, payload_json)
  ```
- settings_actions.py：`edit_item(kind, ident, payload_json)` 的 `field` 分支调 `cards.edit_field_structure(data, rid, fid, type, children)`。
- cards.py：
  ```python
  def edit_field_structure(data, category_id, field_id, field_type, children=None):
      cid, pack = _require_route(data, category_id)
      idx = _field_index(pack, field_id)
      out = copy.deepcopy(data)
      fields = list(out["routes"][cid]["fields"])
      item = dict(fields[idx])
      item["type"] = field_type
      if field_type == "object":
          item["children"] = children or []
      else:
          item.pop("children", None)
      fields[idx] = item
      _rewrite(out, cid, fields, dict(out["routes"][cid].get("sections") or {}))
      return out
  ```
  校验：type 必须在 `FIELD_TYPES`；children 每项必须有 name；至少保留一个字段。
- 上移/下移/删除按钮**保留现状**，不动它们的禁用态与二次确认。

**Step 4 — 验证：**
```bash
.venv/bin/python -m pytest tests/test_field_structure_ui.py tests/test_field_card_create.py tests/test_field_card_delete.py tests/test_field_card_reorder.py -q
```

### Task B3：重编 qrc 并做真页面核对

**Objective:** 防止"源码改了、程序还在读旧资源"（已踩过的坑）。

**Files:** `src/clipllm02/studio/web/resources_rc.py`（生成物）

```bash
cd src/clipllm02/studio/web
../../../../.venv/bin/pyside6-rcc resources.qrc -o resources_rc.py
cd -
.venv/bin/python -m pytest tests/test_ticket30_pages.py tests/test_category_query_tree.py tests/test_field_structure_ui.py -q
```
预期：qrc 逐字节一致、真页面有 `data-field-type`、12 组类别树仍完整。

---

## 3. 阶段 C：字段驱动的呈现（结果页 + md）

> `json_render.py` 是冻结主干，不能改。新增 `field_presenter.py` 承担"按字段 type 呈现"，chain 调用它；`render_json_result` 只在无描述符/legacy 时兜底。

### Task C1：新增字段呈现器

**Files:**
- Create: `src/clipllm02/studio/field_presenter.py`
- Test: `tests/test_field_driven_presentation.py`（新建）

**Objective:** 按字段声明的 type 生成 WebEngine 可渲染的 HTML4 兼容片段。

**Step 1 — 测试：**
```python
desc = [{"name": "senses", "type": "object", "children": [
            {"name": "field", "type": "text"},
            {"name": "sense", "type": "text"}]}]
data = {"senses": [{"field": "F理论", "sense": "..."}]}
html = render_fields(data, desc)
assert "<table" in html and "F理论" in html and "[{" not in html
```
**Step 2 — FAIL。**
**Step 3 — 实现映射：**
- `text` → `<p><b>label</b>：escaped value</p>`
- `list` → 标量 `<ul><li>`；元素为 dict 时按子键出 `<table>`（与 md 规则一致）
- `object` → 带 children 时按子字段出表格；无 children 时递归成小节
- `code` → `<pre>` + 转义，绝不走 `latex_to_unicode`
- `html` → 仅当值是受信任片段（本项目模型返回一律先转义，默认按 text 处理，`html` 类型暂按转义后的 `<pre>` 输出并在 UI 标注"需确认信任"）——保守，避免 XSS
- 所有值 `html.escape`；无描述符或值不是 dict 时返回 `""` 让调用方回退 `render_json_result`。

**Step 4 — PASS。**

### Task C2：结果页接字段呈现器

**Files:** Modify `src/clipllm02/studio/web/chain.py:1173-1200`

**Step 1 — 测试：** 喂一段含 object 子字段的 JSON，断言 `_render_response_html()` 输出含表格，且 `section_label_map` 的自定义标题仍生效（复用 `test_section_title_in_result.py` 场景）。

**Step 2 — FAIL。**

**Step 3 — 实现：**
```python
tpl = (data.get("freeform_template") or {})
descriptors = normalize_fields(tpl.get("fields") or [])
fragment = render_fields(parsed_json, descriptors,
                         labels=section_label_map(tpl.get("sections") or {}))
if fragment:
    return fragment
return render_json_result(...)  # 冻结渲染器兜底，签名不动
```
注意：`_deliver` 里 `data = json.loads(result.raw)` 已有；把 parsed dict 传给 `_render_response_html`，避免二次解析。

**Step 4 — 验证：**
```bash
.venv/bin/python -m pytest tests/test_field_driven_presentation.py tests/test_section_title_in_result.py tests/test_result_render_and_pairing.py -q
```

### Task C3：md 按描述符展开，修"义项"错乱

**Files:** Modify `src/clipllm02/studio/library.py:54-102`、`:163-215`；Modify `src/clipllm02/studio/web/chain.py:1070-1101`

**Objective:** `save_entry` 接可选 `descriptors`，对象数组展开成子表格而不是 `[{...}]` Python 字面量；最终 md 结构接近 `/home/zhang/下载/中文词语/2026-12-07_十二维空间_61e60f52.md`。

**Step 1 — 测试（新文件）：**
```python
md = to_markdown({"senses": [{"field": "F理论", "sense": "..."}]},
                 descriptors=[{"name": "senses", "type": "object",
                               "children": [{"name":"field"},{"name":"sense"}]}])
assert "| 字段 | 义项 |" in md or "| 字段 | 释义 |" in md
assert "[{'field'" not in md
```
**Step 2 — FAIL。**
**Step 3 — 实现：** `to_markdown(data, level=2, descriptors=None)` 按 name 建索引；`list[dict]` 且对应 descriptor 为 `object` 时，用 children 作为表头生成表格；children 缺项时用 union keys 兜底。`save_entry(..., descriptors=None)` 透传；`chain._save_library()` 从 `settings.data["freeform_template"]["fields"]` 取 descriptors 传入。

**Step 4 — 验证：** 用真实样例 JSON 生成 md，人工核对结构；`tests/test_library.py` 全绿。

---

## 4. 阶段 D：自定义 / 追问 / 生图链路收口

### Task D1：自定义输入走权威契约

**Objective:** `chain._on_custom` 经 `build_request_prompt → freeform_prompt` 自动拿到权威字段，不再写死三字段。

**Files:** Modify `src/clipllm02/studio/web/chain.py:444-459`；Test: `tests/test_custom_uses_canonical.py`（新建）

**Step 1 — 测试：** 用带 `list`/`object` 字段的 settings 调 `_on_custom`，断言 `events[-1]['record']['prompt']` 含这些字段的 type 描述、`query_type == 'freeform'`。
**Step 2 — FAIL（A3 完成后应自然 PASS，若没有说明还有写死点）。**
**Step 3 — 实现：** 通常无需改 chain；只需删掉任何残留的硬编码 fields。
**Step 4 — PASS。**

### Task D2：追问保持自由作答，但事实源仍是同一张卡

**Objective:** 追问 system 上半段来自权威卡，末尾按 `FOLLOWUP_TEMPLATE` 剥掉 JSON 契约，保留连续追问。

**Files:** Modify `src/clipllm02/prompts.py:104-128`（最小改动）、`tests/test_result_followup.py`

**Assumption（已按 A 方案执行，若你要改成"追问也出 JSON"请在执行前叫停）：** 追问不套 JSON 契约，否则连续追问会出现一串 JSON 卡片、不像对话。

**Step 1 — 测试：** `followup_system(canonical_system)` 仍以 `FOLLOWUP_MARKER` 开头、不含 `【输出契约`、保留卡里的角色/角度文案。
**Step 2 — 实现：** 只需让 `followup_system()` 找 `"【输出契约"` 的截断逻辑兼容新正文；不改 `FOLLOWUP_TEMPLATE` 字面。
**Step 3 — 验证：** `tests/test_result_followup.py tests/test_followup_freeform_truncation.py -q`。

### Task D3：生图第一段改回"通用契约请求"

**Objective:** 第一段用权威卡 + `CONTRACT_TEMPLATE` 真请求模型，返回字段 JSON；第二段把这个 JSON 转成图表数据简报后喂固定生图模板。

**Files:**
- Modify: `src/clipllm02/studio/web/chain.py:780-871`（`_editable_prompt_for_first_stage` / `_start_chart_request`）
- Modify: `src/clipllm02/studio/web/chart_conversion.py`
- Test: `tests/test_chart_two_stage.py`、`tests/test_chart_prompt_fallback.py`、`tests/test_plan_b_render_templates.py`

**Step 1 — 失败测试（记录型假网关）：**
```python
# 两段链路跑完后检查抓取到的 calls：
assert "【输出契约" in calls[0]["system"]
assert calls[0]["ok"] and calls[1]["ok"]
assert calls[0]["raw"].startswith("{")       # 第一段按字段 JSON 返回
assert "图表数据简报" in calls[1]["prompt"] or 结构化简报含标签
assert rec["brief_stage"] == "template:freeform"
assert rec["first_stage_error"] not in rec
```
**Step 2 — FAIL。**

**Step 3 — 实现：**
- 删除 `CHART_FIRST_STAGE_BOOTSTRAP` 的调用（可保留常量供兼容，但不再使用）；`_editable_prompt_for_first_stage` 改为返回权威 prompt + 字段契约（直接复用 `build_request_prompt` 的自由路径，避免第二份拼接）。
- `chart_conversion` 新增 `json_to_brief(raw_json)`：把字段 JSON 的 list/object 展平成带标签的简报文本，标量用 `_scalar`，不虚构数值；无法解析时回落原 `to_chart_brief`。
- `_start_chart_request` 的 `convert()` 里：第一段返回值先 `json_to_brief` → `brief_override` 交给 `_request`；图片输入第一段照样带 `image`。
- D 兜底 `synthetic_chart`（纯概念/公式 → 示意值 + 说明）保留，触发条件扩展为"第二段校验失败或第一段 JSON 无可用结构"。
- 固定模板 `render.static`/`render.interactive` 与 `spec/builtin_render_templates.json` **不改**（ADR-011）。

**Step 4 — 验证：**
```bash
.venv/bin/python -m pytest tests/test_chart_two_stage.py tests/test_chart_prompt_fallback.py tests/test_chart_synthetic_fallback.py tests/test_plan_b_render_templates.py -q
```
再用记录型假网关跑文本"欧式空间"和一张测试 PNG，人工核对两段 prompt 与结果页 HTML；真网关可用时各打一次真请求。

### Task D4：阶段 D 门禁

```bash
.venv/bin/python -m pytest tests/test_result_followup.py tests/test_custom_uses_canonical.py tests/test_chart_two_stage.py tests/test_result_render_and_pairing.py -q
```
要求：两段请求都发出、结果页 `fields_kind=chart`、无空白页、无独立容器窗口。

---

## 5. 阶段 E：调试完成后剥离多余内容（含旧 HTML4 界面）

> 这一阶段必须在阶段 D 真机调试通过后才开始。此处"HTML4 界面"指 `json_render.py:1-16` 那套 `QTextBrowser.setHtml()` 的 Qt Rich Text 渲染，不是 WebShell 的 HTML 页面。

### Task E1：用图分析列出死路径（只审计，不改）

**Files:** Create `.factory/verify/ticket47-dead-paths.md`

**Objective:** 列出 WebShell 化后仍存活但用户看不见的旧界面入口，给出影响面。

```bash
node .gitnexus/run.cjs impact "render_json_result" --direction upstream --repo .
node .gitnexus/run.cjs impact "SettingsDialog" --direction upstream --repo .
node .gitnexus/run.cjs impact "QueryTab" --direction upstream --repo .
```
逐项标注：调用者是否仍可达、是否被冻结守卫保护、删除后哪些测试要改。`risk: UNKNOWN` 必须文本复核。

### Task E2：切断 app.py 里残留的原生结果渲染

**Files:** Modify `src/clipllm02/studio/app.py`（登记制，票 47 已在 A/D 阶段续过则本任务同一条账追加理由）

**Objective:** `app.py:835/848/887/1001/1011/1020/1304/1334` 的 `tab.show_result(...)` 路径在 WebShell 模式下不再产生用户可见内容；把仍被托盘/通知/错误提示调用的几处改为走 `WebChain` 的对应方法或直接禁用死分支。

**Step 1 — 测试：** 真机探针依次触发剪贴板、错误、通知，断言只有 WebShell 被 raise，`tab.show_result` 不再被调用（用 monkeypatch 计数）。
**Step 2 — FAIL。**
**Step 3 — 实现：** 逐个替换调用点；保留 `render_notice` 等纯函数供 WebShell 复用。
**Step 4 — PASS。**

### Task E3：剥离旧设置/标签页界面

**Files:** Modify `src/clipllm02/studio/app.py`、`src/clipllm02/studio/main_window.py`、`src/clipllm02/studio/query_tab.py`、`src/clipllm02/studio/settings_dialog.py`（登记制）

**Objective:** 删除构造隐藏原生窗口/标签页/设置对话框的死代码，只保留 WebShell 与必要数据层。

**门槛：** `settings_dialog.py` 在变更登记制里；删除整个文件需要先追加账本条目。若只是停止引用、文件保留，风险低但不符合"剥离"。**执行前向用户确认一次：是否授权删除 `settings_dialog.py` / `query_tab.py` 本体并同步更新账本。**

**验证：** 全量 pytest；任何仍 import 这些模块的测试要改为测 WebShell 对应语义，不能简单删测试。

### Task E4：HTML4 渲染器冻结解冻（需授权）

**Files:** Modify `tests/test_json_boxes_collapse.py:56-65`（冻结主干）、Delete `src/clipllm02/studio/json_render.py`（在 E2/E3 确认零调用后）

**Objective:** 彻底移除旧 QTextBrowser 渲染器。

**门槛（必须显式确认）：** `json_render.py` 在主干冻结组，按项目制度"永不刷新哈希"。删除它需要你明确授权修改 `FROZEN_HASHES`。若未授权：保持文件存在但零调用，在 `.factory/verify/ticket47-dead-paths.md` 里标注"已停用、待授权删除"。

**验证：** 全量 pytest；`detect-changes --scope all` 干净。

### Task E5：最终回归与快照

```bash
.venv/bin/python -m pytest -q
# 预期：全部通过（基线 1475 passed / 230 subtests，新增用例后数字更高），无 Fatal Python error
bash scripts/backup.sh
# 另钉一份独立还原点：
cp dist/clipllm02-2026-12-03-tech-debt-cleanup-src.tar.gz \
   dist/clipllm02-2026-12-07-<时间>-post-unified-template-src.tar.gz
```
同时重启桌面程序，真机走一遍：复制文字 → 初判 → 普通查询 → 追问 → 自定义 → 生图（文本 + 图片）→ ESC 返回 → 设置页改字段 → 保存 → md 落盘。

---

## 6. 文件清单总表

| 文件 | 性质 | 阶段 |
| --- | --- | --- |
| `src/clipllm02/settings.py` | 变更登记制，需续账 | A |
| `src/clipllm02/prompts.py` | 变更登记制，需续账 | A/D |
| `spec/settings.schema.json` | 可改 | A |
| `src/clipllm02/field_descriptor.py` | 可改（类型枚举、children 校验） | B |
| `src/clipllm02/cards.py` | 可改 | B |
| `src/clipllm02/studio/web/settings_io.py` | 非冻结 | B |
| `src/clipllm02/studio/web/settings_actions.py` | 非冻结 | B |
| `src/clipllm02/studio/web/bridge.py` | 非冻结；返回值槽必须 `result=str` | B |
| `src/clipllm02/studio/web/pages/settings.html` | 可改；改后必须重编 qrc | B |
| `src/clipllm02/studio/web/resources_rc.py` | 生成物 | B |
| `src/clipllm02/studio/field_presenter.py` | 新建 | C |
| `src/clipllm02/studio/library.py` | 可改 | C |
| `src/clipllm02/studio/web/chain.py` | 非冻结 | C/D/E |
| `src/clipllm02/studio/web/chart_conversion.py` | 非冻结 | D |
| `src/clipllm02/studio/app.py` | 变更登记制，需续账 | E |
| `src/clipllm02/studio/settings_dialog.py` | 变更登记制；删除需授权 | E |
| `src/clipllm02/studio/json_render.py` | **冻结主干，删除需授权** | E |

明确不碰：`src/clipllm02/models.py`、`pyproject.toml`、`src/clipllm02/__init__.py`、`spec/builtin_render_templates.json`（ADR-011）。

---

## 7. 风险与开放问题

1. **追问语义未最终拍板。** 本计划按 A 执行（追问从同一张卡取角色/角度，但剥掉 JSON 契约）。若要追问也返回字段 JSON，D2 要重写，且连续追问会出现 JSON 卡片串。
2. **默认字段清单。** A1 默认沿用现有 `title/answer/sections`；十二维空间那种多类型结构需要你在提示词页自行加字段。若你希望出厂默认就是丰富的 8 字段 + object 子字段，执行前说一声，改 A1 的 `default_freeform_template()` 一处即可。
3. **其他视角冲突。** 既有决策 `test_other_view_own_prompt.py` 规定 view.* 自带 prompt、只要 title+answer；A5 把它并入自由模板会改变行为，需按新语义改测试。
4. **legacy 兼容。** 老配置的 `route_prompts` / `routes[*].fields` 在 A2 一次性迁移后不再作为事实源；迁移失败时要有具名错误，不能静默丢用户提示词。
5. **HTML4 解冻授权。** E4 是唯一必须你点头才能做的删除；未授权就只停用不删。
6. **外部网络。** 真网关请求受环境影响；链路正确性以记录型假网关抓取的 prompt 为准，真请求只做附加验证。
7. **提交范围。** git 根在 Vault 上层，必须逐路径 `git add`，防止误提交 Vault 里的 Obsidian/book 文件。

---

## 8. 实施交接语

计划已保存。执行时建议用 subagent-driven-development：按任务逐个派发，每个任务后先做规格符合性检查、再做代码质量检查，两项都过才继续；阶段 A/D 结束各做一次全量回归，阶段 E 前先真机调通生图。
