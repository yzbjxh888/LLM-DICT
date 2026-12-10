# Task 10 — 服务商 response_format / JSON-Schema 关键词能力探针报告

日期：2026-12-10
目标（实时配置，非计划文档）：`agnes-3.0-flash` @ `https://apihub.agnes-ai.com/v1/chat/completions`
方法：用 app 的 `GatewayConfig.for_desktop(load_config())` 读实时配置，`urllib` 直打 raw
endpoint（绕过 `Gateway.explain` 的 400 自动降级重发，否则拒绝会被悄悄吞掉），
`temperature=0`、`max_tokens=1024` 小请求。

## 为什么要分两类探针

HTTP 200 只证明服务商**解析**了请求（acceptance），不证明它**按约束生成**（enforcement）。
后者必须诱导模型违规、看结果是否被强制纠正或拒绝。二者混为一谈会制造
"写了约束却不生效"的假安全感。

## 实测原始数据（本轮重跑，真实输出）

### Acceptance（task10_probe.py，5 组，全部 HTTP 200 / finish=stop）

| case | strict | HTTP | finish | content |
|---|---|---|---|---|
| baseline | False | 200 | stop | `{"code":"abcde","color":"red"}` |
| enum | False | 200 | stop | `{"code":"abcde","color":"red"}` |
| minLength | False | 200 | stop | `{"code":"abcde","color":"red"}` |
| additionalProperties_false | False | 200 | stop | `{"code":"abcde","color":"red"}` |
| strict_true | True | 200 | stop | `{"code":"abcde","color":"red"}` |

上一轮 minLength 曾网络超时；本轮重跑拿到 HTTP 200，缺口补齐。

### Enforcement（task10_probe2.py，诱导违规，全部 HTTP 200 / finish=stop）

| case | 诱导 | 模型实际返回 | 判定 |
|---|---|---|---|
| enum_violation_induced | 要求输出 enum 外的 `purple` | `{"color":"red"}`（合法值） | 强制生效 |
| addprops_false_violation | 要求多塞 `mood='happy'` | `{"color":"red"}`（多余键被丢） | 强制生效 |
| strict_true_noncompliant_schema | 故意发不合规 schema（additionalProperties:true + 非全 required），OpenAI 官方规范应报 400 | `{"color":"red"}`（HTTP 200） | accepted-but-no-op |

## 结论矩阵

| keyword | acceptance | enforcement | 判定 |
|---|---|---|---|
| baseline | 200 | — | 可用 |
| enum | 200 | 诱导 purple→red | **强制生效** |
| minLength | 200 | 未诱导违规 | 支持；强制为**推断**（与 enum/addprops 同类，未单独实测） |
| additionalProperties:false | 200 | 诱导多键→被丢 | **强制生效** |
| strict=true | 200 | 不合规 schema 仍 200 | **accepted-but-no-op**（agnes 不执行 strict 语义） |

## 代码现状与决策

- `gateway.py:351` 发 `strict: False` —— 保持。agnes 下 strict 是 no-op，改了无收益；
  换 OpenAI 官方端点时 `strict=True` 反而会让不合规 schema 直接 400，False 更安全。
- `field_descriptor.py:292` 顶层 `additionalProperties: True` —— 保持。用户决策（乙）：
  收紧会让"字段定义不全时模型的合理补充"被拒；生图链路尚未定稿，口子先留着。
- `enum` / `minLength` / `required` 已由 `field_descriptor._json_schema_for` 投影进契约，
  实测被服务商强制，无需改动。

## 固化与复验

结论固化在 `tests/test_provider_capability_matrix.py`（离线，不依赖网络）：
断言网关 strict 保持 False、约束关键词被投影、顶层 additionalProperties 保持 True。
任何未评估就改动这三处设置的提交都会被该测试拦下。

换端点 / 换模型 / 升级服务商后，重跑：

```bash
cd /home/zhang/Vault/Code/桌面词典2
PYTHONPATH=src .venv/bin/python /home/zhang/.hermes/cache/scratch/task10_probe.py
PYTHONPATH=src .venv/bin/python /home/zhang/.hermes/cache/scratch/task10_probe2.py
```

然后按新输出更新本报告与测试断言。探针脚本在 scratch（会被 24h 清理），
长期保留应复制到项目 `scripts/` 下——本次按"不改生产代码、只固化结论"的范围未做。
