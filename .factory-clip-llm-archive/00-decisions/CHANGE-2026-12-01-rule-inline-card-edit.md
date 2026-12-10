# CHANGE：规则编辑改成「卡片就地编辑 + 取消/确定」（修正票 17）

状态：已按用户 clarify 确认
日期：2026-12-01
仓库：/home/zhang/Vault/Code/clip-llm0.2-dev-workbuddy

## 一、用户诉求（原文）

> 我说的一致是与这样一致。在标签下方弹出，界面一样干净没有卡片感。

（附决策模型类别编辑面板截图：标题「中文词语」+ 编辑/删除、类别名输入框、判别描述框、取消/确定、白底无卡片）

**重要修正**：用户说「与决策模型一致」指的是**决策模型的类别编辑面板（点卡片编辑→卡片下方就地弹出→取消/确定）**，不是票 17 做的「高级设置开关 → 标题下统一展开」。票 17 理解偏了。

clarify 确认：**完整照搬类别编辑：规则卡点编辑→卡片下方就地弹出面板+取消/确定，取消不写、确定才写。**

## 二、原文证据（file + line + exact content）

参照——决策模型类别编辑（票 15，用户要的样子）：
```
settings_dialog.py
2293|        self.category_editor = QFrame()
2313|        cancel_add = QPushButton("取消")     ← 取消
2317|        confirm_add = QPushButton("确定")    ← 确定
2319|        card_form.addRow("", card_buttons)
2322|        self.category_editor.setVisible(False)
2323|        self.category_cards_layout.addWidget(self.category_editor)  ← 挂卡片容器内
_edit_category_inline → _start_edit_category(...) + _place_category_editor_after(...)  ← 插到被点卡片正下方
```

现状——规则编辑（票 17，要修正的）：
```
2354-2364|  规则设置标题 + 同行 toggle「展开规则设置」
2369|        self.policy_rule_editor = QWidget()   ← 统一容器
2400|        layout.addWidget(self.policy_rule_editor)  ← 挂在标题下的页面布局
2454|        _toggle_rule_editor: 只切 setVisible
2467|        _start_edit_policy_rule: toggle.setChecked(True)  ← 点卡编辑只开统一开关
```
差异：票 17 是「统一开关 + 标题下展开 + 即时写草稿 + 无取消确定」；用户要「点卡片编辑 → 卡片下方就地弹出 + 取消/确定 + 取消不写确定才写」。

## 三、决定

1. 规则编辑面板改成决策模型类别编辑同款：点规则卡「编辑」→ 面板插到**该规则卡正下方**就地展开（照 `_place_category_editor_after` 手法）。
2. 面板内四行字段 + **取消/确定** 按钮；**取消＝不写草稿、只收起面板**；**确定＝写回该规则草稿**。
3. 字段从「textChanged 即时 `_flush_policy_rule`」改为「确定时才写」——这是行为变化，用户已确认。
4. 票 17 的统一开关（标题 + `policy_rule_toggle` + 标题下展开）如何处理：以「不破坏既有门禁」为前提移除或保留为隐藏兼容；实现方在票内说明选择。
5. 规则卡的增删/撤销链、`spec/builtin_policy.json` 数据源、字段归属不动。

## 四、验证标准

1. 点某张规则卡「编辑」→ 面板在该卡正下方出现，白底无卡片边框。
2. 改字段 → 草稿未变；点「确定」→ 写回该规则；点「取消」→ 草稿不变、面板收起。
3. 点另一张卡编辑 → 面板移到那张卡下方，旧编辑取消。
4. 票 14/15/16/17 的既有门不改写仍全绿（若某门与「确定才写」冲突，在票内说明并只做必要适配，不删保护）。
5. 全量 pytest 基线不退化：`9 failed, 1108 passed, 183 subtests`。
6. 冻结文件哈希与基线相同；本票只改 `settings_dialog.py`。
7. 真实配置 sha256 前后一致，不打印密钥。

## 五、备份

- 改动前：`~/.hermes/skills/.curator_backups/clip-rule-inline-card-20261201/`（源码 266 项 + 配置，已校验）
- 未 commit、未 push；0.2.55 包不含本改动。
