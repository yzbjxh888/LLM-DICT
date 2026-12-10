# CHANGE：按钮——软盘改「只保存不关窗」+ 当前配置固化为新出厂基线

状态：已按用户 clarify 确认
日期：2026-12-01
仓库：/home/zhang/Vault/Code/clip-llm0.2-dev-workbuddy
拆票：票 20（按钮）、票 21（基线固化），独立

## 一、用户诉求（原文）

> 1.设置页底部点击保存设置时应该不关闭窗口，要么功能上与点击确定功能上一致了。
> 2.你可以读取一下我现在的设置页内容作为初始设置，以后恢复初始设置时则恢复到当下状态，但不包含大模型的apikey和base_url

clarify 确认：
- 票 20：**软盘（settingsApply）＝只保存不关窗；勾（settingsOk）＝保存并关闭**（按 tooltip 现义反过来）。
- 票 21：当前配置固化为新出厂基线，**新出厂 9 类（无「代码」）**，墓碑/门禁按新基线迁移；**只脱敏 api_key/base_url/api_url**，max_tokens 等数值保留。

## 二、原文证据（file + line + exact content）

### 票 20 按钮接线
```
settings_dialog.py
394|        ok_button = buttons.button(QDialogButtonBox.Ok)
395|        _icon_button(ok_button, "settingsOk", "save", "保存设置", ...)         ← 勾
400|        apply_button = buttons.button(QDialogButtonBox.Apply)
401|        _icon_button(apply_button, "settingsApply", "apply", "保存设置并关闭", ...)  ← 软盘
406|        buttons.accepted.connect(self._accept)     ← 勾 → _accept（保存+关闭）
410|        apply_button.clicked.connect(self._accept) ← 软盘 → 也是 _accept（保存+关闭）
3213|    def _accept(self):
3214|        if self._apply():
3215|            self.accept()
```
**坑（已标注给实现方）**：`_apply` 内注释「勾与软盘都执行完整保存：_apply 只写子进程磁盘，主进程要等子进程正常退出才收到配置；只『应用不关闭』会让用户看到『保存没生效』」。所以软盘改只保存不关窗时，必须确保 `self.applied.emit(...)`（3181-3211 内已有）真的把配置回传主进程，否则用户看到「保存没生效」。

### 票 21 基线差异盘点（只读、凭据脱敏）
- 类别 10→9、路由 11→10：差异**只有「代码」**被删；墓碑 `removed_decision_categories: ['代码']`
- 意图 41→35
- 大量运行时补全字段出厂 spec 没有：`desktop_*`、`json_escape_rules`、`legacy_rules`、`decision_model_enabled` 等
- 脱敏字段：`desktop_api_key`、`desktop_api_url`、`desktop_vision_api_key`、`desktop_vision_api_url`（保留 max_tokens、hotkeys 等）

## 三、决定与验证标准

### 票 20
1. 软盘按钮点按 → `_apply()` 写盘 + `applied.emit` 回传主进程，但**不 `self.accept()`**（窗口不关）。
2. 勾按钮点按 → `_accept()`（保存 + 关闭）不变。
3. 软盘 tooltip 改为「保存设置（不关闭）」之类，反映新行为；勾保持「保存设置」。
4. 实测：软盘点后窗口仍在、配置已写盘且主进程收到（applied 信号/快照对齐）；勾点后窗口关闭。
5. 不破坏「保存没生效」的既有教训——重点验证主进程回传。

### 票 21
1. 以当前真实配置为源，把调好的字段值固化进 `spec/builtin_settings.json`（出厂基线）：9 类（无代码）、10 路由、35 意图、当前提示词/阈值/开关等。
2. 凭据脱敏：api_key/base_url/api_url 类字段清空；生成 spec 后扫描真实凭据前 8 字符，要求 0 命中；打包后的源码 tar 与 deb 同样扫描。
3. 恢复按钮 `_confirm_factory_reset`（3096）改为从 `load_defaults().as_dict()` 重建（新基线），再回填当前凭据（否则恢复后模型配置被清空、连不上模型）。凭据字段定义放单一数据表，避免漏字段。
4. 门禁迁移：类别数/路由数/提示词长度带/芯片声明/tooltip 字面量等固定值门禁会因基线变化失败——更新期望值、保留断言、票内记录原因；不放宽质量带。
5. 明确披露语义变化（新出厂无「代码」、依赖当前配置状态）。
6. 验证：全量 exit 0 或失败数不增加（基线既有 9 项同名失败）；冻结 spec 无真实凭据前缀；出厂类别/路由数为 9/10；端到端按钮恢复返回调好的提示词且凭据保留；真实用户配置未被冻结改写。

## 四、备份

- `~/.hermes/skills/.curator_backups/clip-baseline-freeze-20261201/`：`builtin_settings.json.before`（出厂 spec 原件，10 类）、`source-before-freeze.tar.gz`（源码 274 项）、`user-config-before-freeze.tar.gz`（真实配置）
- 冻结前 spec sha `adffdf39…912`、config sha `d501f498…637`
- 未 commit、未 push。
