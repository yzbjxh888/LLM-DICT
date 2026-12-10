# 12（反馈001）: 提示词模板页标题与「请选择模板」行距离太远

**What to build:** 打开设置→提示词模板页，页签标题「提示词模板 / 文本模板与图片模板」下方的「请选择模板 + ＋新增模板 + 删除选中」那行紧贴在标题下面、内容贴顶，不再被推到页面底部留出大片空白。选中模板后属性区照旧在这行下面显示，其它行为不变。

**Blocked by:** None（can start immediately）

**Status:** done

- [x] 写代码前已用 vision_analyze 打开 `.factory/05-reference/ui-feedback-queue/001-title-to-selector-gap-before.png`
- [x] 实测确认根因：票据 11 隐藏属性区后，`_scroll` 的 `widgetResizable=True`（settings_dialog.py:421+）把内容区拉满，导致下拉行沉底；在票内记录实测证据，不凭推断下结论
- [x] 修法只改 `_build_prompts` / `_scroll` 对该页的布局（`settings_dialog.py:1208-1226` / 421+），让内容贴顶：给下拉行加 `QSizePolicy.Fixed` 或在其下 `addStretch(1)`，或对该页关 `widgetResizable`
- [x] 未选中时下拉行紧贴说明文字、无大片空白；选中后属性区内容顺序不变
- [x] 票据 11 的占位项「请选择模板」与属性区显隐逻辑未改；`_load_route_prompt`/保存链一行不动
- [x] TDD RED→GREEN；全量 pytest `9 failed, 1074 passed, 183 subtests` 不退化
- [x] 冻结文件哈希与基线相同；本票只改 `settings_dialog.py`
- [x] 真实配置 sha256 探针前后一致，未打印密钥

## 截图核对（vision_analyze，写代码前）

`001-title-to-selector-gap-before.png`（约 1304×320）：标题「提示词模板 / 文本模板与图片模板」在 y≈40–70；
「请选择模板」下拉框与「＋ 新增模板」「删除选中」在 y≈253–304。标题下沿到下拉框上沿约
**183px 纯白空白**，中间无任何控件。与用户反馈一致。

## 根因实测证据（票内确认，不用推断、不用 mapTo）

离屏脚本 `probe_t12_rootcause.py` / `probe_t12_rootcause2.py`，`QT_QPA_PLATFORM=offscreen`，
`SettingsDialog(load_defaults())`，对话框 resize 到 1200×760，滚动区 viewport 956×604。
只用父相对的 `geometry()/y()/height()`，**不调用 mapTo**。三次读数：

| 场景 | page.sizeHint.h | page 实际高 | 下拉行 y（page 内） | 下拉行下方余量 |
|---|---:|---:|---:|---:|
| 原样：`widgetResizable=True` | 86 | 563 | **164** | 406 |
| 新对话框、`widgetResizable=False`（show 前设置） | 86 | 439 | 123 | 323 |
| 原样 + 页布局末尾 `addStretch(1)` | 86 | 563 | **6** | 564 |

页布局逐项（原样）：item0 隐藏说明 QLabel、item1 下拉行(y=164)、item2 隐藏属性区、
item3 vision 行「图片默认排最前」(y=362)。末尾无 spacer。

结论（实测，不照搬推断）：
- `setWidgetResizable(True)` 确实把内容页从 sizeHint 86 拉到 563，坐实「内容区被拉伸」；
- 剩余高度被均摊进当前可见的两行，下拉行沉到 y=164、vision 行到 y=362，形成标题下大片空白；
- **单关 `widgetResizable` 只到 y=123，并不能贴顶** —— 所以此前「只要关掉 widgetResizable」的推断不成立；
- 末尾 `addStretch(1)` 把 477px 余量全部分配给 spacer，下拉行回到 y=6（页边距 6px），内容贴顶。

修法：`_build_prompts` 在 `layout.addLayout(vision_row)` 之后加一行 `layout.addStretch(1)`，
不动 `_scroll` 的公共逻辑、不动属性区、不动数据/保存链。

## TDD 证据

新增 `tests/test_title_selector_gap_v12.py`（3 个用例）：

- A `test_selector_row_is_near_page_top_when_no_template_selected`：未选中时下拉行 y ≤ 12（RED 实测 164）。
- B `test_trailing_stretch_absorbs_leftover_page_height`：页布局末尾为可纵向伸展的 spacer，
  且实际absorb高度 ≥ 100（RED 时为 None）。
- C `test_attribute_panel_stays_below_selector_row_when_selected`：选中后属性区仍在下拉行之后
  —— 故意 GREEN at RED 的回归守卫。

- RED（改生产代码前）：`2 failed, 1 passed`，A/B 均按预期失败，C 按分类 GREEN。
- GREEN：`3 passed`；连同票据 11 的 `test_route_attrs_on_select.py`：`11 passed`。
- 反证（临时改生产行、跑门、按字节还原，还原后 sha256 与改前一致 `8e8e176b…`）：
  - 删除 `layout.addStretch(1)` → A、B 两条具名失败（`2 failed, 1 passed`）；
  - 把属性区改成 `insertWidget(0, …)` → C 具名失败（`1 failed, 2 passed`）；
  - 结束后 grep 临时标记命中 0。

## 途中发现并修复（测试侧）

首次全量跑到约 90% 时 SIGBUS（exit 135）。`PYTHONFAULTHANDLER=1` 显示崩在
`_ZN7QObjectD1Ev` ← `QApplication::notify` ← `processEvents()`，Python 栈顶是本票新测试
`setUp` 的 `QApplication.processEvents()`（全量后段，其它模块已删除的对象仍有 posted events）。
改为本地 `page.layout().activate()`（show+resize 后几何已正确），去掉全局事件处理；
此后**重新验证 RED→GREEN 与两条反证**，全量正常跑完。生产代码未因这次崩溃改动。

## 全量验证（项目自身 runner）

- 基线（改动前）：`.venv/bin/python -m pytest -q` → `9 failed, 1074 passed, 183 subtests`
- 完成本票：`.venv/bin/python -m pytest -q` → `9 failed, 1077 passed, 183 subtests`
- 差值：passed +3（本票三个门），failed 保持 9；9 条失败逐条与基线同名（test_baseline ×6、
  test_decision_fallback_and_label_v22 ×1、test_decision_model_instructions ×1、
  test_unified_config ×1），无新增回归。
- 冻结文件 sha256 前后逐一比对一致：settings.py `18e64755…`、prompts.py `c73e7a34…`、
  json_render.py `2c400357…`、app.py `d0fbd6d2…`、pyproject.toml `61a7d82d…`、__init__.py `54e288fd…`。
- 真实配置 `~/.config/clip-llm02/settings.json` sha256 前后一致：`156e1c49…`（未打印内容/密钥）。
- 本票只改生产文件 `settings_dialog.py`（+新增测试文件）；未 commit、未 push、未做 deb。
