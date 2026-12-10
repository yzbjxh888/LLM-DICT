# HANDOFF — 软盘只保存不关窗（票 20）+ 当前配置固化为新基线（票 21）

> 本文件自包含。新会话只需读本文件 + 它指向的 CHANGE，不需要读本会话对话。
> 两张票独立，按编号做，做完一张停下来给用户看。

## 1. 来源与用户拍板

用户两条问题：①底部「保存设置」点击应不关窗或功能上与确定一致；②读取当前设置页作为初始设置，恢复初始时回到当下状态，但不含 apikey 和 base_url。

clarify 确认：
- 票 20：**软盘＝只保存不关窗；勾＝保存并关闭**。
- 票 21：**新出厂 9 类（无「代码」），墓碑/门禁按新基线迁移；只脱敏 api_key/base_url/api_url，max_tokens 保留**。

证据与差异盘点：`.factory/00-decisions/CHANGE-2026-12-01-buttons-and-baseline-freeze.md`。

## 2. 票 20 关键（先看这个坑）

`settings_dialog.py:394-411`：勾 `settingsOk`、软盘 `settingsApply` 都接 `_accept`（保存+关闭），tooltip 写反。**坑**：`_apply` 注释明说「只应用不关闭会让用户看到『保存没生效』」——子进程写盘后主进程要等子进程退出才收到配置。所以软盘改只保存不关窗，**必须确保 `self.applied.emit(...)` 真把配置回传主进程**，否则功能坏。实现方在票内验证 applied 信号/快照对齐。

## 3. 票 21 关键

- 当前配置 vs 出厂 spec 差异：类别 10→9（只删「代码」）、路由 11→10、意图 41→35、大量运行时字段（desktop_* 等）出厂无、墓碑 `['代码']`。
- 固化：当前调好字段值进 `spec/builtin_settings.json`，凭据（api_key/base_url/api_url）清空；生成后扫描真实凭据前 8 字符要求 0 命中；打包 tar/deb 同样扫描。
- 恢复按钮 `_confirm_factory_reset`（3096）改为从 `load_defaults().as_dict()` 重建 + 回填当前凭据（凭据字段放单一数据表）。
- 门禁迁移：类别数/路由数/提示词长度带/芯片声明/tooltip 字面量等固定值——改期望值保断言，票内记录；不放宽质量带。
- 披露语义变化（新出厂无「代码」）。

## 4. 权威文件与命令

- 仓库根：`/home/zhang/Vault/Code/clip-llm0.2-dev-workbuddy`；venv `.venv/bin/python`
- 测试：分两段跑（单次全量在 ~87% 被 SIGTERM），基线 **`9 failed, 1125 passed, 183 subtests`**。
- 当前 HEAD `6a2db33`，版本 0.2.55。

## 5. 备份

`~/.hermes/skills/.curator_backups/clip-baseline-freeze-20261201/`：`builtin_settings.json.before`（原件 10 类）、`source-before-freeze.tar.gz`、`user-config-before-freeze.tar.gz`。冻结前 spec sha `adffdf39…912`、config sha `d501f498…637`。

## 6. 完成标准

- 票 20：软盘点后窗口仍在且配置写盘+主进程收到；勾点后保存并关闭；tooltip 反映新行为；既有门不破。
- 票 21：spec 无真实凭据前缀；出厂 9 类/10 路由/35 意图；端到端恢复返回调好提示词且凭据保留；门禁迁移有记录；真实配置未被冻结改写；打包后再扫凭据。
- 两票 TDD RED→GREEN；全量失败数不超基线 9；冻结文件（本票涉及 spec 除外）哈希不变；不 commit、不 push。

## 7. 交互约束

决策前 clarify、先贴原文证据；没回答≠同意；一次一票不提前合并。
