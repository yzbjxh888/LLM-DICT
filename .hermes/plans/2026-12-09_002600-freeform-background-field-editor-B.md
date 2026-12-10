# 自由模板背景化 + 字段编辑器 B 档（全约束 + 递归树）实施定稿

> **For Hermes:** Use subagent-driven-development skill to implement this plan task-by-task.

**Goal:** 把 `freeform_template` 升级成隐藏的母模板背景：全部字段的完整结构、约束、呈现只在背景定义一次；查询方式 → 类别 → 子项三层只存"启用哪些字段 + 改写哪句写作要求"。字段编辑器只呈现"背景 + 覆盖"算出的有效结果，支持任意深度递归、items、render_html 预设，以及 enum / required / minLength 全部约束（B 档）。按 12-08 权威定案：≤80 字符由决策模型路由（唯一事实源），80–2000 字符由本地分类器路由（次要事实源）；生图第一段返回的 JSON 原样喂给固定生图模板。决策模型在配置时生成标签对应的三层模板草稿并固化，运行时绝不现场生成。

**Architecture:** 母模板的**表示法**用 ChatGPT 提的纯标准 JSON Schema 风格（type/items/properties 管结构、description 管写作、x-ui 管呈现，三分离）；母模板的**位置和权威规则**用 12-08 拍板的架构（自由模板顶层全局背景 + variants[rid] 三槽，提示词唯一事实源，读经 template_pack、写经 set_template_pack）。二者是组合关系，不是同一件事。一份 schema 三用：当模板、当返回校验规则、当 response_format，三处不再各写一遍——这是两段链路对齐的机器保证。

**2026-12-09 乙方案（张哥最终拍板，取代下文一切"结构只在背景、覆盖层禁改结构"的旧规则）：** 背景降级为**出厂字段公共池**——定义有哪些字段、每种字段的默认结构，隐藏、只读、永不接收编辑。勾选字段 = 从背景**复制一份完整描述符**到本类别变体（变体 `fields` 元素从字段名字符串升级为描述符对象，兼容旧字符串）；没勾的字段不进有效字段表、不进提示词、不进输出 schema，不膨胀。修改结构（type/items/children/enum/required/minLength/render_html）、排序、插入位置、写作要求一律只写本类别变体的那份副本，不回写背景、不影响其他类别——同一个字段因此可在不同类别长成不同结构，决策模型路由分配才有实际意义。背景只在两个时刻被读：新建类别时提供可勾选的字段池、首次勾选时提供默认结构。编辑器不显示背景本体，只显示合并后的有效模板；另设只读"解析后有效模板"视图供排错。**下文第 1、7、95、102、114 行及 Task 4/7/8 中"引用背景、不复制描述符""禁止改结构""写背景二次确认"的表述全部作废，以此段为准。**

**Tech Stack:** Python 3.10+（项目 venv `.venv`）、PySide6/QWebEngine + QWebChannel、pytest、pyside6-rcc、GitNexus 图分析（AGENTS.md 强制）、零新增运行时依赖。

---

## 0. 定稿依据与关系辨析（实现前必读）

### 0.1 三个"自由模板"所指，名字会骗人

同一个名字目前指着三样不同的东西，动手前必须钉死：

1. **架构目标（本计划要建成的）**：12-08 张哥拍板的自由模板——顶层全局背景 + variants[rid] 三槽（prompt/fields/sections），提示词唯一事实源。这是对的方向。
2. **当前代码里叫 `freeform_template` 的配置项**（`settings.py:311-323`）：出厂只有 title/answer/sections 三个扁平字段，只兜底、从不被优先读取。这是错的/半成品——"不自由""差一个数量级""名不副实的兜底模板"都指它。
3. **GENERIC_TEMPLATE 八字段**：压在回退链前面、导致"新建模板还是通用字段"的元凶，也是错的。

做法：复用 `freeform_template` 这个名字和它在 settings 里的存储位置，但把里面的内容整个换成母模板——不是保留那三个字段往上加。载体是同一个键，含义从今天起翻过来。以后代码里出现 `freeform_template`，一律指母模板背景，再按老三字段理解就会出岔子。Task 3 专门做这次替换和老配置迁移。

### 0.2 架构定案 vs ChatGPT 表示法：谁是权威

- 架构（背景放哪、谁权威、怎么读写）来自 **12-08 张哥拍板**，是权威记录，权威链：决策模型 ≤80 字符路由、80–2000 字符本地分类器、自由模板提示词唯一事实源、生图 JSON 原样喂固定模板。
- ChatGPT 附件提供的是**字段表示法**：递归可嵌套、结构/写作/呈现三分离。它没有提出背景 + variants 架构。
- 组合公式：**母模板 = 12-08 的架构位置与权威规则 + ChatGPT 的字段表达法**。背景用 ChatGPT 那套写，位置和读写按 12-08 来。

### 0.3 表示能力三层，不要混为一谈

"表示能力更强"与"约束真正生效"是三件事：

1. **写法层**：纯标准 JSON Schema 最强，能表达 oneOf / if-then / 数值范围 / 模式 / 去重。当前五别名（text/list/object/code/html）+ children 本地 $ref + items 标准片段的双轨过渡形态只能表达层层嵌套。ChatGPT 那套正好对应三分离，是改名映射，不是推倒重来。**决定：背景表示法用它。**
2. **本地校验层**：零依赖自研子集。`field_descriptor.py` 已支持 $ref/items/properties/enum/required/minLength 的递归校验；B 档把要用的关键词全部做进校验器。**决定：不引 jsonschema 库**——与 `dependencies=[]` 和 1531 个回归冲突，oneOf/if-then 暂不支持。
3. **服务商强制层**：response_format 一般只认 JSON Schema 的子集，写得出来不代表服务商按它生成。**决定：Task 10 用真实探针测边界；超出子集的关键词在编辑器里灰掉或标注"仅提示词语义、不被强制"，绝不制造"写了约束却不生效"的假安全感。**

另有一处直接收益：现状 `descriptors_to_json_schema`（`field_descriptor.py:234-278`）要把五别名投影成标准 JSON Schema 才发得出 response_format；换成纯标准表示法后投影变恒等，同一份 schema 同时当模板、校验规则、response_format。按 12-08 定案，第一段 JSON 原样喂给生图模板，中间没有展平缓冲，所以这层机器保证尤其关键。

### 0.4 背景可见性与编辑边界

- 背景**不作为可编辑对象出现在字段编辑界面**；字段卡显示的是"背景 + 当前覆盖"算出的有效字段。用户改的是覆盖，不是背景本身。
- 覆盖层只能改"写作要求"和"哪些字段启用"，**不能改结构**（type/items/children/enum/required/minLength/render_html）。一旦允许覆盖改结构，每个类别又变回一份独立全量模板，唯一事实源当场失效——现在八字段与三字段并存的病根就是这个。
- 新建字段建进背景（只建一次），当前作用域自动勾选启用，其他作用域不受影响；使用现有字段只写 variant.fields。
- 保留只读"解析后有效模板"视图：背景藏起来之后，一旦两段链路对不齐，必须能看到实际发出去的有效模板。编辑时不暴露、排错时能看全，两件事同时给。前面 Gateway run failed 吞真因、模型返回内容为空没带 finish_reason 的教训不能重演。

### 0.5 按权威定案修正的两处旧描述

- **生图链路**：12-08 定案是"模型按字段返回的 JSON **原样**喂给固定生图模板（render.static / render.interactive）出图；生图模板固定只读、按 ADR-011 不改；数据不足随机赋值＋说明兜底保留"。当前代码走的是 `json_to_brief` 展平成文本简报再喂，那是未落地的旧实现。生图任务（现 Task 11）按定案修正，不是按现状。
- **分类器分工**：定案按长度分——≤80 字符决策模型（唯一事实源），80–2000 字符本地分类器；不是"主用决策模型、失败回退正则"。用户后续把"本地决策模型"改为"本地正则分类器、次要事实源"表述正确。现有 `short_classifier_source` 互斥开关与回退通知保留。

### 0.6 已核实的当前代码事实

- `spec/field-schema.json` 现有 `$defs.FieldDescriptor` 只登记 `name/type/children/items/display_instruction/render_html`；`enum/required/minLength` 只在 `field_descriptor.py:80-118` 的校验器里支持，**未进权威定义，也未投影到输出契约**（`field_descriptor.py:234-278` 只投影 description/x-ui/type/children/items）。
- `settings.py:311-323` 的 `default_freeform_template()` 出厂仅 `title/answer/sections` 三个扁平字段；`prompts.py:330-339` 组装提示词时优先读 `routes[rid].fields`，自由模板只兜底；`settings.py:858-863` 又给派生路由灌 `GENERIC_TEMPLATE` 八字段。两套"通用字段"并存。
- `settings_controls.py:23-24` 有"＋ 新增字段"和"＋ 自建字段"两个按钮，但 `settings.html:591-595` 把两者都映射成 `kind='field'`，`:623-634` 都是三次 `window.prompt` 手打字段 id/标题/问题。字段库数据已下发（`settings_io.py:378-383`）但 JS 除接收外不使用。
- `cards.py:274-326` 的 `edit_field_structure` 只处理 type/children，不碰 enum/required/minLength；`settings_actions.py:227-241` 的结构化编辑也只传 type + children。
- `field_library.py:19-36` 的并集字段库来自 `builtin_settings.json`（54 个字段），只有 id/label/sources，没有描述符。
- `template_pack` / `variants` 在 `src/` 内**不存在**（只在 `json_render.py:136` 有一个无关中文标签）；12-08 拍板的架构未落地。
- 原生对话框虽有字段库列表和自建面板（`settings_dialog.py:1127-1159`），但票 36 后无任何入口可达，是死代码；本计划禁止修改 `settings_dialog.py`，所有 UI 改动只落在 HTML 链路：`studio/web/pages/settings.html` + `settings_controls.py` + `settings_actions.py` + `settings_io.py`。实测入口：`studio/app.py:171/199/253/344` 全指向 `open_html_settings`，原生 `open_settings`（:1359）无入口。用户 2026-12-09 明确要求「别改错 GUI 入口，是 html 的」。
- 当前 `git rev-parse --show-toplevel` 是 `/home/zhang/Vault/Code/桌面词典2`，旧计划 `.hermes/plans/2026-12-07_220000-unified-freeform-template.md:21` 写的 `/home/zhang/Vault` **已过时**，本计划以实测为准。

---

## 1. 目标数据模型（唯一事实源的具体形状）

```python
freeform_template = {
    "prompt": str,                       # 全局背景正文，含 {custom_instruction}
    "fields": [FieldDescriptor, ...],    # 母模板：全部字段的完整定义，只此一份
    "sections": {str: str},              # 默认写作要求，键为字段名或点分路径
    "default_fields": [str, ...],        # 新建作用域时默认启用的字段名表
    "variants": {
        "<scope>": {
            "prompt": str | None,        # None=继承背景
            "fields": [str, ...],        # 启用的字段名表（引用背景，不是副本）
            "sections": {str: str},      # 对该作用域写作要求的覆盖
        }
    },
}
```

作用域键（三层，严格按此顺序解析，后写的覆盖先写的）：

```
query_method:<intent_id>
query_method:<intent_id>/category:<category_id>
query_method:<intent_id>/category:<category_id>/child:<child_id>
```

合并规则：

1. 有效 prompt：子项非空 → 类别非空 → 查询方式非空 → 背景。
2. 有效字段表：取最靠近且定义了 `fields` 的作用域；字段定义本身永远从背景按名取，不在 variants 内复制描述符。
3. 有效写作要求：背景 sections 打底，逐层合并 variants.sections，更具体层的值覆盖同名键。
4. 嵌套同名字段用点分路径（如 `evidence.source`）消除歧义；`field_descriptor.field_guidance` 需先查完整路径、再查裸名。
5. `routes[rid].fields/sections/prompt` 降级为迁移期只读投影：compose_prompt 不再优先读它；任何对它的写入都不再影响提示词。

写入分层（这是"编辑时看不到背景、但改动都落在背景上"的实现方式）：

- 结构/约束/呈现（type / items / children / enum / required / minLength / render_html）→ 写背景 `freeform_template.fields`，一次定义全局共享；若该字段被多个作用域启用，界面必须二次确认"此改动影响所有使用它的类别"，取消则不改。
- 启用字段表、写作要求、prompt → 写当前作用域的 variant；不触碰背景。
- 新建字段 → 在背景追加描述符一次，并在当前 variant.fields 追加其名字；其他作用域不变。
- 使用现有字段 → 从背景未启用的字段里勾选，只写 variant.fields。

## 2. 关键决策（已拍板；不再逐条询问）

- B 档：enum / required / minLength 一次全做，全部有 UI 输入框；递归子字段树任意深度；items 与 render_html 预设齐全。
- 背景表示法用 ChatGPT 那套纯标准 JSON Schema 风格，三分离；架构位置与权威规则按 12-08 定案。不引 jsonschema 库。
- 决策模型只在**配置时**生成模板草稿（新增类别那一下），运行时分类调用不变；生成结果固化进 variants，可被人工覆盖，绝不每次请求现场生成。
- 本地正则分类器仍是次要事实源（80–2000 字符段），`short_classifier_source` 互斥开关与回退通知不改。
- 保留只读"解析后有效模板"视图，专门用来排错；编辑区只显示有效结果，不显示背景本体。
- 覆盖层只改写作要求与启用字段表，禁止改结构；结构改动写背景并二次确认。

## 3. 前置约束（每个任务都必须遵守）

- 工作目录 `/home/zhang/Vault/Code/桌面词典2`；所有 pytest / rcc 用 `.venv/bin/...`。
- AGENTS.md 强制：改任何函数/类前跑 `node .gitnexus/run.cjs impact "符号名" --direction upstream --repo .`；提交前跑 `node .gitnexus/run.cjs detect-changes --scope all --repo .`，出现 partial/truncated 重跑；HIGH/CRITICAL 显式告警，UNKNOWN 用文本搜索复核。
- 冻结主干（`tests/test_json_boxes_collapse.py` 哈希，`test_ticket33_frozen_guard_regroup.py` 登记制）：`models.py`、`studio/json_render.py`、`pyproject.toml`、`__init__.py` 不改。**`studio/settings_dialog.py` 禁止改动**（原生死代码，见第 1 节；用户 2026-12-09 硬性要求）。
- 变更登记制：`prompts.py`、`settings.py`、`studio/app.py` 改动后追加 changes 条目（ticket=48，理由、before/after sha256），账要连续；`settings_dialog.py` 不改故不入账。
- 改 HTML 必须重编 qrc：
  `cd src/clipllm02/studio/web && /home/zhang/Vault/Code/桌面词典2/.venv/bin/pyside6-rcc resources.qrc -o resources_rc.py`
  并用 `QFile(":/pages/settings.html")` 与源文件逐字节比对；测试必须覆盖 qrc URL。
- 所有返回 JS 的 `@Slot` 声明 `result=str`。
- 提交用 `git add -- <本项目明确路径>`，禁止 `git add -A`（git 根已实测就是项目根，但仍只加明确路径）。

---

## 4. 实施任务（顺序执行，每个 2–5 分钟）

> **2026-12-09 顺序调整（张哥要求）：** 生图任务从原 Task 6 挪到 Task 11——生图第一段返回的 JSON 结构由提示词模板决定，必须先完成提示词内容（背景/变体/编辑器/决策模型生成）全部改好，再接生图，否则两段链路无法稳定对齐。Task 1-5 已按原顺序完成并提交。

### Task 1：权威 schema 补齐约束关键词

**Objective:** `spec/field-schema.json` 的 FieldDescriptor 正式登记 enum / required / minLength，使其成为可被校验的权威定义。

**Files:**
- Modify `spec/field-schema.json`
- Test `tests/test_field_schema_unified.py`

**Step 1 — 失败测试：**
```python
from clipllm02.field_descriptor import field_descriptor_definition
def test_authoritative_descriptor_exposes_constraints():
    p = field_descriptor_definition()["properties"]
    assert {"enum", "required", "minLength"} <= set(p)
```

**Step 2 — 验证失败：** `.venv/bin/python -m pytest tests/test_field_schema_unified.py -q`（预期 FAIL）

**Step 3 — 最小实现：** 在 `$defs.FieldDescriptor.properties` 加：`enum` (array)、`required` (array of string)、`minLength` (integer, minimum 0)，各带中文 description 说明归属"结构/约束"层。

**Step 4 — 转绿：** 同上命令，预期全绿。

**Step 5 — Commit：** `git add -- spec/field-schema.json tests/test_field_schema_unified.py && git commit -m "feat(field-schema): 登记 enum/required/minLength 约束关键词"`

### Task 2：校验器与输出契约投影约束

**Objective:** `field_descriptor.py` 把新增约束投影到标准 JSON Schema，且校验器能递归校验这些关键词（现有 `_validate_value` 已支持，需接线）。

**Files:**
- Modify `src/clipllm02/field_descriptor.py:234-278`
- Test `tests/test_field_schema_unified.py`

**Step 1 — 失败测试：**
```python
from clipllm02.field_descriptor import descriptors_to_json_schema
def test_constraints_projected_to_output_schema():
    fields = [{"name": "kind", "type": "text",
               "enum": ["a", "b"], "minLength": 1}]
    s = descriptors_to_json_schema(fields)["properties"]["kind"]
    assert s["enum"] == ["a", "b"] and s["minLength"] == 1
```

**Step 2-4：** 同上 TDD 循环；`_json_schema_for` 复制 `enum`、`minLength`；object 的 `required` 用 descriptor 自带 required（缺省仍取全部子字段）。**注意** `additionalProperties` 与 `strict` 本任务保持现值 True/False，不在此改变行为。

**Step 5 — Commit。**

### Task 3：母模板出厂值与老配置迁移

**Objective:** `default_freeform_template()` 从三字段升级为母模板（字段来自 `builtin_settings.json` 并集 + GENERIC_TEMPLATE 八字段，逐字段填完整描述符），老配置一次性迁移且不覆盖用户值。

**Files:**
- Modify `src/clipllm02/settings.py:311-323,326-...`（登记制）
- Modify `spec/settings.schema.json`
- Test `tests/test_freeform_source_of_truth.py`

**Step 1 — 失败测试：**
```python
def test_factory_freeform_is_mother_template():
    tpl = default_freeform_template()
    assert len(tpl["fields"]) > 8
    assert "variants" in tpl and "default_fields" in tpl
```
并加迁移测试：预置老配置（routes 带 fields/prompt）→ migrate → 字段进背景、routes 投影只读、重复调用幂等。

**Step 2-4：** TDD；迁移只从 `routes[*].fields` 与 `route_prompts` 取值，用户已有背景字段不覆盖。

**Step 5 — Commit。**

### Task 4：template_pack 读写与有效模板合并

**Objective:** 新增唯一读写模块，实现按作用域解析有效模板与写入覆盖层。

**Files:**
- Create `src/clipllm02/template_pack.py`
- Test `tests/test_template_pack_variants.py`（新建）

**关键接口：**
```python
def resolve_effective_template(data: dict, scope: str | None) -> dict:
    """返回 {prompt, fields, sections, json_schema}；fields 是背景描述符的有效子集。"""
def set_template_pack(data: dict, scope: str | None, *,
                      prompt: str | None = None,
                      fields: list[str] | None = None,
                      sections: dict[str, str] | None = None,
                      descriptor: dict | None = None) -> dict:
    """唯一写入口；descriptor 非 None 表示写背景，其余写 variant；不修改传入 data。"""
```
`scope` 为三层键或 None（全局背景）。合并规则按第 1 节。`json_schema` 用 `descriptors_to_json_schema(effective_fields)`。

**Step 1-4：** TDD，至少覆盖：三层覆盖优先级、嵌套同名字段路径覆盖、背景结构不被 variant 改写、无效字段引用被拒。

**Step 5 — Commit。**

### Task 5：compose_prompt 改读权威

**Objective:** 提示词组装不再优先读 `routes[rid].fields`，改读 `resolve_effective_template(data, scope)`。

**Files:**
- Modify `src/clipllm02/prompts.py:320-350`（登记制）
- Test `tests/test_freeform_source_of_truth.py`、`tests/test_route_invariant_ticket47.py`

**Step 1 — 失败测试：** 用户在 variant 里启用字段并改写作要求 → compose_prompt 输出包含该要求；同时在 routes[rid].fields 塞一个不同字段 → 输出不出现它。

**Step 2-4：** TDD；`primary` 仍提供路由元数据与 `prompt_override`，但 fields/sections 从有效模板取；保留 `includes` 片段与 token 预算逻辑不动。

**Step 5 — Commit。**

### Task 6：设置页下发背景与变体数据

**Objective:** `build_settings_payload` 下发母模板字段、字段库描述符、当前作用域 variants 和只读有效模板。

**Files:**
- Modify `src/clipllm02/studio/web/settings_io.py:375-424`
- Modify `src/clipllm02/studio/field_library.py`（新增从背景取描述符的函数）
- Test `tests/test_settings_web_exposure.py`

**Step 1-4：** TDD；payload 增加 `mother_fields`、`variants`、`effective_template`，并保证 `@Slot` 为 `result=str`。

**Step 5 — Commit。**

### Task 7：字段增删改移改走 set_template_pack

**Objective:** `settings_actions` 的 field 四类动作全部写背景/variant，不再写 routes。

**Files:**
- Modify `src/clipllm02/studio/web/settings_actions.py:141-151,188-219,227-241`
- Modify `src/clipllm02/cards.py:274-326`（保留旧函数供迁移，新增背景版）
- Test `tests/test_field_card_create.py`、`test_field_card_edit.py`、`test_field_card_delete.py`、`test_field_card_reorder.py`

**Step 1-4：** TDD；结构改动走 `set_template_pack(descriptor=...)` 并二次确认；启用/写作改动走 variant；重名字段被拒并冒泡错误。

**Step 5 — Commit。**

### Task 8：Web 字段编辑器 B 档

**Objective:** 两个按钮归一化为"使用现有字段 / 新建字段"双面板；字段卡支持递归树、items、render_html 预设、enum/required/minLength；加只读有效模板视图。

**Files:**
- Modify `src/clipllm02/studio/web/pages/settings.html:591-595,623-634` 及字段卡区域
- Modify `src/clipllm02/studio/web/settings_controls.py:23-24`（更新控件清单描述）
- Test `tests/test_field_structure_ui.py`、`tests/test_field_card_create.py`
- 重编 qrc（见第 3 节）

**Step 1-4：** TDD；点"新增字段"打开字段库列表（显示来源与启用状态），点"自建字段"打开全约束表单；提交后刷新页面显示有效字段；结构改动弹二次确认；只读视图显示合并后的 prompt/fields/sections/schema；超出服务商子集支持的关键词在编辑器里灰掉或标注"仅提示词语义、不被强制"。

**Step 5 — Commit。**

### Task 9：配置时决策模型生成模板草稿

**Objective:** 新增类别时，决策模型除判别标签外，额外生成该类别及其查询方式、子项的模板草稿，固化进 variants。

**Files:**
- Create `src/clipllm02/studio/template_generation.py`
- Modify `src/clipllm02/settings.py:908-...`（`sync_decision_model_templates`）
- Test `tests/test_decision_model_json.py`、`tests/test_decision_model_query_method.py`（新建测试文件也可）

**关键约束：**
- 决策模型当前是 Agnes SystemOne，互斥单选（choice + argmax），**吐不出嵌套模板**；生成必须另发一次生成式调用，和分类调用分离。
- 生成结果先过 `validate_field_descriptors` 再写入；失败只提示、不阻塞新增类别，保留人工可编辑的默认草稿。
- 绝不覆盖用户已改过的 variant（以 `user_edited` 标记或内容差异判断）。

**Step 1-4：** TDD；mock 一次生成调用，断言三层 variant 被创建且无效字段被拒。

**Step 5 — Commit。**

### Task 10：严格度与服务商标注边界（真实探针）

**Objective:** 跑真实探针测 hy4-flash 的 response_format 到底认哪些关键词（enum / required / minLength 各一次）；若输出兼容则评估 `additionalProperties: False` 与 `strict: True` 纳入，不兼容则记录原因保持现状；超出子集的关键词在编辑器与文档里明确标注"仅提示词语义、不被强制"。

**Files:**
- Modify `src/clipllm02/field_descriptor.py:270-278`、`src/clipllm02/desktop/gateway.py:327-332`
- Test `tests/test_gateway_schema_contract.py`

**Step 1-4：** 先写探针测试跑真实模型；兼容才改，不兼容则在测试里标注"服务商不支持"并保持现状。

**Step 5 — Commit。**

### Task 11：生图第一段接 schema（两步对齐，按定案原样喂）

> **前置依赖：** Task 1-10（提示词背景、变体、编辑器、字段写入、决策模型生成、探针边界）全部完成。生图第一段返回的 JSON 结构由提示词模板决定，模板未定稿前不接生图。

**Objective:** 生图链路第一段用有效模板的输出契约发 `response_format` 并校验返回；返回的 JSON **原样**喂给固定生图模板（render.static / render.interactive，只读、按 ADR-011 不改），去掉 `json_to_brief` 展平这一旧实现；缺数值/标签槽时明确报错，不静默落到"随机赋值＋说明"兜底。

**Files:**
- Modify `src/clipllm02/studio/web/chain.py:868-875`
- Modify `src/clipllm02/studio/chart_conversion.py:161`
- Test `tests/test_chart_two_stage.py`

**Step 1 — 失败测试：** mock gateway 断言第一段调用收到 `json_schema`；断言第一段返回的 JSON 对象原样传给 render 模板（不经过展平）；断言校验失败时返回明确错误。

**Step 2-4：** TDD；`gateway.explain(prompt, content, **kwargs)` 传 `descriptors_to_json_schema(...)`；`chart_conversion` 校验第一段 JSON 至少有一个带 label/value 的 list/object 槽；"数据不足随机赋值＋说明"兜底保留但仅在明确数据不足时触发。

**Step 5 — Commit。**

### Task 12：全量验证与交付

**Objective:** 跑全套回归、qrc 字节比对、图分析，确认无工作区残留。

**Commands:**
```bash
cd /home/zhang/Vault/Code/桌面词典2
.venv/bin/python -m pytest -q                 # 基线 1531 passed / 261 subtests
node .gitnexus/run.cjs detect-changes --scope all --repo .
git status --short
```

---

## 5. 风险与取舍

- **上下文膨胀**：母模板字段多，提示词变长；用户已把 `desktop_max_tokens` 提到 8192 才恢复正常，故必须靠"按作用域启用字段表"控制长度，不能全量下发。
- **嵌套同名字段**：`evidence.source` 与 `definition.source` 同名会互相覆盖写作要求；用点分路径解决，迁移时用旧裸名兜底。
- **服务商 structured output 兼容性**：`enum/required/minLength` 并非所有服务都支持；Task 10 用真实探针决定，不臆断；超集写法不假装校验。
- **生成质量**：本地/决策模型吐出的模板草稿仍需人工过目；这是配置时一次性成本，换来可复现与可审查。
- **测试基线**：`tests/test_json_boxes_collapse.py` 有冻结哈希，`tests/test_ticket33_frozen_guard_regroup.py` 有变更登记；改 `settings.py`/`prompts.py`/`studio/app.py` 必须同步更新登记账，否则回归失败；原生 `settings_dialog.py` 本计划不碰。
- **旧计划冲突**：本计划取代 `.hermes/plans/2026-12-07_220000-unified-freeform-template.md` 中"routes 降级"的未完成部分；那份计划的 git 根描述已过时，以本计划第 0 节为准。
- **名字陷阱**：`freeform_template` 从"三字段兜底"翻成"母模板背景"，任何按旧含义写的代码或测试都要在 Task 3/5 一并改掉。

## 6. 待确认（不阻塞开工，均带推荐默认值）

1. **决策模型生成用的模型/接口**：当前 SystemOne 是分类器，生成式调用用哪个接口未定。推荐默认：配置时复用主模型接口（`main_model_*`）发一次生成请求；决策模型接口只做分类。若你指定别的接口，Task 9 再改。
2. **结构改动二次确认的粒度**：推荐默认：只要该字段被 2 个及以上作用域启用就弹确认；1 个作用域直接改。
3. **新建作用域的默认启用字段**：推荐默认：`default_fields` 取 GENERIC_TEMPLATE 八字段，避免新建类别空白；你可在设置页改。

以上三项如无异议，按推荐默认执行；有异议请在 Task 9 开工前告知。
