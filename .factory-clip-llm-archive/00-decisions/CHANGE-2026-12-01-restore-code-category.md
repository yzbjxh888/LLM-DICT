# CHANGE：恢复「代码」类别，撤销票 21 的部分固化

状态：已按用户 clarify 确认
日期：2026-12-01
仓库：/home/zhang/Vault/Code/clip-llm0.2-dev-workbuddy

## 一、用户诉求与根因（原文）

> 为什么本地路由的代码块也没了？
> 以前大于80字符的内容会走本地分类器，如果是代码块或latex会立刻弹窗，而不走决策模型，现在查询走的是通用解析。

clarify 确认：**恢复「代码」类别到出厂（回到 10 类），且出厂 + 当前真实配置都恢复**，代码分流立刻生效。

## 二、原文证据（file + line + exact content）

分流判据 `src/clipllm02/classify.py:179-194`：
```
179| def content_kind_of(classification) -> str | None:
182|     cn_paragraph=category=="中文段落"；code_block=category=="代码"
183|     且 reason∈{code_block,multiline_code_symbol}；latex_formula=category=="LaTeX 公式"
190|     if category == "代码" and reason in {"code_block", "multiline_code_symbol"}:
191|         return "code_block"
194|     return None
```
中段放行 `src/clipllm02/policy.py:66-68`：`allowlist = content_kind_allowlist()`（`("cn_paragraph","code_block","latex_formula")`），`allowed = tier=="mid_80_2000" and kind in allowlist`。

**实测铁证**（同一段 155 字符代码）：
| 配置 | 本地分类 | kind | 中段 |
|---|---|---|---|
| 当前（票21 固化，无代码类） | category=通用解析, reason=code_block | None | 本地放行=False，硬拦截 |
| 恢复代码类后 | category=代码, reason=code_block | code_block | 本地放行=True，不拦截 |

`reason=code_block` 一直在（判据认出了代码），但 `category=="代码"` 因类别被删而永远不成立 → 本地快速放行失效 → 落通用解析。

**这是票 21「新出厂 9 类无代码」的连锁后果**，票 21 披露时只说了「代码类文本落通用解析兜底」，漏了「中段本地放行代码/公式分支也一起没了」。

`features.py` / `policy.py` / `classify.py` 冻结前后哈希均未变——判据代码没被改，是配置数据少了类别。

## 三、决定

1. **出厂 spec 恢复 10 类**：从冻结前原件 `~/.hermes/skills/.curator_backups/clip-baseline-freeze-20261201/builtin_settings.json.before` 取回「代码」类别、`代码` 路由、`removed_decision_categories` 恢复为空/None；`builtin_intents.json` 取回 6 条 `code.*` 意图（35→41）。
2. **当前真实配置同步恢复**：加回「代码」类别（描述「代码片段或程序代码」）、`代码` 路由（从原件）、6 条 code.* 意图、清 `removed_decision_categories` 里的「代码」；**不动凭据、不动其它类别/路由/意图**（实测当前无其它自建类别，恢复干净）。
3. 票 21 的门禁迁移部分回退：类别数 9→10、路由 10→11、意图 35→41、墓碑、提示词长度带等期望值改回；保留断言、票内记录原因。
4. **classifier 三开关保持票 21 固化值**（short_classifier_source=decision_model、decision_model_enabled=True、local_classifier_enabled=False）——它们管的是短段≤80，不影响中段本地放行；中段放行由 `route_mid_text` 无条件走本地分类器。
5. 披露：这是撤销票 21 的一部分（用户明确选择），新出厂恢复 10 类含「代码」；其余票 21 固化内容（提示词、阈值、开关等）保留。

## 四、验证标准

1. 出厂 spec：10 类含「代码」、11 路由、41 意图、墓碑无「代码」；凭据仍全空、扫描 0 命中。
2. 真实配置：10 类含代码、11 路由、41 意图、墓碑清空；凭据字段哈希前后一致（不打印值）；其它用户数据不变。
3. 端到端：155 字符代码块 → `category=代码, reason=code_block, kind=code_block`，中段本地放行=True、硬拦截=False；LaTeX 同理。
4. 全量 pytest 基线不退化（票 21 的 9 failed/1136 passed，门禁改回 10 类后应回到相当计数），失败项同名。
5. 冻结 6 文件哈希不变；本票只改 spec 与 settings_dialog 无关的测试期望。
6. 未 commit、未 push、未做 deb。

## 五、备份

- 本票前：`~/.hermes/skills/.curator_backups/clip-restore-code-cat-20261201/`（源码 280 项 + 配置）
- 冻结前 10 类原件：`~/.hermes/skills/.curator_backups/clip-baseline-freeze-20261201/builtin_settings.json.before`
- 9 票基线：`bash ~/.hermes/cache/scratch/clip-cards-rollback-20261201/rollback.sh`
