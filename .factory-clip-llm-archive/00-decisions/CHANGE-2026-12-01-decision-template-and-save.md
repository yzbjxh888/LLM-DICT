# CHANGE：决策模型模板增删失效 / 设置页确定与保存按钮失效

状态：已确认并实施（用户 2026-12-01 选择「不提供复现，直接按错误提示不够显眼改，并补测试」）
日期：2026-12-01
仓库：/home/zhang/Vault/Code/clip-llm0.2-dev-workbuddy（clip-llm，main @ 6a2db33，0.2.47）

## 一、用户原文（症状）

- 目标：「`/home/zhang/Vault/Code/clip-llm0.2-dev-workbuddy` 这个仓库，你可以用 gitnexus 看一下」
- 症状一：「决策模型的模板增删失效，相关链条失效」
- 具体操作：拦截页的 JSON 文本框里改类别，点「保存并派生模板」
- 症状二：「设置页面右下角确定键失效，保存配置按钮失效」
- 具体表现：「点了完全没反应、窗口也不关」

## 二、已核实证据（全部为实测，不是推断）

1. 部署与源码一致：`diff -rq /opt/clipllm02/src/clipllm02 <repo>/src/clipllm02` 排除 `__pycache__` 后无差异；运行进程 PID 45870，`/opt/clipllm02/.venv/bin/python -m clipllm02.studio`，08:31:37 由 gnome-shell 启动；日志 `build 2026-11-29-render-polished · 平台 xcb`。
2. 自检 `clipllm02-doctor`：Python 3.14.4、PySide6 6.12.0、导入与依赖均 ok；剪贴板命令 wl-paste/xclip 在。
3. 真实配置 `~/.config/clip-llm02/settings.json`（182261 B，08:35 修改）：`decision_model_categories` 10 项、`routes` 12、`route_prompts` 12、`intents` 41；类别→路由/模板无缺失；`validate(Settings(d))` 返回 **0 错误**；快捷键 10 项无重复；`short_classifier_source = decision_model`。
4. 测试基线（仓库 .venv，`pytest -q`）：**920 passed / 9 failed / 177 subtests passed**，9 个失败全部是文档与基线记录类（`test_baseline.py` 7 个、`test_decision_fallback_and_label_v22.py` 1 个、`test_decision_model_instructions.py` 1 个、`test_unified_config.py` 1 个，合计条目以实际输出为准），与保存/派生功能无关；`test_save_button_wiring.py`、`test_route_template_sync.py` 全绿。
5. **真实配置副本 + 离屏 Qt 的 UI 探针**（XDG_CONFIG_HOME 指向临时目录，未动真实配置）：
   - 新增类别 + 点「确定」→ accepted=True、写盘，类别/路由/模板 10→12/12→13/12→13；
   - 删除「英语单词」+ 点「确定」→ accepted=True、写盘，12/12/12；
   - 点「应用」→ 写入成功、对话框保持打开（符合设计）；
   - 逐个删除全部 10 个类别，全部 accepted=True；新增普通类别、改 `_instructions` 均成功；
   - 唯一被拒绝的编辑是「判别描述为空」：小按钮与「确定」都拒绝，且 `status_hint` 显示 `⚠ 类别 '…' 的判别描述必须是非空字符串`。
6. 设置窗口运行路径：`app.py:1188 open_settings` → `input_bridge.py:65 request_settings` → 独立子进程 `python -m clipllm02.studio.input_host --mode settings`；`input_host.py:102-118`：非模态 `dialog.show()` + 局部 `QEventLoop`，`dialog.finished.connect(loop.quit)`，Accepted 才回传配置。
7. 与「按钮没反应」直接相关的代码门：
   - `settings_dialog.py:393-396`：`buttons.accepted → _accept`；`apply_button.clicked → _apply`。
   - `settings_dialog.py:2260-2288`：`_apply()` 在热键冲突 / `_apply_pending_json_edits()` 失败 / `validate()` 报错时 **return False**，不写盘、不 accept；三处都会写 `status_hint`。
   - `settings_dialog.py:2290-2292`：`_accept()` 仅在 `_apply()` 成功时 `accept()`。
   - `settings_dialog.py:1112-1153`：`_apply_decision_model_json()` 解析/结构校验失败时 return False 并写 `status_hint`。
   - `settings_dialog.py:1159-1172`：只有 `_decision_model_json_user_edited` 为真时才应用 JSON 编辑（textChanged 置 dirty，小按钮成功后清 dirty）。
   - `settings_skin.py:460-471`：`StatusLabel.setText` 按 `⚠` 前缀切红并发出 `textChanged`；`settings_dialog.py:351-353` 连接 `setVisible(bool(text))`。
8. 进程状态：PID 45870 主线程 `poll_schedule_timeout`、7 线程、CPU 0.6%，事件循环正常，不是卡死。
9. 尝试用真实 X11 桌面 (`DISPLAY=:0`) 自动点击复现失败：`Authorization required, but no authorization protocol specified` / `qt.qpa.xcb: could not connect to display :0`；当前 shell 无显示授权，故**真实窗口的点击送达情况未验证**。
10. gitnexus 图查询不可用（MCP 与 CLI 均报）：`LadybugDB unavailable … Couldn't replay shadow pages under read-only mode. Please re-open the database with read-write mode`；索引目录 `.gitnexus/lbug.shadow` 时间 11-30 13:47。未据此下任何结论。

## 三、根因（2026-12-01 第二轮复现后定案）

**真因：底部「应用」按钮（勾）只写子进程磁盘，不触发子进程退出，主进程收不到配置。**

证据链：

- 设置子进程配置快照 `/tmp/clipllm02-input-mihlhxfk/cfg-{1,2,3}.json`（08:52:21 / 08:52:40 / 08:52:58）均含 11 类（含「代码」）；08:52:57 磁盘被写成 10 类，唯一差异就是「代码」类别被删，所有模板正文未变——说明用户的删除确实写盘了。
- 但 08:52:58 第三次打开设置时主进程仍传 11 类，证明前两次保存**没有回传到主进程**。`input_host.py:114-118` 只在 `dialog.finished` 退出后写 output，`InputBridge._finished` 只在 QProcess 结束时读；`dialog.applied` 信号没有任何消费者。所以点勾后磁盘改了、主进程内存没改。
- 主进程 11 类与磁盘 10 类不一致 → 每次重开设置又把「代码」注入窗口 → 用户看到「删了又回来 / 功能失效」。
- 图标语义放大了问题：`settings_dialog.py:59-85` 中 `save`=软盘、`apply`=勾；用户把勾当「确定」，点它不关窗，又点软盘才退出。勾的 tooltip 原为「应用设置」，与用户期望的「点了就保存生效」不符。

用户 12-01 明确要求：「主要是让功能生效，以及有交互反馈，譬如点击对号时，要成功保存内容。」据此把勾改成与软盘相同的完整保存路径。

早先候选 A（错误提示不显眼）已按用户选择做了加法式修复，但它不是这次失效的根因；候选 B（点击未送达）被截图与探针排除；候选 C 是结果而非独立根因。

## 四、待用户确认的决策点

1. 提供触发问题的具体编辑内容（改了哪个类别、改成什么文本），或设置窗口截图（含底部按钮与 ⚠ 提示区域）——可精确定位，推荐。
2. 若不提供复现，先按「错误提示不够显眼」做低风险改法：保留现有保存链，只把 `_apply()` 的失败提示改成用户不可能漏看的形式，再补回归测试。
3. 先重启应用再试一次，确认是否为旧进程持有旧配置导致。

## 五、验收结果（实测）

- 实施内容（加法式，保存链未改）：
  - `settings_dialog.py` 新增 `_flag_blocked()`：拦下时写入醒目错误条并 `raise_()/activateWindow()`；`_apply()` 三处失败分支、`_apply_decision_model_json()` 三处、`_apply_pending_json_edits()` 一处统一走该入口。
  - `settings_skin.py` 错误态 QSS：2px 边框、8/12 内边距、`TYPO_BODY_MD` 字号、粗体、`min-height:34px`。
  - 新增 `tests/test_save_blocked_visibility.py`（4 项）。
- 第二轮修复（针对真因）：`settings_dialog.py` 把底部「应用」按钮从 `self._apply` 改接 `self._accept`，tooltip 改为「保存设置并关闭」；勾与软盘现在都完整写盘、关闭窗口并让子进程正常退出回传配置。`tests/test_settings_skin.py` 的 tooltip 断言同步更新；`tests/test_save_blocked_visibility.py` 新增 `test_apply_button_saves_and_closes`。
- 最终测试：定向 `25 passed in 3.20s`；全量 `9 failed, 925 passed, 177 subtests passed in 63.56s`。9 个失败与基线完全相同（文档类），新增 5 项全绿，无回归。
- 提交前图分析：`detect_changes(scope=all)` → changed_count 9、affected 7、**risk high（聚合指标，因 `__init__` 内按钮连接与 `_accept` 一并被标记 touched；无 partial/truncated）**；逐符号 `impact` 均为 `risk: LOW`、`epistemic: exact`，并有 925 项测试覆盖。
- 当前状态：磁盘配置为 10 类（「代码」已按用户意愿删除，用户确认是有意删除）；运行中的主进程 PID 45870 仍持有 11 类旧配置，**必须部署后重启应用**才能真正同步。部署脚本：`scripts/deploy-visible-save-hint.sh`（需 sudo，自动备份三个文件）。

## 六、第三轮：决策模型类别增删链条修复（2026-12-01）

用户原话：「决策模型的JSON字段仍然存在，而且英语句子这个字段无法删除。之前确定的依赖链是增减决策模型字段，同步修改增删通用提示词模板，以及在查询方式中创建与通用提示词模板一致的查询方式。但现在这个链条失效了。」

- 实测根因：`settings.py:844-853` 的删除分支只认 `derived_template_source == "decision_model"`。出厂类别的路由带 `source_from_decision_model: True` 但不带旧标记，所以从 B 删掉出厂类别时，路由、模板、查询方式都不跟着删；若强删路由，指向它的 `code.*` 等查询方式会变成悬空引用，被 `validate` 拦住而保存失败。新增类别的四环实测正常，问题只在删除侧。
- 修复：`sync_decision_model_templates` 删除分支同时认 `derived_template_source` 与 `source_from_decision_model`；删除受约束路由与模板，并删除所有 `primary_route`/`id` 指向该类别的查询方式，同时清理其它查询方式里的 `followup_route` 与 `includes[].route_id` 悬空引用。
- **与旧决策的冲突（按最新指令执行）**：v11 票据 27 的旧契约是「出厂路由无旧标记，删类别不得误删」，旧测试 `test_delete_category_never_removes_untagged_factory_route` 编码了它；0.2.47 固化出厂状态后这些路由已带 `source_from_decision_model`，测试注释已过期。按用户本次明确要求，已把该测试拆成两条：受 B 约束的出厂路由随类别删除；真正无标记的路由仍受保护。
- **用户可见后果**：删除「代码」这类出厂类别，现在会连带删掉它的模板和 `code.legacy / code.rewrite / code.complexity / code.comments / code.tests / code.security` 六条出厂查询方式；「图片识别」不在 B 中，不受影响。
- 测试：新增 `tests/test_decision_category_delete_chain.py`（4 项）；全量 `9 failed, 930 passed, 177 subtests passed in 65.10s`，9 个失败与基线完全相同，无回归。
- 数据备份：修复前配置已备份到 `/home/zhang/.hermes/cache/scratch/clip-config-backup-20261201-090925.json`（sha256 前缀 ea264b17944ca056e7c0）。
- 图分析：`detect_changes(scope=all)` → changed_count 16、affected 12、risk high（聚合），无 partial/truncated；`impact(sync_decision_model_templates)` 为 LOW/exact。
- 部署脚本已加入 `src/clipllm02/settings.py`，覆盖本次三处源码改动。
