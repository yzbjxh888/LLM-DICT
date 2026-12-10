# CHANGE：拦截规则表单改成决策模型那种「标题下就地展开」

状态：已按用户 clarify 确认
日期：2026-12-01
仓库：/home/zhang/Vault/Code/clip-llm0.2-dev-workbuddy

## 一、用户诉求（原文）

> 拦截规则下标签的弹出方式能与现有的决策模型配置标签的弹出方式一致吗？像上面一样与背景形成一种整体，而不是单独的卡片，也是在标签下弹出而不是底部。

clarify 确认：**照搬决策模型：规则设置标题固定 + 同行开关，点开在标题下就地展开，去掉独立 QWidget 卡片感。**

## 二、原文证据（file + line + exact content）

`src/clipllm02/studio/settings_dialog.py`（基线 sha `b468ee99…415e`）

参照——决策模型配置（票 10/16 后的目标样式）：
```
2233|        # 票据16：标题与「展开决策配置」开关同处一行...
2235|        title = self._section_title("决策模型配置")
2236|        title_row = QHBoxLayout(title)            ← 开关挂在标题自己的布局里
2244|        self.policy_advanced_toggle = QPushButton("高级设置 ▸（展开决策配置）")
2248|        title_row.addStretch(1)
2249|        title_row.addWidget(self.policy_advanced_toggle)
2250|        layout.addWidget(title)                   ← 标题是页面第一个直接子控件
toggle: for widget in self._policy_advanced_widgets: widget.setVisible(expanded)
                                                     ← 标题下就地展开，与背景同层
```

现状——拦截规则（票 14）：
```
2349|        # 票据14：规则表单收进容器，默认隐藏；点规则卡「编辑」才展开。
2354|        self.policy_rule_editor = QWidget()
2355|        self.policy_rule_editor.setObjectName("policyRuleEditor")
2356|        editor_layout = QVBoxLayout(self.policy_rule_editor)
2357|        editor_layout.addWidget(self._section_title("规则设置"))   ← 表单自带标题，另起一块
2382|        self.policy_rule_editor.setVisible(False)
2383|        layout.addWidget(self.policy_rule_editor)                  ← 挂在整页末尾，独立一块
```

差异：决策模型＝标题行 + 同行开关 + 标题下就地展开、无独立卡片边框；拦截规则＝点规则卡编辑 → 表格下方单独弹出带自己标题的 QWidget 块。

## 三、决定

1. 规则设置区改成跟决策模型同一结构：`规则设置` 标题固定在页面上（页面第一个直接子控件，与开关同行——照票16 `QHBoxLayout(title)` 手法），标题右侧放同行开关（如「展开规则设置 ▸」），点开关在标题下方就地展开表单。
2. 表单（`命中方式/正则/特征/说明`）从 `policy_rule_editor` 独立 QWidget 中迁出，改挂在标题下方的页面布局中；去掉带边框/独立标题的卡片感，与背景一体。
3. 保留票 14 的点规则卡「编辑」仍可选中并展开同一表单（两条入口并存：开关 + 点卡编辑）——但避免双重触发冲突。
4. `_flush_policy_rule` 接线、`policy_detector/pattern/feature/desc` 字段、`spec/builtin_policy.json` 数据源、规则增删/撤销链一律不动。

## 四、验证标准

1. 拦截页：`规则设置` 标题固定显示、右侧有同行开关；未展开时表单不可见。
2. 点开关 → 表单在标题正下方就地展开，与背景一体（无独立卡片边框/自带标题）。
3. 点规则卡「编辑」→ 同一表单展开且载入该规则，两条入口不冲突。
4. 表单四行可改、写回同一条规则，保存派生链不变。
5. 全量 pytest 基线不退化：`9 failed, 1100 passed, 183 subtests`。
6. 冻结文件哈希与基线相同；本票只改 `settings_dialog.py`。
7. 真实配置 sha256 前后一致，不打印密钥。
8. 票据 14/15/16 的既有门禁不改写仍全绿（规则编辑、就地展开、标题同行）。

## 五、备份

- 改动前：`~/.hermes/skills/.curator_backups/clip-rule-editor-20261201/`（源码 262 项 + 配置，已校验）
- 未 commit、未 push；0.2.55 包不含本改动。
