# 方案：手动路径与派生路径对齐（2026-12-04，待用户决策）

> 只做方案，不改代码。三处不一致均已实测复现，证据见文末。

## 背景：为什么"字段调了没生效"

三条新增路径（见 `three-create-paths.md`）：A 决策类别派生（5 样齐全）、B 手动模板、C 手动查询视角。后两者与 A 不对齐，具体三个问题：

### 问题①（真 bug）：有专属提示词时，字段写作要求整个不发
`prompts.py:258`：
```python
sections_guidance = ""
if not intent.prompt_override.strip():     # ← 关键条件
    ... 按 primary.fields 生成 sections_guidance ...
```
- A 派生的查询视角：`prompt_override` 留空 → 生成字段要求 → prompt 3439 字 → 内容丰富
- C 手动新建的查询视角：`_add_intent` 强制写死一句 `prompt_override`（"严格按 JSON，至少 title 与 answer"）→ **跳过字段要求** → prompt 720 字 → 内容简短

实测对照（同一路由 en.legacy）：
| override | 含【字段写作要求】 | prompt 长度 |
|---|---|---|
| 有（手动新建） | ❌ False | 720 |
| 无（派生） | ✅ True | 3439 |

**结论**：用户在模板页调的 fields/sections 确实存进了 `routes[].fields/sections`，但发请求时因为"有 override"这个条件被跳过，字段要求根本没进 prompt——**调了不生效**。

### 问题②：手动模板空白时没有 JSON 结构
`_add_route`（settings_dialog.py:1692）"空白模板"分支：`fields=[]`、`sections=[]`、`prompt=""`。
而 A 派生走 `_fill_generic_fields`（settings.py:801）自动补通用 8 字段。
两条建模板路行为不一致。

### 问题③：手动模板 ID 强制英文
`_add_route`：`re.fullmatch(r"[a-zA-Z_][a-zA-Z0-9_]*", route_id)`。
但现有 11 个路由 ID 里 10 个是中文——数据层完全支持中文，UI 校验多余。

## 修法（三选一，按用户拍板）

### 方案 X：三处一起修（推荐）
1. **①字段生效**：`compose_prompt` 里把 `sections_guidance` 的生成条件从"override 为空"改成"**字段文案不在 main_prompt 里就生成**"——已经有 `if text and text not in main_prompt` 的去重判断，删掉外层 `if not override` 即可。效果：有专属提示词也发字段要求，但不会重复（文案已在提示词里就跳过）。
2. **②空白模板补结构**：`_add_route` 建 route 后调用 `_fill_generic_fields`（和 A 路同一个函数），空白模板也带通用 8 字段。
3. **③中文 ID**：放宽校验为"非空、不含 `:`,`,`,`|`,空格等分隔符、不与已有 route 重名"。

### 方案 Y：只修①（最小 bug 修复）
只删 `if not override` 条件，让字段要求在有 override 时也发。②③保持现状（手动模板仍空白、ID 仍只能英文）。

### 方案 Z：只修①+②，③另议
字段和模板结构对齐，中文 ID 单独评估（它可能牵动缓存键/文件名等隐含假设，虽然现有中文 ID 说明可行）。

## 影响面分析

### 修①的影响
- `compose_prompt` 生成的 prompt 会变长（有 override 的意图现在也带字段要求）——**这正是用户想要的"内容丰富"**，但 token 消耗增加
- 出厂详细 prompt 自带字段文案 → `if text not in main_prompt` 会跳过，不会重复（实测出厂 prompt 含这些文案）
- 缓存键 `composition_hash(intent.includes)` 不含 prompt 内容 → 配置改了要清缓存？需检查（现有机制 save 后 reload，通常已处理）
- 受影响意图：42 个里 30 个有 override → 它们的 prompt 都会变长

### 修②的影响
- 只影响"手动新建空白模板"，不动出厂/派生模板
- 新模板自带 8 字段 → 结果页直接有卡片、请求有写作要求
- 用户之后删/改字段都正常

### 修③的影响
- 只放宽 UI 校验，数据层已支持中文 ID
- 需确认：route_id 是否被用作文件名/URL/正则特殊字符——现有中文 ID 说明没有硬障碍；但要防 `:`,`,`,`|`（这些是 includes 格式分隔符）

## 验证标准
1. 修①：有 override 的意图，prompt 含【字段写作要求】且字段数与 routes.fields 一致；出厂 prompt 不重复附加字段文案
2. 修②：手动新建空白模板后 fields/sections = 通用 8 字段；可正常增删改字段（复用 cards.py 已修好的路径）
3. 修③：中文 ID 能建模板；含分隔符的 ID 被拒
4. 端到端（offscreen Qt）：手动建中文模板 → 加/改字段 → 建查询视角选它 → 组装的 prompt 含字段要求
5. 全量 pytest 基线不退化；冻结哈希门同步
6. 备份 + TDD 反证；未 commit/push（除非用户要求）

## 源码证据（file:line）
- `prompts.py:258`：`if not intent.prompt_override.strip()` —— 问题①根因
- `prompts.py:260-268`：字段要求生成 + `text not in main_prompt` 去重
- `settings_dialog.py:1692-1728`：`_add_route` —— 问题②③
- `settings_dialog.py:953-982`：`_add_intent` 固定 prompt_override —— 问题①触发者
- `settings.py:801-806`：`_fill_generic_fields` —— 问题②应对函数（A 路已用）
- `cards.py:169-175`：`_require_route`（已修，自建模板字段可编辑）

## 决策点
用户选：X（三处一起）/ Y（只①）/ Z（①+②，③另议）/ 不改。
