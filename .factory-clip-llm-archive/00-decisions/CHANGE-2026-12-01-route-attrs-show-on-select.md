# CHANGE：提示词模板属性区「选中后才显示」

状态：已按用户 clarify 确认
日期：2026-12-01
仓库：/home/zhang/Vault/Code/clip-llm0.2-dev-workbuddy
对应截图：`.factory/05-reference/ui-route-selection/before-route-attrs-always-visible.png`

## 一、用户诉求（原文）

> 这个区域是不是选中提示词模板后在显示比较合理？
> 这些内容属于提示词的属性。在没有选择提示词时就显示会觉得有些不美观。我觉得应该在选中提示词的下面进行显示。并且尽量不占用那么大布局。

本轮只处理这一张图、这一问题。clarify 确认：**去掉默认选中，没选中时整块不显示，点选模板后才显示。**

## 二、原文证据（file + line + exact content）

`src/clipllm02/studio/settings_dialog.py`（票据 10 完成后的当前版本，sha256 `e01aac45…5494fd8`）：

模板选择下拉框（在这块的正上方，是页面固定头部）：
```
1216|        row = QHBoxLayout()
1217|        self.route_combo = QComboBox()
1218|        self.route_combo.currentIndexChanged.connect(self._load_route_prompt)
1219|        row.addWidget(self.route_combo, 1)
1220|        self.add_route_button = QPushButton("＋ 新增模板")
1223|        self.del_route_button = QPushButton("删除选中")
1226|        layout.addLayout(row)
```

用户截图中的那一块（同一 `QVBoxLayout`，紧跟下拉框之后）：
```
1234|        self.field_cards = QWidget()
1241|        self.add_field_button = QPushButton("＋ 新增字段")
1245|        self.custom_field_button = QPushButton("＋ 自建字段")
1255|        self.field_disabled_hint = QLabel(
1256|            "至少保留 1 个字段；仅剩 1 个时删除按钮禁用。")
1330|        name_row = QHBoxLayout()
1331|        name_row.addWidget(QLabel("显示名"))
1340|        self.route_advanced_toggle = QPushButton("高级设置 ▸（展开模板 JSON）")
```

这块的内容已经跟着选中模板走：
```
1005|        rid = self.route_combo.currentData() if hasattr(self, "route_combo") else None
1006|        pack = (self.data.get("routes") or {}).get(rid) or {}
1007|        fields = pack.get("fields") or []
1008|        sections = pack.get("sections") or {}
```

加载入口在没选中时已提前返回（不会崩，但**不隐藏控件**）：
```
1503|    def _load_route_prompt(self, _index: int) -> None:
1504|        route_id = self.route_combo.currentData()
1505|        if not route_id:
1506|            return
```

默认选中的来源：`_rebuild_route_combo` 只 addItem，**没有插入「请选择」占位项，也没有 setCurrentIndex(-1)**，Qt 的 QComboBox 在加入第一个可选 item 时自动选中它（组标题 disabled，第一enabled item 即第一条模板）：
```
1390|        combo.addItem(title, None)   # 组标题，setEnabled(False)
1397|            combo.addItem(label, rid)  # 第一条可选模板 → Qt 自动成为 currentIndex
...
1406|        self._load_route_prompt(combo.currentIndex())
```

## 三、根因

1. **默认选中**：QComboBox 加入首个可选项即自动选中第一条模板，所以一进设置页这块就有内容。
2. **没做空态隐藏**：`_load_route_prompt` 在 `not route_id` 时只 `return`，没有把「属性区」整体隐藏；且当前永远不会走到这个分支（因为总有默认选中）。

结论：这不是控件位置问题（这块**已经在下拉框下面**，`1217` → `1234`），而是**空态可见性 + 默认选中**问题。

## 四、决定（用户已确认）

1. `_rebuild_route_combo`：在分组之前插入一个占位项，如 `combo.addItem("请选择模板", None)`，并 `setCurrentIndex(0)` 指向它；后续重建时若当前没有有效 rid，仍停在占位项。
2. 新增一个属性区容器 widget（把 `field_cards` / `＋新增字段` / `＋自建字段` / `field_warning` / `field_disabled_hint` / 显示名行 / 高级设置开关 / `route_prompt` 包起来），只切 `setVisible(bool(route_id))`。
3. `_load_route_prompt`：`not route_id` 时隐藏属性区并清空/保留字段卡草稿均可（建议只隐藏，不动数据），有 rid 时显示。
4. 其余 `textChanged`、`setPlainText`、`blockSignals`、保存与派生链一行不动。
5. 「尽量不占用那么大布局」本轮**不做**——用户 clarify 选的是「去掉默认选中，没选中不显示」这一项；压缩布局是下一张图的事，按「一次一张图」规矩不提前合并。

## 五、验证标准

1. 打开设置页进入提示词模板：下拉框停在「请选择模板」，属性区整块不可见。
2. 下拉框选一条模板后：属性区显示，内容与该模板一致（字段卡、显示名、高级设置折叠态）。
3. 切回「请选择模板」：属性区再次隐藏，不报错、不误 dirty。
4. 选中态下的新增字段/自建字段/改名/高级设置展开/保存全部照旧生效。
5. 全量 pytest 基线不退化：`9 failed, 1066 passed, 183 subtests`（9 项既有失败不算回归）。
6. 冻结文件哈希相对改动前备份逐一相同；本票只改 `settings_dialog.py`。
7. 真实配置 sha256 探针前后一致，不打印密钥。
8. 六态：默认（未选中，隐藏）/ 选中显示 / 空 / 成功 / 错误 / 禁用都接线。

## 六、备份

- 改动前：`~/.hermes/skills/.curator_backups/clip-ui-feedback-20261201-b/`（源码 239 项 + 配置，已校验）
- 更早一份：`~/.hermes/skills/.curator_backups/clip-ui-feedback-20261201/`
- 未 commit、未 push；0.2.55 包不含本改动。
