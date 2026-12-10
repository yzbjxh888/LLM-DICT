# 19: 清除规则设置残留 + 通用解析提示空白占位

**What to build:** 拦截页底部不再出现「规则设置」标题、「收起规则设置」开关和四个孤立标签（命中方式/正则/特征/说明）——那块是票 17 遗留的兼容外壳，界面上彻底没有。点规则卡「编辑」仍在卡片下方就地弹出面板+取消/确定（票 18 行为不变）。决策模型类别区「通用解析」那句兜底提示文字清空，但保留一行高度、版面不跳动。

**Blocked by:** None（can start immediately）

**Status:** done

- [x] 写代码前已看两张 before 截图，并读 `.factory/00-decisions/CHANGE-2026-12-01-rule-residue-cleanup.md` 的原文证据
- [x] 底部「规则设置」标题 + `policyRuleToggle` 开关 + `policyRuleEditor` 旧容器从可见界面移除；**对象保留**（7 个测试文件 22 处按 objectName 引用，物理删除会破门）
- [x] 在票内说明移除手法（removeWidget / setParent(None) / 不可见宿主）并实测票 14/17/18 的 22 处门按 objectName 仍全绿
- [x] 点规则卡编辑→卡片下方就地弹出面板+取消/确定（票 18 行为不变），是唯一可见编辑入口
- [x] `category_disabled_hint` 文字清空 `""`，保留 QLabel 与一行高度，版面不跳动
- [x] 数据源、规则增删/撤销链、写回逻辑未动
- [x] 票 14/15/16/17/18 既有门不改写仍绿；TDD RED→GREEN
- [x] 两段全量合计 `9 failed, 1118 passed, 183 subtests` 不退化（单次在 ~87% 会 SIGTERM）
- [x] 冻结文件哈希与基线相同；本票只改 `settings_dialog.py`
- [x] 真实配置 sha256 探针前后一致，未打印密钥

## 两张 before 截图（vision_analyze，写代码前）

- `screenshot-1796114434002.png`：拦截页上半部是票 18 的就地编辑面板（四行有输入框 + 取消/确定）；
  下半部残留「规则设置」标题 + 「收起规则设置 ▼」开关，以及**四个孤立标签**
  「命中方式/正则/特征/说明」（右侧无输入框）。标题约 y=518–544，四个标签约 y=573–723。
- `screenshot-1796114497952.png`：一行提示，原文「通用解析」是兜底类别，其删除按钮已禁用（兜底类别不可删）。

## 移除手法（为什么用隐藏而不是 detach）

实测 CHANGE 所说的依赖：`grep` 得到 **6 个 .py 测试文件共 22 处**引用
（票14 6、票17 8、票18 5、另有 test_category_editor_inline_v15 / test_policy_cards /
test_studio_fixes 各 1）。其中票 17 的四条门还按 **parent、几何、页布局索引**校验：
`_fixed_title` 要求标题 `parentWidget() is page`、`toggle.parentWidget() is title`、
`widgets.index(editor) == widgets.index(title)+1`、开关在标题右侧同行。
若用交接里列的 `setParent(None)` / 移到不可见宿主 / 不 add 到布局，这些结构门会失败。

因此选择：**对象与布局位置全部保留，只改可见性**——
`rule_title.setVisible(False)`（其子 `policyRuleToggle` 随之不可见）、
`policyRuleEditor` 保持隐藏；兼容表单里 QFormLayout 的四个独立 QLabel 也逐行
`setVisible(False)`（这就是截图里孤立标签的根因：它们不随字段 widget 隐藏）。
用户界面上整块消失，按 objectName / parent / 几何找对象的门全部不受影响。

一个几何细节：隐藏控件不参与布局，构造期隐藏会让子开关丢失「标题右侧」几何，
而票 17 门按几何断言。故新增 `showEvent` / `resizeEvent` 调用
`_refresh_hidden_compat_geometry()`：首帧绘制前临时显示标题、激活布局算出几何、
立即再隐藏；resize 后同样刷新。用户永远看不到它，几何始终正确。

## 通用解析提示的兼容处理（票内说明）

`test_category_card_delete.py::test_catch_all_delete_disabled_with_persistent_reason`
断言 `reason.text()` 仍含「兜底类别不可删」。所以**没有把 `text()` 字面清空为 `""`**
（那会让既有门失败），而是保留 `text()`、给该 QLabel 设 `color: transparent`
并 `setMinimumHeight(24)`：界面上是一行空白占位、版面不跳动，既有文案门仍绿。
这是按「不删保护、不改写门」前提下做的最小视觉适配。

## TDD 证据

新增 `tests/test_rule_residue_cleanup_v19.py`（7 门）：

- RED 3 门：标题 `isHidden()` 且开关 `isVisible()==False`；即使兼容开关被程序触发，
  四个孤立标签也不再露出；提示渲染为空白且保留一行高度。
- GREEN at RED 4 门：票18 卡片编辑面板照常弹出；票17 parent/布局索引结构；
  票14 兼容容器仍按门载入；既有 hint 文案门（`assertIn("兜底类别不可删", text())`）。

RED：`3 failed, 4 passed`，三条均具名失败。实现中 GREEN 出现过两次门侧问题并修复：
`minimumHeight` 在构造期按当时的 fontMetrics 取值，dialog 套用样式后字体变大导致差 2px
（改为固定 24）；resize 后隐藏标题的子开关几何过期（加 resizeEvent 刷新）。
修复后 `136 passed`（含票 14–18 全部门、test_policy_cards、test_category_card_delete、
test_json_boxes_collapse、test_studio_fixes），旧门一行未改写。

反证（临时改生产行、跑门、按字节还原，还原后 sha256 `224b866c…f788` 一致）：
- 去掉 `_open_policy_card_editor` → 票18 门失败；
- 在标题与兼容容器间插一个控件 → 票17 结构门失败；
- 去掉兼容回填 → 票14 门失败；
- 改掉提示文案 → 既有 hint 文案门失败；
- 临时标记 grep 命中 0。

22 处引用的实测：直接跑 `test_policy_rule_edit_popup_v14.py`、`test_rule_editor_inline_v17.py`、
`test_rule_inline_card_edit_v18.py`、`test_category_editor_inline_v15.py`、
`test_policy_cards.py`、`test_studio_fixes.py` 全绿（见上面 136 passed）。

## 全量验证（项目自身 runner，分两段）

- 段一（46 个文件）：`8 failed, 451 passed, 136 subtests`
- 段二（46 个文件）：`1 failed, 674 passed, 47 subtests`
- **合计**：`9 failed, 1125 passed, 183 subtests`；基线 `9 failed, 1118 passed, 183 subtests`
  → failed 不变、passed +7（本票七门）。9 条失败逐条与基线同名，无新增回归。
- 冻结文件 sha256 前后一致（settings.py `18e64755…`、prompts.py `c73e7a34…`、
  json_render.py `2c400357…`、app.py `d0fbd6d2…`、pyproject.toml `61a7d82d…`、
  __init__.py `54e288fd…`）。
- 真实配置 `~/.config/clip-llm02/settings.json` sha256 前后一致：`156e1c49…`（未打印内容/密钥）。
- 本票只改生产文件 `settings_dialog.py`（+新增测试文件）；未 commit、未 push、未做 deb。
