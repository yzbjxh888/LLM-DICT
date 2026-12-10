# CHANGE：出厂类别「代码」删除后复活（deep_merge 回灌）

状态：已确认并实施（用户 2026-12-01 选择「当前会话直接 TDD 修复」）
日期：2026-12-01
仓库：/home/zhang/Vault/Code/clip-llm0.2-dev-workbuddy（clip-llm，0.2.47）

## 一、用户原文（本轮）

> 决策模型的代码条目仍然无法删除，而且新增英语句子的条目可以增加且删除，对古汉语的新增与删除也能成功，似乎只有代码这个字段出现了相关问题，而且好像删除代码字段时提示词模板会消失，但查询视角的标签不会消失，他们似乎形成了某种双向保护的关系。

## 二、实测证据

1. 当前磁盘配置 `~/.config/clip-llm02/settings.json`（09:17 后又被改成 119507 B）：类别 11 项，含「代码」与用户新增的「古汉语」。09:17 时曾为 9 项、无「代码」——**删掉后又被写回来了**。
2. 差异化的复现事实：用户新增的「英语句子」「古汉语」能增能删；只有出厂类别「代码」删不掉。
3. `settings.py:158-165`：
   ```python
   def deep_merge(base, override):
       out = copy.deepcopy(base)
       for key, value in (override or {}).items():
           if isinstance(value, dict) and isinstance(out.get(key), dict):
               out[key] = deep_merge(out[key], value)   # 递归合并 dict
           else:
               out[key] = copy.deepcopy(value)
       return out
   ```
4. `settings.py:304-311`：`load_settings()` 以 `base = load_defaults().as_dict()`（出厂配置，含「代码」）为底，执行 `deep_merge(base, override)`。
5. 实测 `deep_merge(出厂, {'decision_model_categories': {'古汉语': '测试'}, 'routes': {}})`：base 10 类 → merged 11 类，`代码 in merged == True`。
6. 实测把当前无「代码」的配置分别喂给 `load_settings()` 与 `studio.config.load_config()`：两者都把「代码」补回。
7. 现有墓碑只有 `removed_intents`（`config.py:244-254` 与 `settings.py` 的相应处理）；`decision_model_categories` / `routes` **没有墓碑**。
8. 用户观察到的「模板消失但查询标签不消失」同源：模板的删除在当次会话内存生效，但出厂的 `code.*` 查询方式与类别本身在下次加载时被回灌。

## 三、根因

**出厂类别的删除缺少墓碑机制。** `deep_merge` 对字典是递归合并，用户配置里「不存在某类别」无法表达「删除该类别」，于是每次加载配置时出厂类别（及其路由、模板、查询方式）都被补回。用户新增类别不在出厂配置里，所以能真正删除——这解释了「只有代码特殊」。

之前几轮修复（删除分支认两种标记、Apply 回传主进程）解决的是「删除动作当下是否正确联动」，但都没有阻止**加载时的回灌**，因此用户仍看到字段复活。

## 四、修复方案（建议）

沿用项目已有的 `removed_intents` 模式，新增类别级墓碑：

1. 配置新增 `removed_decision_categories: list[str]`（默认空）。
2. `apply_decision_model_json()` 删除类别时，把被删的类别 id 记入墓碑（重新新增同名类别时从墓碑移除）。
3. `load_settings()` 在 `deep_merge` 之后按墓碑移除：`decision_model_categories[rid]`、`routes[rid]`、`route_prompts[rid]`，以及 `primary_route`/`id` 指向该 rid 的查询方式（并清理 `includes[].route_id` 与 `followup_route` 悬空引用）。
4. 兼容旧配置：缺该键时按空列表处理；不改写已有用户字段。
5. 回归测试（red-green）：
   - RED：删除出厂类别后 `load_settings()` 仍含该类别 → 断言失败；
   - GREEN：墓碑生效后类别/路由/模板/查询方式都不复活；
   - 用户新增类别增删不受影响；同名新增能清除墓碑；无悬空引用且 `validate()` 为 0 错误。

## 五、实施与验收（已实测）

- RED：`tests/test_removed_decision_categories_tombstone.py` 先写，`2 failed, 1 passed`——墓碑未写入、同名新增不清除墓碑，问题复现。
- GREEN：`settings.py` 新增 `_apply_category_tombstones()`；`load_settings()` 在 `deep_merge` 之后调用；`apply_decision_model_json()` 写入/清除 `removed_decision_categories`。`3 passed in 0.08s`。
- 风险控制：`impact(load_settings)` 为 **CRITICAL**（14 个上游调用者、11 条执行流），已事前警告；墓碑为空时 helper 原样返回，对既有配置零行为变化；全量 933 项测试覆盖。
- 全量：`9 failed, 933 passed, 177 subtests passed in 64.10s`，9 个失败与基线完全相同（文档类），无回归。
- 图分析：`detect_changes(scope=all)` → changed 27、affected 26、risk critical（聚合），无 partial/truncated。
- 备份：动手前配置为 `/home/zhang/.hermes/cache/scratch/clip-config-backup-20261201-092905.json`；更早一份为 `clip-config-backup-20261201-090925.json`。
- 部署脚本 `scripts/deploy-visible-save-hint.sh` 已包含 `src/clipllm02/settings.py`，覆盖本次改动。
- **用户操作提示**：当前磁盘里「代码」已再次出现（11 类）。墓碑是在「删除类别」时写入的，所以部署重启后需要在界面里**重新删一次「代码」并保存**，之后它才不会复活。
