# UI 反馈汇总（等用户发完全部截图后一次性处理）

> 用户明确要求：「我分别提出几个问题，一次一张图片。否则容易混乱」「稍后我还会建议，你一次汇总」。
> 本文件只**记录**，不开票、不交接、不改代码。等用户说「汇总」后再统一出票。

## 001 · 提示词模板页：标题与「请选择模板」行距离太远

- 截图：`.factory/05-reference/ui-route-selection/before-route-attrs-always-visible.png` 的后续图
  `~/.hermes/webui/attachments/47c5c27fb92a/screenshot-1796107690477.png`（归档名待汇总时补）
- 用户原话：「距离太远。稍后我还会建议，你一次汇总。」
- 现象：页签标题「提示词模板 / 文本模板与图片模板」在顶部固定，「请选择模板 + ＋新增模板 + 删除选中」被推到页面最底部，中间大片空白。
- 原文证据（file + line + exact content）：
  - `settings_skin.py:24` `("提示词模板", "文本模板与图片模板"),` — 标题栏数据，渲染在滚动区外
  - `settings_dialog.py:330` `self.prompts_tab = self._scroll(self._build_prompts(), 2)` — 内容进滚动区
  - `settings_dialog.py:421+` `_scroll`：`area.setWidgetResizable(True)` + `page_layout.setContentsMargins(8, 6, 8, 6)` — 内容区被拉伸铺满
  - `settings_dialog.py:1208-1226`：`_build_prompts` 内容顺序 = 说明文字 → 下拉框行 → 属性区容器
  - `settings_dialog.py:1231` `self.route_attribute_panel.setObjectName("routeAttributePanel")` — 票据 11 后未选中时整块隐藏
- 定位（待汇总时验证）：票据 11 把属性区隐藏后，内容区只剩「说明 + 下拉框行」，行高很矮；`setWidgetResizable(True)` 把这块内容拉满剩余高度，下拉框行因此被推到底部，与标题栏之间空出大片空白。
- 可能修法（汇总时定）：给下拉框行加 `QSizePolicy.Fixed` 或在其下加 `addStretch(1)`，让内容贴顶部而非铺满；或调整 `_scroll` 对该页的 `widgetResizable`。
- 状态：仅记录，未实现。

## 002 · 「图片默认排最前」下拉移到「模型与图片」页的「启用图片识别」下

- 截图：`.factory/05-reference/ui-feedback-queue/002-image-default-combo-before.png`
- 用户原话：「可以放在模型与图片标签下中的启用图片识别功能下。」clarify 确认：**移动（从提示词模板页移除，只保留一处）**。
- 原文证据（file + line + exact content）：
  - 当前位置在「提示词模板」页属性区：
    ```
    1365|        vision_row = QHBoxLayout()
    1366|        vision_row.addWidget(QLabel("图片默认排最前"))
    1366-1374|        self.image_default_combo = QComboBox() ... attr_layout.addLayout(vision_row)
    ```
    （挂在 `attr_layout` 内，即票据 11 的「选中模板后才显示」面板里）
  - 目标位置在「模型与图片」页：`settings_dialog.py:339` `self.tabs.addTab(self.model_tab, "模型与图片")`
    ```
    1916|        self.vision_enabled_check = QCheckBox(
    1917|            "启用图片识别（截图/复制图片时进入图片查询方式，选模板后才识别）")
    1920|        self.vision_enabled_check.toggled.connect(self._set_vision_enabled)
    1921|        form.addRow(self.vision_enabled_check)
    ```
  - 数据写入点：`settings_dialog.py:1425` `combo = getattr(self, "image_default_combo", None)` → `desktop_vision_intent`（兜底是在 1545）。
- 汇总时修法：把 `vision_row`（标签 + `image_default_combo`）从 `attr_layout` 摘下，挂到「模型与图片」页 `vision_enabled_check` 之下同一个 `form`；`_image_intents()` 数据源、`_save_vision_intent()` 接线、`desktop_vision_intent` 键名一律不动，只挪父布局。
- 状态：仅记录，未实现。

## 003 · 规则设置表单改成「点卡片编辑才弹出」（跟决策模型一样）

- 截图：`.factory/05-reference/ui-feedback-queue/003-policy-rule-form-before.png`
- 用户原话：「规则设置可以与决策模型一样，在右侧点击编辑时才弹出。」clarify 确认：**跟决策模型一样：点卡片上的「编辑」才弹出表单，默认整块隐藏**。
- 原文证据（file + line + exact content）：
  ```
  settings_dialog.py:2310|        layout.addWidget(self._section_title("规则设置"))
  2318|        form.addRow("命中方式", self.policy_detector)
  2323|        form.addRow("正则", self.policy_pattern)
  2328|        form.addRow("特征", self.policy_feature)
  2332|        form.addRow("说明", self.policy_desc)
  ```
  （现在四行表单常显；对照决策模型的编辑面板 `2278| self.category_editor.setVisible(False)` 默认隐藏、`2002/2013| setVisible(True)` 点编辑才弹）
- 汇总时修法：把规则表单（`命中方式/正则/特征/说明` 四行 + 标题）收进一个容器，默认隐藏；规则卡上挂「编辑」按钮，点选才 `setVisible(True)`；`_flush_policy_rule` 接线、`policy_detector/pattern/feature/desc` 字段与 `spec/builtin_policy.json` 数据源不动。
- 状态：仅记录，未实现。

## 004 · 决策模型编辑面板改成「条目就地弹出」，不翻到页面底部

- 用户原话：「决策模型的弹出方式最好进行调整，是点击编辑后直接在条目下部进行弹出，而不是要翻页到所有条目底部才能进行编辑。」
- 原文证据（file + line + exact content）：
  ```
  settings_dialog.py:1976|            edit_button.setAccessibleName(f"编辑类别 {name}")
  1978|                lambda _checked=False, cid=str(name): self._start_edit_category(cid))
  2002|        self.category_editor.setVisible(True)     # 点编辑才弹出
  2013|        self.category_editor.setVisible(True)
  2251|        self.category_editor = QFrame()
  2278|        self.category_editor.setVisible(False)    # 默认隐藏
  2279|        layout.addWidget(self.category_editor)     # ← 加在整页布局末尾，故在底部
  ```
- 根因：编辑按钮在每张类别卡上（1976-1978），但唯一的编辑面板 `category_editor` 挂在整页 `layout` 末尾（2279），卡片多时点编辑要翻到底。
- 汇总时修法：把编辑面板从整页末尾移到「被点卡片的正下方」就地展开（在同一卡片容器内插入，或每张卡自带一个面板）；`_start_edit_category`/`_stop_edit_category`/保存派生链不动。
- 与 003 关系：003 是规则卡片，004 是决策模型类别卡，两处编辑面板，独立但可共用同一「就地展开」模式。
- 状态：仅记录，未实现。

## 005 · 「展开决策配置」开关移到标题右侧同行

- 截图：`.factory/05-reference/ui-feedback-queue/005-policy-advance-toggle-before.png`
- 用户原话：「展开决策模型配置这个标签可以在标题右侧进行同行显示，空出来的距离可以让英语单词这些标题补上。」
- 原文证据（file + line + exact content）：
  ```
  settings_dialog.py:2192|        layout.addWidget(self._section_title("决策模型配置"))
  2195|        policy_advanced_row = QHBoxLayout()
  2196|        self.policy_advanced_toggle = QPushButton("高级设置 ▸（展开决策配置）")
  2203|        layout.addLayout(policy_advanced_row)
  2234|        self.category_cards = QWidget()
  2239|        layout.addWidget(self.category_cards)
  ```
  `_section_title`（533 行）只返回 QLabel，可与开关同放一个 QHBoxLayout。
- 汇总时修法：把标题 QLabel 与 `policy_advanced_toggle` 放进同一个水平布局（标题左、开关右），删掉开关独占的那一行 `layout.addLayout(policy_advanced_row)`；省出的垂直空间让下方 `category_cards`（英语单词等类别卡）上移。`_toggle_policy_advanced`、`setChecked(False)`、高级内容三控件与保存/派生链不动。
- 与 003/004 关系：003 规则表单、004 决策模型就地展开、005 是拦截页标题行排版，三条独立。
- 状态：仅记录，未实现。

## 状态：已汇总出票（2026-12-01）

- 用户拍板：一条一票（12–16 对应 001–005）、按编号串行、每张独立 RED→GREEN。
- 交接：`.factory/HANDOFF-ui-feedback-queue.md`；票据 `.factory/04-tickets/12-*.md` ~ `16-*.md`（ready-for-agent）。
- 出票前备份：`~/.hermes/skills/.curator_backups/clip-ui-queue-20261201/`（源码 251 项 + 配置）。
- 001 截图已补归档：`.factory/05-reference/ui-feedback-queue/001-title-to-selector-gap-before.png`。
- 全部状态「仅记录，未实现」→ 已转为待实现票据；代码未动。

## 汇总时的处理规矩

- 用户一次一张图，每张只记录，不提前合并进代码。
- 用户说「汇总」后：逐条贴原文证据 → clarify 确认每一条的修法 → 统一交接 + 出票（一张票一条或按用户选的粒度）→ TDD。
- 基线：HEAD `6a2db33`，版本 0.2.55，全量 `9 failed, 1074 passed, 183 subtests`。
- 最近备份：`~/.hermes/skills/.curator_backups/clip-ui-feedback-20261201-b/`（票据 11 改动前）；票据 11 后到本次记录未改代码。
