# 09: 恢复出厂 — 全量覆盖二次确认

**What to build:** 用户点「恢复出厂」，弹确认框列明「将清除全部自定义类别与字段，回到出厂 10 类；模型密钥与接口地址保留」；取消零改动，确认后 `self.data` 整体替换为出厂 spec + 凭据回填，界面回到 10 类干净初始状态（用户已拍板：全量覆盖）。

**Blocked by:** 04, 08（均已 done）

**Status:** done

- [x] 恢复出厂弹二次确认，列出将丢失的自定义类别与字段数量
- [x] 取消→零改动；确认→类别回出厂 10 类，自定义类别/字段/墓碑全清
- [x] 密钥与接口地址保留（与改动前哈希一致，凭据字段值不打印）
- [x] 确认框打开时底层禁用，取消后恢复
- [x] 恢复后界面六态回到「默认」，无残留⚠

## 实现落点

- `src/clipllm02/studio/settings_dialog.py`：底部既有的 `settingsReset`（恢复初始
  设置）按钮改接 `_confirm_factory_reset`，复用票据 04 的同一套 `cardConfirm`：
  正文列明「将清除全部自定义类别与字段，回到出厂 10 类；模型密钥与接口地址
  保留」，并按出厂 spec 实测计算「自定义类别 N 个、自定义字段 M 个」。
- `_open_card_confirm` 的 host 泛化为可禁用多个卡片区；恢复出厂确认打开时
  同时禁用类别卡与字段卡，取消/确认后恢复，取消零改动。
- 确认后仍走既有 `_reset_to_baseline`（整体替换为出厂 spec + `_RESET_KEEP_CREDENTIALS`
  凭据回填），不改密钥/端点；补上类别卡/字段卡重建、编辑器与⚠清空，
  界面回到默认态。全局确定才写盘。
- 冻结文件与打包链未动。

## 一处旧测试适配（未放宽断言）

- `tests/test_settings_skin.py::test_reset_restores_saved_values` 原来点
  `settingsReset` 后立即断言恢复；新增二次确认后，在同一 patch 内补一步点击
  `cardConfirm` 的确认按钮，原有「字体恢复 14 / 状态条含已恢复」断言保持不变，
  并新增「确认框必须存在」断言。

## RED → GREEN 证据

- 闸门文件：`tests/test_factory_reset_confirm.py`，6 个用例（确认正文与数量、
  取消零改动与恢复、出厂回 10 类与墓碑清空、凭据哈希、界面默认态、写盘时机）。
- RED：`.venv/bin/python -m pytest -q --tb=line tests/test_factory_reset_confirm.py`
  → `6 failed / 0 passed`，统一具名失败 `factory reset has no second confirmation`。
- GREEN：本票闸门 + 两个旧恢复测试 + 皮肤测试 `29 passed in 4.37s`；
  连同票据 01–08 的卡片闸门一起 `76 passed in 11.41s`。
- 凭据闸门只比较 sha256（写入的测试值也是假值），不打印任何密钥/端点原文。
- 一处测试修正（非实现放宽）：恢复后路由下拉未选中任何路由是设置窗口的默认态，
  原字段卡断言先显式选中「中文词语」再计数。

## 全量验证

- 命令：`cd /home/zhang/Vault/Code/clip-llm0.2-dev-workbuddy && .venv/bin/python -m pytest -q 2>/dev/null`
- 起始（票据 08 后）：`9 failed, 1047 passed, 177 subtests`
- 完成（本票后）：`9 failed, 1053 passed, 177 subtests passed in 103.00s`
- 失败数持平 9，passed 增加 6（= 本票闸门数），无新增失败；9 项失败与交接基线
  同名同因：`test_baseline.py` 六项、`test_decision_fallback_and_label_v22.py` 一项、
  `test_decision_model_instructions.py` 一项、`test_unified_config.py` 一项。
- 冻结区核对：settings.py / prompts.py / json_render.py / app.py / pyproject.toml /
  `__init__.py` sha256 与 `baseline-values.txt` 逐个相同；真实用户配置 sha256 仍为
  `b01389b0…eb1`；`scripts/build_deb.sh` 无改动；HEAD 仍为 `6a2db33`。
- 未 commit、未 push、未制作 deb。
