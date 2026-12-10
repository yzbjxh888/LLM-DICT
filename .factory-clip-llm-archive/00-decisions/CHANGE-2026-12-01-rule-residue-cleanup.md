# CHANGE：清除底部规则设置残留 + 通用解析提示改空白占位

状态：已按用户 clarify 确认
日期：2026-12-01
仓库：/home/zhang/Vault/Code/clip-llm0.2-dev-workbuddy

## 一、用户诉求（原文）

> 底部规则设置有残留内容。通用解析那个区域可以设置为空行。

截图 1：拦截页底部「规则设置」标题 +「收起规则设置 ▼」开关 + 四个孤立标签（命中方式/正则/特征/说明），无对应输入框。
截图 2：「「通用解析」是兜底类别，其删除按钮已禁用（兜底类别不可删）。」

clarify 确认：
1. **把底部整个「规则设置」标题+开关+旧容器都移除**（票 17 遗留的兼容外壳，票 18 已不用它编辑了）。
2. 通用解析提示 **保留一行空白占位**（文字清空但保留高度，版面不跳动）。

## 二、原文证据（file + line + exact content）

残留根因（票 18 隐藏旧字段的副作用）：
```
settings_dialog.py
2443|        for compat in (self.policy_pattern, self.policy_feature, self.policy_desc):
2445|            compat.setVisible(False)      ← 只隐藏字段 widget
2446|        editor_layout.addLayout(form)
2447|        self.policy_rule_editor.setVisible(False)
2448|        layout.addWidget(self.policy_rule_editor)
2508|        self.policy_rule_editor.setVisible(bool(expanded))  ← 开关展开时整块显示
```
QFormLayout 的 label 是独立 QLabel，不随 widget 隐藏 → 四个孤立标签露出。

通用解析提示：
```
2287|            f"「{DECISION_MODEL_CATCH_ALL_ID}」是兜底类别，"
2288|            "其删除按钮已禁用（兜底类别不可删）。")
```

## 三、关键约束：不能物理删除旧容器

实测依赖：`policyRuleEditor` / 旧字段 `policy_detector/pattern/feature/desc` / `policyRuleToggle` 被 **7 个测试文件、22 处**引用，其中票 14（6 处）、票 17（8 处）、票 18（5 处）的门都靠它们按 objectName 找对象。物理删除容器会让这些门大面积失败，违反「既有门不改写仍绿」。

**决定**：保留容器与字段对象，但**整块从界面移除**（不 add 到布局 / setParent(None) / 或移到不可见宿主），让界面彻底没有残留，同时门仍能按 objectName 找到对象。实现方在票内说明选择的具体手法，并实测 22 处门全绿。

## 四、决定

1. 拦截页底部「规则设置」标题 + `policyRuleToggle` 开关 + `policyRuleEditor` 旧容器：从可见界面移除（保留对象兼容测试）。
2. `category_disabled_hint`：文字清空为 `""`，但保留 QLabel 对象与固定一行高度（版面不跳动）。
3. 规则卡片就地编辑（票 18 的 `policyRuleCardEditor` + 取消/确定）不受影响，仍是唯一可见编辑入口。
4. 数据源、增删/撤销链、写回逻辑不动。

## 五、验证标准

1. 拦截页底部不再出现「规则设置」标题、开关、四个孤立标签——截图 1 的残留消失。
2. 点规则卡编辑仍就地弹出面板 + 取消/确定（票 18 行为不变）。
3. 决策模型类别区「通用解析」提示文字为空，但保留一行高度，版面不跳动。
4. 票 14/15/16/17/18 既有门不改写仍绿（22 处引用按 objectName 仍可找到对象）。
5. 全量 pytest 基线不退化：`9 failed, 1118 passed, 183 subtests`（分两段跑，单次在 ~87% 会 SIGTERM）。
6. 冻结文件哈希与基线相同；本票只改 `settings_dialog.py`。
7. 真实配置 sha256 前后一致，不打印密钥。

## 六、备份

- 改动前：`~/.hermes/skills/.curator_backups/clip-rule-residue-20261201/`（源码 270 项 + 配置，已校验）
- 未 commit、未 push；0.2.55 包不含本改动。
