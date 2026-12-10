# OPEN ISSUES — clip-llm02

## 2026-12-01 类别卡/字段卡（9 票）— 已验证，待人工试 UI

**核实状态（2026-12-01，default profile 独立复跑，非采信执行方报告）**

- 全量 pytest 亲跑：`9 failed, 1053 passed, 177 subtests passed in 114.70s`，与执行方报告逐字一致。
- 9 项失败全部同名、与基线相同，均为改动前遗留的旧队列制品缺失，无新增失败。
- 票据 01–09 的 `Status` 全为 `done`；每张票的 RED→GREEN 证据段实际存在且指向具名测试文件。
- 静态核对：git HEAD `6a2db33…` 未变；6 个冻结文件（settings.py / prompts.py / json_render.py / app.py / pyproject.toml / __init__.py）哈希与基线逐个相同；真实配置 sha256 `b01389b0…eb1` 未变；build_deb.sh 未碰。
- 代码抽查：`cards.py` 具备类别增改删 + 字段增改删排序纯函数与本地闸门；`factory_field_library()` 实测返回 **54** 条（不是 `FIELD_LABELS` 的 270 项）；恢复出厂确认框 `_confirm_factory_reset` 复用既有 `_reset_to_baseline`；旧测试 `test_settings_skin` 仅加了「点确认」一步，原断言保留。
- 端到端 probe（真实配置副本 + 临时 XDG_CONFIG_HOME，未写真实配置）：新增类别→加字段→删字段→删类别→写盘→重载，删除保持、同级类别完好；`fields` 与 `sections` 同序同集合；真实配置哈希 probe 前后一致。

**尚未覆盖的边界（必须由张哥人工试 UI）**

- 上述绿灯/离屏 probe 覆盖数据层、信号层与纯函数，**不覆盖**用户真实启动路径：`input_host --mode settings` 的非模态 `show()` + 本地 QEventLoop，以及真实 X11 桌面上的点击与父进程配置回传。
- 需要人工确认的具体点（按契约六态）：①类别卡「＋新增/编辑/删除」的⚠与二次确认框；②字段库 54 条列表与筛选、自建字段；③字段卡上移/下移后结果页标题顺序；④恢复出厂确认框的取消零改动 / 确认后 10 类与凭据保留。
- 当前无运行中的 `clipllm02.studio` 进程（ps 无命中），人工试 UI 需先启动应用。

**回退**：`bash /home/zhang/.hermes/cache/scratch/clip-cards-rollback-20261201/rollback.sh`（语法已校验；恢复 17 文件并重跑全量测试）。

## 2026-12-01 变更（待实现）：软盘只保存不关窗（票 20）+ 当前配置固化新基线（票 21）

- 用户两条问题：①底部保存设置点击应不关窗或与确定一致；②读取当前设置页作为初始设置、恢复初始回到当下状态、不含 apikey/base_url。
- clarify 确认：票20 软盘＝只保存不关窗、勾＝保存并关闭；票21 新出厂 9 类（无「代码」）、只脱敏 api_key/base_url/api_url、max_tokens 保留。
- 证据（按钮接线 + 基线差异盘点）：`.factory/00-decisions/CHANGE-2026-12-01-buttons-and-baseline-freeze.md`；交接 `.factory/HANDOFF-buttons-and-baseline-freeze.md`；票据 `.factory/04-tickets/20-save-button-no-close.md`、`.factory/04-tickets/21-freeze-current-baseline.md`（ready-for-agent）。
- 冻结前备份：`~/.hermes/skills/.curator_backups/clip-baseline-freeze-20261201/`（spec 原件+源码+配置）。基线 `9 failed, 1125 passed, 183 subtests`。
- **两处高危**：票20 的 `applied.emit` 主进程回传（否则「保存没生效」）；票21 的凭据脱敏扫描（spec/tar/deb 三处 0 命中）+ 门禁迁移（9 类、提示词长度带）。
- 状态：未实现，未 commit/push/deb。

## 2026-12-01 变更：图片 OCR 显示名体现公式（票 23）— 已实现并核实

- 用户发现复制图片后初判菜单第一位叫「提取图片中的文字」，看不出能识别公式。根因调查（非 bug）：第一位一直是 image.ocr 没变过（实测 suggested_intent/default_intent 都是它）；老版 v0.2.6 有独立 image.formula/math.legacy（公式识别），v0.2.45 起公式并进 image.ocr、label 改叫「提取图片中的文字」，但 prompt 一直写着 LaTeX 公式识别。
- clarify 确认：label 改成「提取文字与公式（LaTeX）」，不改功能/prompt/排序。
- 证据 `.factory/00-decisions/CHANGE-2026-12-01-ocr-label.md`；交接 `.factory/HANDOFF-ocr-label.md`；票据 `.factory/04-tickets/23-ocr-label.md`（Status: done，8/8 勾选）。
- 备份：`~/.hermes/skills/.curator_backups/clip-label-fix-20261201-190255/`。基线 `9 failed, 1143 passed, 183 subtests`。
- **独立核实（default profile 亲跑）**：票据 done/8-8；三处（spec 两 + 真实配置）旧文案 0、新文案各 1；image.ocr 非 label 字段逐键全同、真实配置只有 intents 一个顶层键变化；凭据 5 字段哈希全不变；菜单实测第一位 image.ocr、label 新文案、prompt 仍含 LaTeX；spec 凭据 0 命中；冻结 6 + 判据 3 文件哈希本票前后全同；全量两段 8+1 failed / 438+710 passed / 130+53 subtests = **9 failed/1148 passed/183 subtests**，与报告逐字一致，9 失败同名。
- 报告提到的「票22→23 之间真实配置被外部会话刷新（sha 42c6d30d→9867f0e3）」属实，应为测试恢复初始设置留下；本票后 sha 517da199…（改 label）。凭据始终不变。
- **边界**：本次校准以本票前备份为基准；未 commit/push/deb（HEAD 6a2db33，版本 0.2.56 的已打包包不含本票 label 改动）。

## 2026-12-01 变更（待实现）：图片 OCR 显示名体现公式（票 23）

- 用户发现复制图片后初判菜单第一位叫「提取图片中的文字」，看不出能识别公式，担心恢复出厂后别人不理解。
- **根因调查（非 bug）**：第一位一直是 image.ocr 没变过（实测 suggested_intent/default_intent 都是 image.ocr）。变的是 label——老版 v0.2.6 有独立 image.formula/math.legacy（公式识别），v0.2.45 起公式合并进 image.ocr、label 改叫「提取图片中的文字」，但 prompt 一直写着 LaTeX 公式识别，功能在、名字误导。
- clarify 确认：把 image.ocr 的 label 改成「提取文字与公式（LaTeX）」，不改功能、不改 prompt、不改菜单排序。
- 证据 `.factory/00-decisions/CHANGE-2026-12-01-ocr-label.md`；交接 `.factory/HANDOFF-ocr-label.md`；票据 `.factory/04-tickets/23-ocr-label.md`（ready-for-agent）。
- 备份：`~/.hermes/skills/.curator_backups/clip-label-fix-20261201-190255/`。基线 `9 failed, 1143 passed, 183 subtests`。
- 改动范围：spec 两处（builtin_intents/builtin_settings）+ 真实配置一处的 label 字段；字节级替换保 round-trip。状态：未实现。

## 2026-12-01 变更：恢复「代码」类别（票 22）— 已实现并核实

- 用户发现「>80 字符代码块以前走本地分类器立刻弹窗，现在走通用解析」。根因：`classify.py:190` code_block 放行要求 `category=="代码"`，票21 删了代码类别 → 本地放行永远不通过（实测同一段代码：无代码类 category=通用解析/kind=None/硬拦截；有代码类 category=代码/kind=code_block/放行）。这是票21 披露不足的连锁后果。
- clarify 确认：恢复「代码」类别到出厂（10类），出厂 + 当前真实配置都恢复。
- 证据 `.factory/00-decisions/CHANGE-2026-12-01-restore-code-category.md`；交接 `.factory/HANDOFF-restore-code-category.md`；票据 `.factory/04-tickets/22-restore-code-category.md`（Status: done，10/10 勾选）。
- 备份：`~/.hermes/skills/.curator_backups/clip-restore-code-cat-20261201/`（源码 280 项 + 配置）；10 类原件在 clip-baseline-freeze-20261201。
- **独立核实（default profile 亲跑）**：票据 done/10-10；判据三文件（classify/policy/features）+ 冻结六文件哈希全不变（纯配置数据改动）；spec 10 类含代码/11 路由/41 意图/6 code.*/墓碑空；**真实配置独立核验**：相对本票前备份只有 4 个顶层键变化（类别/路由/意图/墓碑），6 个凭据字段哈希全不变，其它逐键一致；端到端探针代码块+LaTeX 均 kind=code_block/latex_formula、本地放行 True、硬拦截 False（行为恢复）；spec 凭据 0 命中、字段全空；全量两段 8+1 failed / 438+705 passed / 130+53 subtests = **9 failed/1143 passed/183 subtests**，与报告逐字一致，9 失败同名。
- 探针两次小错均为脚本自身问题（tar 条目名 `./settings.json` 猜错、首轮 import 猜错字段），修正后通过，非实现缺陷。
- **边界**：离屏探针不覆盖真实 X11 点击；未 commit/push/deb（HEAD 6a2db33，版本 0.2.55）。

## 2026-12-01 变更（待实现）：恢复「代码」类别（票 22，撤销票21部分固化）

- 用户发现「>80 字符代码块以前走本地分类器立刻弹窗，现在走通用解析」。查明根因：`classify.py:190` 的 code_block 放行要求 `category=="代码"`，票21 删了代码类别（9类+墓碑）→ 本地放行永远不通过。实测同一段代码：无代码类时 category=通用解析/kind=None/硬拦截；恢复代码类后 category=代码/kind=code_block/本地放行。
- **这是票21 披露不足的连锁后果**：当时只说了「代码类文本落通用解析兜底」，漏了「中段本地放行代码/公式分支一起没了」。`features.py`/`policy.py`/`classify.py` 判据代码哈希未变，纯配置数据问题。
- clarify 确认：恢复「代码」类别到出厂（10类），出厂 + 当前真实配置都恢复（改完立刻生效，不用等重装）。
- 证据 `.factory/00-decisions/CHANGE-2026-12-01-restore-code-category.md`；交接 `.factory/HANDOFF-restore-code-category.md`；票据 `.factory/04-tickets/22-restore-code-category.md`（ready-for-agent）。
- 备份：`~/.hermes/skills/.curator_backups/clip-restore-code-cat-20261201/`（源码 280 项 + 配置）；10 类原件 `~/.hermes/skills/.curator_backups/clip-baseline-freeze-20261201/builtin_settings.json.before`。基线 `9 failed, 1136 passed, 183 subtests`。
- 风险点：真实配置改动必须凭据哈希不变、其它数据不变；票21 门禁迁移要回退但保断言；classifier 三开关保持票21值（不影响中段）。状态：未实现，未 commit/push/deb。

## 2026-12-01 变更：当前配置固化为新出厂基线（票 21）+ 软盘按钮（票 20）— 已实现并核实

- 用户两条：①底部保存设置应不关窗或功能同确定；②读取当前设置为初始设置，恢复初始回到当下状态但不含 apikey/base_url。clarify：票20 软盘＝只保存不关窗、勾＝保存并关；票21 新出厂 9 类（无「代码」）、只脱敏 api_key/base_url/api_url、max_tokens 保留。
- 证据 `.factory/00-decisions/CHANGE-2026-12-01-buttons-and-baseline-freeze.md`；交接 `.factory/HANDOFF-buttons-and-baseline-freeze.md`；票据 20/21 均 Status done。
- 冻结前备份：`~/.hermes/skills/.curator_backups/clip-baseline-freeze-20261201/`（spec 原件 10 类 + 源码 + 真实配置）。
- **独立核实（default profile 亲跑）**：两票 done；6 冻结文件哈希相同，`settings_dialog.py` 仅确认文案变化（10类→9类），真实配置 sha `d501f498…637` 未变；四 spec 计数 9 类/10 路由/墓碑`['代码']`/35 意图/12 规则/7 provider，classifier 三开关 = decision_model/True/False；**独立凭据扫描**：spec 四文件 0 命中、spec 内 6 凭据字段全空、模拟打包源码 tar 解压后 0 命中；全量两段 8+1 failed / 438+698 passed / 130+53 subtests = **9 failed/1136 passed/183 subtests**（与报告逐字一致，9 失败同名）；端到端恢复探针（污染→点恢复→确认框OK）提示词回到冻结值、9 类、4 凭据全保留、真实配置未改写。
- 探针三次小错均为脚本自身问题（传 dict 而非 Settings、QDialogButtonBox.Ok 枚举用错、首轮扫描把拦截规则名误当凭据），修正后通过，非实现缺陷。
- **必须披露的语义变化**：①新出厂无「代码」类别/路由及 6 条 code.* 意图，代码类文本落通用解析兜底；②新出厂 short_classifier_source=decision_model、decision_model_enabled=True、local_classifier_enabled=False——全新安装/恢复初始后短文本初判依赖环境变量模型密钥（固化当前配置必然结果，要回退需另开票）；③出厂带 removed_decision_categories=['代码'] 墓碑。
- **边界**：未构建 deb（用户要求），dist 旧包不含新 spec、不能作凭据扫描证据；离屏探针不覆盖真实 X11 点击。
- 状态：未 commit、未 push、未做 deb（HEAD 6a2db33，版本 0.2.55）。

## 2026-12-01 变更：清除规则设置残留 + 通用解析空白占位（票 19）— 已实现并核实

- 用户两张截图：「底部规则设置有残留内容。通用解析那个区域可以设置为空行。」clarify 确认：①底部整块「规则设置」标题+开关+旧容器从界面移除；②通用解析提示清空文字但保留一行高度。
- 证据 `.factory/00-decisions/CHANGE-2026-12-01-rule-residue-cleanup.md`；交接 `.factory/HANDOFF-rule-residue-cleanup.md`；票据 `.factory/04-tickets/19-rule-residue-cleanup.md`（Status: done，10/10 勾选）。
- 改动前备份：`~/.hermes/skills/.curator_backups/clip-rule-residue-20261201/`。
- **独立核实（default profile 亲跑，非采信报告）**：票据 done/10-10；6 冻结文件相对备份哈希逐一相同，仅 `settings_dialog.py` 变（83986af4→224b866c）；代码抽查几何刷新 `_refresh_hidden_compat_geometry()`(428) 在 show/resize 调用、旧字段隐藏(2476)、`category_disabled_hint` 透明+minHeight24(2316-2317)、兜底文案仍留(2311)供门识别；离屏探针确认「规则设置」两处标题全 hidden、旧容器 hidden、四个孤立标签全 hidden、开关随父标题隐藏、提示文字透明占位保留一行高、兜底文案门依赖仍在。
- **全量（分两段）**：8+1 failed / 448+677 passed / 130+53 subtests = **9 failed / 1125 passed / 183 subtests**，与报告逐字一致；9 项失败全同名（基线既有），无新增回归。分段点与我与执行方不同（文件列表因新增测试变化），总数一致。
- 探针一处口径问题：开关自身 `isHidden()=False` 但其 parent 标题 `isHidden()=True`，Qt 子控件随父不可见——实际界面已隐藏，非实现缺陷。
- **边界**：离屏探针不覆盖真实 X11 点击与 `input_host` 启动路径；需人工试 UI 确认残留消失。
- 状态：未 commit、未 push、未做新 deb（HEAD 6a2db33，版本 0.2.55，0.2.55 旧包不含票 10–19 改动）。

## 2026-12-01 变更：规则编辑改成卡片就地编辑（票 18，修正票 17）— 已实现并核实

- 用户看票 17 截图后澄清「一致」指决策模型类别编辑（点卡编辑→卡片下方就地弹出→取消/确定），票 17 理解偏了；clarify 确认完整照搬。
- 证据 `.factory/00-decisions/CHANGE-2026-12-01-rule-inline-card-edit.md`；交接 `.factory/HANDOFF-rule-inline-card-edit.md`；票据 `.factory/04-tickets/18-rule-inline-card-edit.md`（Status: done，11/11 勾选）。
- 改动前备份：`~/.hermes/skills/.curator_backups/clip-rule-inline-card-20261201/`。
- **独立核实（default profile 亲跑，非采信执行方报告）**：票据 done/11-11；6 个冻结文件相对备份哈希逐一相同，仅 `settings_dialog.py` 变（68bc27be→83986af4）；代码抽查新面板 QFrame#policyRuleCardEditor(2337-2371)、取消/确定按钮(`_cancel_policy_card_edit` 只收起不写 / `_confirm_policy_card_edit` 复用 `_flush_policy_rule` 写回)、旧字段即时写在 2440 行 disconnect、面板按需 insertWidget(2525) 保持「卡片数=规则数」门；离屏 UI 探针一次通过（面板默认隐藏、点卡编辑插到布局第1位不在末尾、改字段不写、取消只收起不写、确定才写），真实配置哈希未变。
- 全量（分两段，单次在 ~87% 会被 SIGTERM）：part1 `8 failed/448 passed/130 subtests` + part2 `1 failed/670 passed/53 subtests` = **9 failed/1118 passed/183 subtests**，与报告逐字一致，9 项失败全部同名（基线既有）。
- **边界**：离屏探针不覆盖真实 X11 点击；需人工试 UI。
- 状态：未 commit、未 push、未做新 deb（HEAD 6a2db33，版本 0.2.55，0.2.55 旧包不含票 10–18 改动）。

## 2026-12-01 变更：拦截规则表单就地展开（票 17）— 已实现并核实

- 用户问「拦截规则下标签的弹出方式能与决策模型配置标签一致吗？与背景形成整体、不是单独卡片、在标签下弹出而非底部」。clarify 确认照搬决策模型（标题固定+同行开关+标题下就地展开、去卡片感），另确认直接出票现在做。
- 证据 `.factory/00-decisions/CHANGE-2026-12-01-rule-editor-inline.md`；交接 `.factory/HANDOFF-rule-editor-inline.md`；票据 `.factory/04-tickets/17-rule-editor-inline.md`（Status: done，10/10 勾选）。
- 改动前备份：`~/.hermes/skills/.curator_backups/clip-rule-editor-20261201/`。
- **独立核实（default profile 亲跑，非采信执行方报告）**：票据 done/10-10；6 个冻结文件相对备份哈希逐一相同，仅 `settings_dialog.py` 变（b468ee99→68bc27be）；代码抽查标题固定(2354-2364)、同行开关、内部标题 `setVisible(False)`(2374)、`_toggle_rule_editor` 只切可见性、点卡编辑走 `toggle.setChecked(True)` 共用路径；离屏 UI 探针一次通过（标题固定/开关挂标题上/默认收起/点开显示/再点收起/内部标题隐藏）。
- **全量测试核实的曲折**：连续 4 次全量单次运行都在 ~87%（第 972 个测试附近，test_suggest_menu/studio_hardening 区）被 SIGTERM(143)，非资源问题（内存 4.5G 可用、负载 0.73、无并发 pytest、无测试发 kill 信号）——判定为运行时长命令时限。改**分两段跑**：part1 `8 failed/448 passed/130 subtests`，part2 `1 failed/660 passed/53 subtests`，合计 **9 failed/1108 passed/183 subtests**，与执行方报告逐字一致；9 项失败全部同名（基线既有），无新增回归。
- **边界**：离屏探针不覆盖真实 X11 点击与 `input_host` 启动路径；需人工试 UI。SIGTERM 是本地运行环境的长进程时限，非代码缺陷（分段跑完整通过）。
- 状态：未 commit、未 push、未做新 deb（HEAD 6a2db33，版本 0.2.55，0.2.55 旧包不含票 10–17 改动）。

## 2026-12-01 UI 反馈队列 5 条（票 12–16）— 全部实现并核实

- 用户一次一张图提 5 条、最后「汇总一下出票」；拍板一条一票（12–16 对应 001–005）、按编号串行。清单 `.factory/00-decisions/UI-FEEDBACK-QUEUE.md`，交接 `.factory/HANDOFF-ui-feedback-queue.md`，截图 4 张在 `.factory/05-reference/ui-feedback-queue/`。
- 12 提示词页贴顶；13 图片下拉移到模型与图片页；14 规则表单点编辑弹出；15 决策模型编辑面板就地展开；16 标题与开关同行。
- **独立核实（default profile 亲跑，非采信执行方报告）**：5 票全 done；全量 pytest `9 failed, 1100 passed, 183 subtests`（与报告逐字一致，failed 全为 9 项同名旧队列制品缺失）；6 个冻结文件相对批次前备份哈希逐一相同，仅 `settings_dialog.py` 变化（6ac3c748→b468ee99）；代码抽查 5 条关键符号均在（12 贴顶 stretch:1378；13 图片下拉:1927-1935；14 policyRuleEditor 默认隐藏:2382；15 insertWidget 就地:2031；16 title_row:2243）；离屏 UI 探针确认规则表单/决策编辑面板默认隐藏、图片下拉在模型页、标题与开关同行（开关 parent 为标题 QLabel）。
- 探针三次小误报均为核查脚本自身问题（mapTo 坐标混用 / parent 比错对象），修正后通过，非实现缺陷。
- **边界**：离屏探针不覆盖真实 X11 点击与 `input_host` 启动路径；需人工试 UI 确认 5 条视觉效果。
- 状态：未 commit、未 push、未做新 deb（HEAD 6a2db33，版本 0.2.55，0.2.55 旧包不含票 10–16 改动）。

## 2026-12-01 变更：模板属性区「选中后才显示」— 已实现并核实

- 用户第二张图（截图归档 `.factory/05-reference/ui-route-selection/before-route-attrs-always-visible.png`），问「这个区域是不是选中提示词模板后在显示比较合理」。原文证据（file+line+exact）与根因：`.factory/00-decisions/CHANGE-2026-12-01-route-attrs-show-on-select.md`。
- 根因：QComboBox 无占位项自动选中首条模板（`_rebuild_route_combo:1379-1406`），且 `_load_route_prompt:1503-1506` 空态只 return 不隐藏；这块其实**已经在下拉框下方**（1217→1234），是空态可见性问题。
- clarify 确认：去掉默认选中，没选中整块不显示，点选后才显示；「压缩布局」不在本轮（下一张图）。
- 交接 `.factory/HANDOFF-route-attrs-on-select.md`；票据 `.factory/04-tickets/11-route-attrs-on-select.md`（Status: done，10/10 勾选）。
- 改动前备份：`~/.hermes/skills/.curator_backups/clip-ui-feedback-20261201-b/`。
- **独立核实（default profile 亲跑，非采信执行方报告）**：全量 pytest `9 failed, 1074 passed, 183 subtests`（与报告逐字一致，failed 全为 9 项同名旧队列制品缺失）；6 个冻结文件相对改动前备份哈希逐一相同，仅 `settings_dialog.py` 变化（e01aac45→6ac3c748）；代码抽查占位项 `请选择模板`(1399)、容器 `routeAttributePanel`(1231)、空态只 `setVisible(bool(route_id))`、保存链接线仍在；RED/反证记录真实存在；离屏 UI 探针一次通过（默认「请选择模板」+属性区隐藏、固定头部常显、选中显示且内容正确、切回再隐藏、票据10折叠态保持、真实配置哈希未变）。
- **边界**：离屏探针覆盖数据/信号/可见性层，不覆盖真实 X11 点击与 `input_host` 启动路径；需人工试 UI。
- 状态：未 commit、未 push、未做新 deb（HEAD 6a2db33，版本 0.2.55，0.2.55 旧包不含票据10/11改动）。**等用户发下一张图。**

## 2026-12-01 变更：两个 JSON 框折叠 — 已实现并核实

- 用户给两张截图（显示名「物理学」的模板 JSON 框、决策模型配置 JSON 框），问能否隐藏；clarify 选定：**加「高级设置」折叠区，默认收起、点击展开，三字段入口零损失**。
- 依赖图与证据：`.factory/00-decisions/CHANGE-2026-12-01-advanced-settings-collapse.md`；截图归档 `.factory/05-reference/ui-collapse-json-boxes/`（两张 before 图，强制先 vision_analyze 再看代码）。
- 交接：`.factory/HANDOFF-json-collapse.md`；票据 `.factory/04-tickets/10-json-boxes-collapse.md`（Status: done，9/9 勾选）。
- 改动前备份：`~/.hermes/skills/.curator_backups/clip-json-collapse-20261201/`。
- **独立核实（2026-12-01，default profile 亲跑，非采信执行方报告）**：全量 pytest `9 failed, 1066 passed, 183 subtests`（与报告逐字一致，failed 全为 9 项同名旧队列制品缺失）；6 个冻结文件相对改动前备份哈希逐一相同，仅 `settings_dialog.py` 变化；两个 toggle 函数体只读 `setVisible` 与按钮文字，保存链两处接线仍在；RED/反证记录真实存在于测试文件；离屏 UI 探针（正确夹具）确认默认收起、点击展开、三字段入口可编辑、真实配置哈希未变。
- 探针三次误报均为核查脚本自身问题（传 dict 而非 Settings / `isVisible` 与 `isHidden` 混用 / 路由下拉未选中 / 检测表达式写反），修正后全部通过，非实现缺陷。
- **边界**：离屏探针覆盖数据/信号/可见性层，不覆盖真实 X11 桌面点击与 `input_host --mode settings` 启动路径；需人工试 UI 确认视觉效果。
- 状态：未 commit、未 push、未做新 deb（HEAD 6a2db33，版本仍 0.2.55，0.2.55 旧包不含本改动）。

## 2026-12-01 变更：拆开主路由与模板来源（票 24）— 已实现并核实

- 用户发现「查询方式选主路由连模板也复用」；实测 primary_route 身兼两职（菜单分组 policy/suggest + 提示词来源 prompts.py:236）。
- 决策过程：用户先选不兼容方案，我核实出 12 个无 prompt_override 意图会失去提示词来源 → 用户改回兼容方案。
- **独立核实（default profile 亲跑）**：票据 done/10 勾选；template_route 贯通 5 文件（models 3/settings 12/prompts 8/settings_dialog 4/studio-config 4 处）；0.2.59 两修复（json_render/cards）原样保留；新门+相关门 26 passed/2 subtests；**真实配置字节与开工前备份完全一致（sha a3a96006…），磁盘 template_route 键 0 个——运行时兜底生效，零回归**；全量 part1 8 failed/428 passed/132 subtests + part2 8 failed/739 passed/55 subtests，与报告逐字一致；冻结门 1 passed/8 subtests。
- **偏差属实**：part2 的 5 个 ocr_label_v23 失败是 `FileNotFoundError`——测试快照路径在 superpowers profile 的 scratch（`.../profiles/superpowers/cache/scratch/ocr-label-before.json`）被清理，非本票回归。
- 状态：未 commit/push/打包；备份 `~/.hermes/skills/.curator_backups/clip-ticket24-20261203-124841/`。

## 2026-12-03 变更（待实现）：拆开主路由与模板来源（票 24）

- 用户发现「查询方式选主路由连模板也复用」，要求主路由只管类别分组、模板独立可选。
- 实测：primary_route 身兼两职——①菜单分组(policy.py:49/suggest) ②提示词来源(prompts.py:236-250)；UI 标签原文「主路由（提示词来源）」。
- 决策过程：用户先选不兼容直接改→我核实出 12 个无 prompt_override 意图（code.legacy/zh.legacy/chem.legacy/math.legacy/general.explain 等）会失去提示词来源→用户改回**兼容方案**。
- 设计：新增 template_route 字段，老配置自动=primary_route（零回归），用户主动改模板下拉才分离；UI 拆两个下拉。
- 证据 `.factory/00-decisions/CHANGE-2026-12-03-split-primary-route.md`；交接 `.factory/HANDOFF-split-primary-route.md`；票据 `.factory/04-tickets/24-split-primary-route.md`（ready-for-agent）。
- 状态：未实现（交 superpowers TDD），未 commit/push/打包；注意叠加在 0.2.59 未提交修复之上。

## 2026-12-03 打包 0.2.59（两修复：追问截断 + 自建模板字段，未 commit/push）
- deb `dist/clipllm02_0.2.59_amd64.deb` sha256 `e1b6e51e51c3bacb46865d3aee85eb7816ba9ea7b2e752bb4c5580cf10357039`
- src `dist/clipllm02-2026-12-03-two-fixes-src.tar.gz` sha256 `e9b661709b3058a7457fcb9cf53c81cff113b7196e72714801597d58e33676c0`
- 备份 `~/.hermes/skills/.curator_backups/clip-rel059-20261203-121944/`（源码 295 项 + 配置）
- 含两修复：①追问自由文本被 `{}` 误判 JSON 导致截断（json_render.py）；②自建模板字段操作被 `_require_category` 挡住（cards.py）
- 全量 part1 8 failed/428 passed + part2 3 failed/725 passed（失败为外部配置漂移 v22/v23 门 + 1 长期基线，与修复无关）
- deb 校验：版本 0.2.59、两修复代码在包内、venv 导入 ok 0.2.59 PySide6 6.12.1、凭据扫描 deb/src 0 命中
- **注意**：0.2.59 未 commit/push；GitHub 上仍是 0.2.57；0.2.57/0.2.58 包不含自建模板字段修复

**2026-12-03 打包 0.2.58（追问截断修复，未 commit/push）**：
- deb `dist/clipllm02_0.2.58_amd64.deb` sha256 `ac611854ef83d37c5c11ebb38610f43c86496d999afc71309c8d2ecbe2a520ca`
- src `dist/clipllm02-2026-12-03-followup-truncation-fix-src.tar.gz` sha256 `580ca5c021baff109c0d9fcec7a851c607f260c5e88b1dbf2afe663e9f2ede80`
- 备份 `~/.hermes/skills/.curator_backups/clip-followup-fix-src-20261203-113932/`（源码 292 项 + 配置）
- 改动：json_render.py 空 dict 误判修复 + 3 门新测试 + 冻结哈希期望（pyproject/init/json_render）；全量 part1 8 failed/427 passed + part2 5 failed/720 passed（part2 多出的 4 failed 为外部会话改真实配置所致，意图 41→42、label 无 LaTeX、sha 679d178d…，与本次改动无关）
- deb 校验：版本 0.2.58、修复代码在包内、venv 导入 ok 0.2.58 PySide6 6.12.1、凭据扫描 deb/src 0 命中
- **注意**：0.2.58 未 commit/push，GitHub 上仍是 0.2.57；0.2.57 包不含此修复

**发布状态（2026-12-01 19:xx 更新）**：**已 commit 并 push 到 GitHub**。
- commit `f71172d`（54 文件，8370+/603-），push `origin/main` 6a2db33..f71172d，远端确认一致。
- Release `v0.2.57`：https://github.com/yzbjxh888/clip-llm/releases/tag/v0.2.57，资产 deb `5f331065…ce657d1` + src `da1d7970…f10e53`（含票23 label）。
- 版本 0.2.57；全量 9 failed/1148 passed/183 subtests（失败同名）；deb 校验版本/新 label/固件10类含代码/venv ok 0.2.57 PySide6 6.12.1、deb+src 凭据扫描 0 命中。
- 发布前备份 `~/.hermes/skills/.curator_backups/clip-prepush-20261201-193136/`（源码288项+配置+status/head）。
- `.gitignore` 新增排除 `.claude/`、`AGENTS.md`、`CLAUDE.md`（本票前已排除 `.factory/`）；发布仓库不含开发流程/agent 配置。
- bump 0.2.57 后 `test_json_boxes_collapse` 冻结哈希门更新 pyproject/init 两个期望值（票23 时已适配过 0.2.56），断言逻辑未动，回到 8+1 failed 基线。

**历史打包记录（0.2.56）**：
- deb `dist/clipllm02_0.2.56_amd64.deb` sha256 `3688d7c9cb1e6ddf5748df1c28e77fb18e2e7a71c1699e5597338ce049ff7251`
- src `dist/clipllm02-2026-12-01-all-ui-and-baseline-src.tar.gz` sha256 `a6dbb58513d088f8ecee6e07d6e247ebdee765519abe6547d22256c06c93e352`
- 打包前源码备份：`~/.hermes/skills/.curator_backups/clip-source-20261201-182401/`（源码 284 项 + 配置）
- 旧的 0.2.55 包（13:10）不含票 10–22，0.2.56 是当前唯一完整包。
- deb `dist/clipllm02_0.2.55_amd64.deb` sha256 `d352680f72eb71c19a68c383c5ff59e6cd553e2e1c368c441ca0b274aea97fd3`
- src `dist/clipllm02-2026-12-01-card-cards-src.tar.gz` sha256 `d42680d812b963345f58a047eff9b68b213bf46a7d07f43f395e3acc99763059`
- 改动前备份：`~/.hermes/skills/.curator_backups/clip-cards-done-20261201/`（源码+配置）；回退脚本仍可用

**dist 清理（用户拍板：只留里程碑、其余直接删）**：79→13 文件，1.6G→386M。保留 6 组里程碑各 deb+src（0.2.46/0.2.47/0.2.48/0.2.53/0.2.54/0.2.55，0.2.47 含两个 src）；删除 66 个非里程碑文件，删除前清单存档于 `~/.hermes/cache/scratch/dist-clean-manifest/before.txt`。
