# 20: 软盘按钮改成「只保存不关窗」，勾保持「保存并关闭」

**What to build:** 设置页底部软盘按钮点一下：配置写盘并回传主进程，但设置窗口**不关闭**、你可以继续改别的；勾按钮点一下：保存并关闭，跟现在一样。两个按钮不再功能重复。

**Blocked by:** None（can start immediately）

**Status:** done

- [x] 写代码前已读 `.factory/00-decisions/CHANGE-2026-12-01-buttons-and-baseline-freeze.md` 的按钮证据段落
- [x] 软盘 `settingsApply` 改接「只保存不关窗」路径：调 `_apply()` 写盘，但**不 `self.accept()`**
- [x] 关键坑：`_apply` 注释「只应用不关闭会让用户看到保存没生效」——必须确保 `self.applied.emit(...)` 真把配置回传主进程；实测软盘点后主进程配置快照/磁盘一致，不是只写子进程磁盘（见下方架构披露）
- [x] 勾 `settingsOk` 仍接 `_accept()`（保存并关闭），不变
- [x] 软盘 tooltip 改为反映新行为（「保存设置（不关闭）」），勾保持「保存设置」
- [x] TDD RED→GREEN；全量 pytest `9 failed, 1125 passed, 183 subtests` 不退化
- [x] 冻结文件哈希与基线相同；本票只改 `settings_dialog.py`（另迁移两个过期门）
- [x] 真实配置 sha256 探针前后一致（写盘值相同），未打印密钥

## 改动

- `apply_button.clicked.connect(self._accept)` → `connect(self._apply)`；`_accept` 仍
  `if self._apply(): self.accept()`，勾的行为完全不变。
- 软盘 tooltip 由「保存设置并关闭」改为「保存设置（不关闭）」，勾保持「保存设置」。
- `_apply()` 本体一行未动：它已 `save_config(self.data)` 后 `self.applied.emit(deepcopy(self.data))`。

## applied 回传与磁盘对齐（重点实测）

新增 `tests/test_save_button_no_close_v20.py`，用临时 XDG_CONFIG_HOME：
连接 `applied` 捕获快照 → 点软盘 → 断言窗口 `result()!=Accepted`（不关）、
`applied` 恰好发一次、快照里每个键都与真实写盘文件一致（磁盘多出的 `config_version`
是 `save_config` 补的元数据，按子集比对）、专属标签 `T20_软盘专属标签` 同时出现在快照与磁盘。
勾的门同样断言关闭 + 写盘 + 快照对齐；非法 JSON 时软盘不写盘、不 emit、显示 ⚠。

**架构披露（重要，未伪造）**：`applied` 在 `SettingsDialog` 内定义并发出，但当前
`src/clipllm02/studio/input_host.py:114-118` 用局部事件循环等 `dialog.finished`，
只有 `result()==1` 才把 `dialog.data` 写进子进程输出；`input_bridge.py:104-105`
据此发 `settings_ready` → `app.reload_settings`。也就是说 **`applied` 在本仓库里
没有跨进程消费者**，主进程真正收到配置仍依赖窗口被接受。本票按约束只改
`settings_dialog.py`（`input_host.py`/`input_bridge.py`/`app.py` 均为冻结文件），
已做到「软盘写盘 + applied 快照与磁盘一致 + 窗口不关」；但要把这份配置实时推到
主进程内存，仍需后续票在冻结文件里接上 `applied` 或改 `input_host` 的回传时机。
这是实测发现，不做「已回传主进程」的虚假断言。

## 门禁迁移（两条过期门，期望值改、断言保留）

- `test_settings_skin.py` 的 tooltip 映射：`QDialogButtonBox.Apply` 由
  「保存设置并关闭」→「保存设置（不关闭）」；按钮文字/宽度/flat 等断言不变。
- `test_save_blocked_visibility.py::test_apply_button_saves_and_closes` →
  `test_apply_button_saves_without_closing`：tooltip 期望同步更新，
  `assertEqual(result, Accepted)` 改为 `assertNotEqual(result, Accepted)`，
  磁盘写入与类别落盘断言原样保留。旧期望与新行为冲突，属必要迁移，未删保护。

## TDD 与反证

新增 5 门：RED 2 门（tooltip、软盘保存+不关+emit+磁盘对齐），GREEN at RED 3 门
（勾保存并关闭、非法 JSON 阻断且无 emit、勾 tooltip 不变）。
首轮 RED 出现一条测试侧失败：`save_config` 会给磁盘补 `config_version`，
`applied` 快照与磁盘不能直接全等；改为子集比对后重跑，干净 RED `2 failed, 3 passed`。
GREEN：`5 passed`；连同两个迁移门、`test_save_button_wiring.py`：`36 passed`。

反证（临时改生产行、跑门、按字节还原，还原后 sha256 `244d6c25…d720` 一致）：
- 软盘改回 `_accept` → 新契约门失败；
- 勾不 `accept()` → 勾门失败；
- 只破坏 `validate` 没让「非法 JSON」门失败——实测该门由更早的
  `_apply_pending_json_edits()` 短路守护；同时禁用两处早退后该门才具名失败，
  已记录「一个输出多条早退路径」的教训；
- 改勾 tooltip → tooltip 门失败；临时标记 grep 命中 0。

## 全量验证（项目自身 runner，分两段）

- 段一（46 个文件）：`8 failed, 451 passed, 136 subtests`
- 段二（47 个文件）：`1 failed, 679 passed, 47 subtests`
- **合计**：`9 failed, 1130 passed, 183 subtests`；基线 `9 failed, 1125 passed, 183 subtests`
  → failed 不变、passed +5（本票五门）。9 条失败逐条与基线同名，无新增回归。
- 冻结文件 sha256 前后一致；真实配置 `~/.config/clip-llm02/settings.json`
  sha256 前后一致：`d501f498…637`（测试用临时 config home，未碰真实配置），未打印密钥。
- 未 commit、未 push、未做 deb。
