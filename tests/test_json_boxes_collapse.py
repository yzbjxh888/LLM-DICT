"""Ticket 10 gates: two JSON boxes collapse into default-closed 高级设置 areas.

RED first: no collapse controls exist, so the structure/visual gates below fail
with a named "缺少折叠控件" assertion. Behavior guards (derive, save, dirty,
error and disabled paths) are green at RED by design: the ticket must NOT change
those chains. Every guard is counter-provable at close.

Offscreen Qt with one QApplication. Persistence gates write a real settings.json
under a temporary XDG_CONFIG_HOME and patch urlopen (no network).
"""
import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ["QT_QPA_PLATFORM"] = "offscreen"

from PySide6.QtWidgets import (  # noqa: E402
    QAbstractButton, QApplication, QDialogButtonBox, QLabel, QPushButton,
)
from clipllm02 import load_defaults  # noqa: E402
from clipllm02.field_descriptor import field_names  # noqa: E402
from clipllm02.studio import config as config_mod  # noqa: E402
from clipllm02.studio.settings_dialog import SettingsDialog  # noqa: E402
from tests._json_editor_v10 import editor_json, set_editor_prompt  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]

# Hand-derived from CHANGE-2026-12-01-advanced-settings-collapse.md / ticket 10.
DEFAULT_INSTRUCTIONS = "从候选类别中选择与输入最匹配的一个；无法确定时选 通用解析。"
CUSTOM_INSTRUCTIONS = "折叠票据专属指令：只按能否直接解释输入判类，其余一律选通用解析。"
CUSTOM_PROMPT = "折叠票据专属提示词：请用跨学科、多角度的方式解释输入。"
CUSTOM_QUERY_TYPE = "structured"
DERIVE_CATEGORY = "折叠票据专属类别"
DERIVE_DESCRIPTION = "折叠票据专属判别描述：按笔画数分层解释"
GENERAL_NOTE_V14 = (
    '决策模型配置：这一个框管两件事。\n'
    '① 第一行 "_instructions" 管"怎么判"：改引号里的文字就能改判别指令。\n'
    '② 其余每行 "类别名": "判别描述" 管"有哪些类"：新增一行＝新增一个类别（模板页自动生成同名派生模板，使用默认通用结构化模板，可再改）；删掉一行＝连带删掉那个模板；改判别描述＝只改变决策模型按什么判断，不改模板文案。含「通用解析」兜底，别删。\n'
    '删掉 "_instructions" 这一行或留空 → 保存后回退内置默认指令，不会写死进配置。\n'
    '写错 JSON 格式只会提示、不会保存。改完点「保存并派生模板」，再点右下角「确定」才真正存盘。'
)

# Captured pre-flight (before any edit). Frozen by handoff §4 / CHANGE §四.6.
# 票据24 同步：settings/prompts 期望值刷新；models/settings_dialog 原来未纳管，
# 本次按 handoff §4 一并纳入。0.2.59 的 json_render/pyproject/__init__ 期望值
# 原样保留（叠加在未提交修复之上，不覆盖）。断言逻辑不动。
# 技术债清理同步：app.py / settings_dialog.py 期望值按本轮改动刷新。
# 票 33：本字典收缩为纯主干组（锁死、永不刷新）；原 settings/prompts/
# settings_dialog 三项移入下方 CHANGE_LEDGER 按变更登记制守卫。断言逻辑不动。
# 票 35：app.py 经用户授权从主干组移入 CHANGE_LEDGER（ticket=35，before=
# ab1bbf06…ff70）；主干组余 4 个仍锁死等于基准、永不刷新。守卫函数体未动。
FROZEN_HASHES = {
    "src/clipllm02/models.py":
        "f0a839594a5334e9a418666466e318d48ae4a3ede870ee41114c2cb5dba42211",
    "src/clipllm02/studio/json_render.py":
        "3ba3790af1ae6f06b91780e44739acfec6179a984b8c60cf995c435a4cdce59e",
    "pyproject.toml":
        "bd7f55d3adfc6c123f31e8820c7ecc259b579da16c85b5e16bde3e45385cc196",
    "src/clipllm02/__init__.py":
        "5d34bdd9838a0efbe512ebe4498e28a8f79ccbe811065399e120966d7131e9b4",
}


# 票 33：设计内可变组的变更登记。每条含票号/ADR、理由、改前哈希、改后哈希。
# baseline 锚定票 32 前基准值（取自 桌面词典2-备份-2026-12-06-票32前.tar.gz 的
# FROZEN_HASHES）；后续条目改前哈希必须等于上一条改后哈希（账连续）。
# 守卫不再要求这些文件等于某个死值，只验账与当前文件一致。
CHANGE_LEDGER = {
    "src/clipllm02/prompts.py": {
        "baseline":
            "f1acfa7503c56464df2897c54f260f5b8fe23569ea0a99a68dc395d767c598cb",
        "changes": [{
            "ticket": "32",
            "reason": "通用 JSON 请求模板落地：字段从字符串数组改为字段描述对象，设置页字段卡必须继续可用",
            "before":
                "f1acfa7503c56464df2897c54f260f5b8fe23569ea0a99a68dc395d767c598cb",
            "after":
                "d5d9d2be4ee2bcbd430405338451775f43669e8a5cb0fe13e919a92329c08320",
        }, {
            "ticket": "47",
            "reason": (
                "自由模板单一事实源：freeform_prompt 的正文与字段改读 "
                "freeform_template 权威；compose_prompt 字段取权威字段，"
                "决策派生/自定义/生图共用同一份字段清单"
            ),
            "before":  # 票 47 改前（票 32 链尾）
                "d5d9d2be4ee2bcbd430405338451775f43669e8a5cb0fe13e919a92329c08320",
            "after":  # 票 47 改后实测（链尾；A5 字段分组微调后刷新）
                "a0d4941b50e6e128eadb7e72ae6e55fcac8cb1a7825ae5d97dad92c32043723c",
        }, {
            "ticket": "schema-unify",
            "reason": (
                "统一递归字段 schema：字段写作要求改由 field_descriptor."
                "field_guidance 递归产出，任意深度子字段都进提示词；"
                "撤销改动后哈希回到票 47 链尾已实测证明"
            ),
            "before":
                "a0d4941b50e6e128eadb7e72ae6e55fcac8cb1a7825ae5d97dad92c32043723c",
            "after":
                "07093f65af514e5d495a6a73220f9ce2db95d7a4b41e05493d732ae1d8ab6a42",
        }, {
            "ticket": "schema-api",
            "reason": (
                "ComposedPrompt 携带字段描述对象（带默认值，不改组装逻辑），"
                "供网关生成 response_format 并校验返回；全量测试通过后登记"
            ),
            "before":
                "07093f65af514e5d495a6a73220f9ce2db95d7a4b41e05493d732ae1d8ab6a42",
            "after":
                "80ba1b2e95e4727127dab5161b6e542b35c934a3005113aa90289d86a64ffed6",
        }, {
            "ticket": "48-task5",
            "reason": (
                "compose_prompt / freeform_prompt 改读 template_pack 有效模板，"
                "routes 字段投影退出权威链；新增 scope 参数。全量测试通过后登记"
            ),
            "before":
                "80ba1b2e95e4727127dab5161b6e542b35c934a3005113aa90289d86a64ffed6",
            "after":
                "e2659b1a06d24e23f212e59287255af96458561508486df1df635865a817c6e6",
        }, {
            "ticket": "48-task5-scope",
            "reason": (
                "freeform_prompt 接受 scope，生图第一段按 intent 取变体；"
                "避免子项写下的自由模板永远读不到。全量测试通过后登记"
            ),
            "before":
                "e2659b1a06d24e23f212e59287255af96458561508486df1df635865a817c6e6",
            "after":
                "3fe79cbe29cd4dd2ddf3cc8645d3cd42c59c716144037039ef3645a986496eb8",
        }, {
            "ticket": "scope-align",
            "reason": (
                "自定义查询方式按 template_route 作用域读字段：UI 在模板页"
                "按 route id 写字段，compose_prompt 和历史数据按 intent.id 写，"
                "两者不一致会永远读到通用八字段。resolve 支持候选作用域列表，"
                "compose_prompt 同时查 template_route 与 intent.id，前者优先"
            ),
            "before":
                "3fe79cbe29cd4dd2ddf3cc8645d3cd42c59c716144037039ef3645a986496eb8",
            "after":
                "90bc2f53e1ba91ee604ba8881add726ce0f29d60f4348ea583cc8f7bbff508b1",
        }, {
            "ticket": "latex-contract",
            "reason": (
                "全局输出契约新增公式 LaTeX 规则：要求模型把公式/积分/根号/"
                "上下标/希腊字母一律用 LaTeX 命令表示，禁止 Unicode 近似；"
                "让第一轮通用模板（含图片自定义）返回可渲染 LaTeX"
            ),
            "before":
                "90bc2f53e1ba91ee604ba8881add726ce0f29d60f4348ea583cc8f7bbff508b1",
            "after":
                "dd76508293cb16590f76bb8afb040c2e9b4bac2a19271b4fc5471aba14e2754e",
        }, {
            "ticket": "latex-contract-slim",
            "reason": (
                "精简全局 LaTeX 契约：强约束四条压成两句（反斜杠 JSON 合法转义"
                "+ 公式用 LaTeX 不用 Unicode），删掉三条冗余自检——A/B/C 实测"
                "冗余句把推理链撑长导致变慢/空返回，精简后仍出 LaTeX 且速度恢复"
            ),
            "before":
                "dd76508293cb16590f76bb8afb040c2e9b4bac2a19271b4fc5471aba14e2754e",
            "after":
                "af717a02c4742adc625d3bcde141b3a6c1c271fd11064f537288e3b7257eb1d7",
        }],
    },
    "src/clipllm02/studio/settings_dialog.py": {
        "baseline":
            "a439b877bde8d8bf4075cca99463268cda34db26ad45fd37e12aa400ae2e28f2",
        "changes": [{
            "ticket": "32",
            "reason": "通用 JSON 请求模板落地：字段从字符串数组改为字段描述对象，设置页字段卡必须继续可用",
            "before":
                "a439b877bde8d8bf4075cca99463268cda34db26ad45fd37e12aa400ae2e28f2",
            "after":
                "060366538a6413481af51b095b5b804d17f6e8986eaa74448c26f25fe45cc61c",
        }, {
            "ticket": "35",
            "reason": (
                "决策模型 Key 改为设置页可填可保存，留空回退 AGNES_API_KEY；"
                "反转票据 08 只读守卫"
            ),
            "before":
                "060366538a6413481af51b095b5b804d17f6e8986eaa74448c26f25fe45cc61c",
            "after":  # 票 35 改后实测
                "b6ba09732dfe2773f45c31ce6ae76bf25529dd27c7f4ead93b66a63b5d38d739",
        }, {
            "ticket": "cleanup-20261211",
            "reason": (
                "技术债清理：识别后下拉删除「自动判断文本类别后继续」选项，"
                "只保留「直接呈现/指定模板」两项；删除对应的 auto 提示文案"
            ),
            "before":  # 票 35 链尾
                "b6ba09732dfe2773f45c31ce6ae76bf25529dd27c7f4ead93b66a63b5d38d739",
            "after":  # 实测
                "34d44bb0da7156474b6405caf74625ad618ac2d47df46ce59c62fe865af8169c",
        }],
    },
    "src/clipllm02/settings.py": {
        "baseline":
            "86efc3d5a96c88bed5bf429b04d329cdf5990932bbccce68e0fb5abed6e45b4d",
        "changes": [{
            "ticket": "32",
            "reason": "通用 JSON 请求模板落地：字段从字符串数组改为字段描述对象，设置页字段卡必须继续可用",
            "before":
                "86efc3d5a96c88bed5bf429b04d329cdf5990932bbccce68e0fb5abed6e45b4d",
            "after":
                "564cc3948c17144581d9a5aa4070fc6ea536d0a10780fa1581f1a70e72dd3824",
        }, {
            "ticket": "47",
            "reason": (
                "自由模板单一事实源：新增 default_freeform_template 权威对象与 "
                "migrate_freeform_template 一次性迁移；决策派生路由不再复制 "
                "第二套 fields/prompt，只写路由元数据"
            ),
            "before":  # 票 47 改前（票 32 链尾）
                "564cc3948c17144581d9a5aa4070fc6ea536d0a10780fa1581f1a70e72dd3824",
            "after":  # 票 47 改后实测（链尾；派生不注入字段后刷新）
                "a9f030b381169347ec4556320adcfb109b955a42c72339ead7a02b5e7c081d9c",
        }, {
            "ticket": "schema-unify",
            "reason": (
                "统一递归字段 schema：apply_route_template_json 保存入口按"
                "权威 FieldDescriptor 递归校验 children/$ref，深层非法结构"
                "在保存时拦截；撤销改动后哈希回到票 47 链尾已实测证明"
            ),
            "before":
                "a9f030b381169347ec4556320adcfb109b955a42c72339ead7a02b5e7c081d9c",
            "after":
                "20085855f9ef0ffcea68dca78613a110558ff521e756b238a560f62a9f14c481",
        }, {
            "ticket": "48",
            "reason": (
                "Task 3 自由模板背景化：default_freeform_template 从三字段升级为"
                " builtin 并集母模板（58 字段完整描述符）+ variants/default_fields；"
                "migrate_freeform_template 老字段并入背景、同名不覆盖、幂等"
            ),
            "before":
                "20085855f9ef0ffcea68dca78613a110558ff521e756b238a560f62a9f14c481",
            "after":
                "121947ba752149b77c7210c35f66d1bd7c771042398f497ccf53c70b7841b900",
        }, {
            "ticket": "48-batch-draft",
            "reason": (
                "决策模型 JSON 批量路径挂钩模板草稿生成：apply_decision_model_json "
                "接受可选 draft_generator，默认 None 保持 40+ 既有调用方行为；"
                "只给真正新增的类别生成，失败只进瞬态报告不阻塞整批"
                "（已由 48-reuse-only 撤销：大模型生成分支整体删除）"
            ),
            "before":
                "121947ba752149b77c7210c35f66d1bd7c771042398f497ccf53c70b7841b900",
            "after":
                "731ed2b8a799dded32ba8b49c44d896042e51fa50a4f7a830ea71cad81c3a810",
        }, {
            "ticket": "48-reuse-only",
            "reason": (
                "唯一模板生成机制 = 复用背景：删除 template_generation.py 与"
                "大模型生成分支；新增类别只建空路由元数据，正文/字段/写作要求"
                "由 template_pack 从背景解析；add_item 不再整份复制通用解析"
            ),
            "before":
                "731ed2b8a799dded32ba8b49c44d896042e51fa50a4f7a830ea71cad81c3a810",
            "after":
                "6b6176005a9fcb173dbd29f3eea13f965f1d0c695af8036c6982beb2e2fbf2d1",
        }, {
            "ticket": "48-builtin-variants",
            "reason": (
                "出厂类别字段投影迁进 variants：新增 migrate_builtin_route_variants "
                "并在 load_defaults/load_settings 调用，修复提示词正文（公式 8 字段）"
                "与输出契约（通用八字段）打架导致的组装失效；幂等且不覆盖用户变体"
            ),
            "before":
                "6b6176005a9fcb173dbd29f3eea13f965f1d0c695af8036c6982beb2e2fbf2d1",
            "after":
                "b5ec8fa1595b3844f102c88bed84e8c86e704d2b68baad8f645167d70516ad93",
        }, {
            "ticket": "followup-two-option",
            "reason": (
                "识别后/查询后下拉收敛两项：auto 自动判类废弃，image.ocr 出厂"
                "默认指定 LaTeX 公式模板；迁移把残留 auto 转成 LaTeX 模板，"
                "校验不再放行 auto"
            ),
            "before":
                "b5ec8fa1595b3844f102c88bed84e8c86e704d2b68baad8f645167d70516ad93",
            "after":  # 两项改造改后实测（链尾）
                "3e83382c9143b86f4962aececec6830aff93dbb66e300053bffa14d0869bc8aa",
        }],
    },
    "src/clipllm02/studio/app.py": {
        "baseline":
            "ab1bbf063e01ead9ace115873098b2f22fc5d908e53499c7a5618e4b3c75ff70",
        "changes": [{
            "ticket": "35",
            "reason": "真机入口接线：StudioApp 创建 WebShell 并转发剪贴板事件到 HTML 页面",
            "before":
                "ab1bbf063e01ead9ace115873098b2f22fc5d908e53499c7a5618e4b3c75ff70",
            "after":  # 票 35 改后实测
                "f0d60dce605644579211d087677caaf9fe74a9047a7d6b8c1e639cc1aa6c2bb4",
        }, {
            "ticket": "36",
            "reason": (
                "单界面显示与 WebShell Esc 分层：只显示 HTML 壳，"
                "原生窗口隐藏、复用既有 dismiss 状态机"
            ),
            "before":
                "f0d60dce605644579211d087677caaf9fe74a9047a7d6b8c1e639cc1aa6c2bb4",
            "after":  # 票 36 改后实测，复跑后如有再改按实测刷新
                "6ffd8cb16b11ef46fcf6df8dbd667e8a315144f3b4c5a2042551b9ec93494407",
        }, {
            "ticket": "37",
            "reason": (
                "设置页三入口改道 HTML 设置页、Esc 越过 QWebEngineView 焦点、"
                "模型请求线程化并回主线程更新 UI"
            ),
            "before":
                "6ffd8cb16b11ef46fcf6df8dbd667e8a315144f3b4c5a2042551b9ec93494407",
            "after":  # 票 37 改后实测
                "5f1e6670774ee0ef43bdd9d65330e354dd7415a04df5938ae438a10f9ff53a07",
        }, {
            "ticket": "38",
            "reason": (
                "初判页顶栏三图标接既有入口：放大镜->on_query_submitted、"
                "地球->on_search、加号->on_new_tab；不新增后端"
            ),
            "before":
                "5f1e6670774ee0ef43bdd9d65330e354dd7415a04df5938ae438a10f9ff53a07",
            "after":  # 票 38 改后实测
                "45a3d8d5ed87ddd29b140655aa3566014e23b239f6e3fc194026d7484f6772c1",
        }, {
            "ticket": "40",
            "reason": (
                "交互卡顿与弹窗治理：WebShell 贴鼠标定位、抑制 GNOME 就绪通知、"
                "握手队列接线；设置页 HTML 控件回填与固定出图模板结果页内渲染"
            ),
            "before":
                "45a3d8d5ed87ddd29b140655aa3566014e23b239f6e3fc194026d7484f6772c1",
            "after":  # 本次修复解包崩溃后实测（链尾）
                "3ca06455830d17fac6f73df87317fa0a9f8ee22c5cba3393a1412d062ddb967b",
        }, {
            "ticket": "43",
            "reason": (
                "初判页弹出置顶：WebShell 接 _NET_WM_STATE_ABOVE 短暂置顶、"
                "400ms 自动解除；图片查询延长置顶改打 WebShell"
            ),
            "before":
                "3ca06455830d17fac6f73df87317fa0a9f8ee22c5cba3393a1412d062ddb967b",
            "after":  # 票 43 改后实测
                "9d19eedd2072177460de92de7274a64f0ba2467f09033fd663584f1f0043a085",
        }, {
            "ticket": "44",
            "reason": (
                "结果页 Esc / 窗口隐藏返回初判：改走 chain._back_to_detect "
                "重喂决策后的类别/选项/原文，裸 set_page 只加载静态骨架"
            ),
            "before":
                "9d19eedd2072177460de92de7274a64f0ba2467f09033fd663584f1f0043a085",
            "after":  # 票 44 改后实测
                "21ec0a438434cc50f2c48d6ffd6d3f74a01ba10f946a54f182b0b6cb2092ecc8",
        }, {
            "ticket": "46",
            "reason": (
                "设置页开着时剪贴板事件不打断设置（A 方案）；HTML 请求路径"
                "接回 preflight 硬拦截；保存设置后重建网关使模型配置生效"
            ),
            "before":
                "21ec0a438434cc50f2c48d6ffd6d3f74a01ba10f946a54f182b0b6cb2092ecc8",
            "after":  # 票 46 改后实测（链尾）
                "7105d7abc593d660d7cd6c1f2e57670eee052c8a01d6b7dbb129289c217a35a2",
        }, {
            "ticket": "schema-api",
            "reason": (
                "真入口把 ComposedPrompt 的字段描述投影成 JSON Schema，"
                "传给网关做 response_format 与返回校验；追问/覆盖 system 不套契约"
            ),
            "before":
                "7105d7abc593d660d7cd6c1f2e57670eee052c8a01d6b7dbb129289c217a35a2",
            "after":
                "2111c3103131140cb21aef37c2c04461c73340fd8bcd7f205b6c3c5f8653ebeb",
        }, {
            "ticket": "A4",
            "reason": (
                "可见多标签栏：加号改走 WebChain 新会话（可见对照），"
                "app 只注入路由上下文 provider，不再单独接加号信号避免双触发"
            ),
            "before":
                "2111c3103131140cb21aef37c2c04461c73340fd8bcd7f205b6c3c5f8653ebeb",
            "after":  # A4 改后实测
                "455245d84325fa7a9e6b6106142eb4383e391bd95fad5eb6b5a88207078c1733",
        }, {
            "ticket": "A6",
            "reason": (
                "多标签三修：Ctrl+W 关当前会话键同步注入 WebShell"
                "（此前只绑原生隐藏窗口，按了无效）"
            ),
            "before":
                "455245d84325fa7a9e6b6106142eb4383e391bd95fad5eb6b5a88207078c1733",
            "after":  # A6 改后实测
                "eb193404c9e23305a79f97dd714814fcd1957eb2e5b5c4a536546ff2c41f7b44",
        }, {
            "ticket": "hard-block-web",
            "reason": (
                "硬拦截/去重生效：process_text 返回 None（网址/密钥/超长/重复内容"
                "被拦）时不再喂 HTML 初判页，与原生路径的完全静默对齐；"
                "票 35 把结果喂给 WebShell 时漏了这道守卫，导致被拦内容照样弹初判"
            ),
            "before":
                "eb193404c9e23305a79f97dd714814fcd1957eb2e5b5c4a536546ff2c41f7b44",
            "after":  # 改后实测
                "9fde3d7b9038244c51b8dccebdaf87374137f55063ec8fc4915cbd0db99ada8e",
        }, {
            "ticket": "S0",
            "reason": (
                "旧 QT 剥离地基：视觉回载的 generation/envelope 票据校验抽到 "
                "legacy_ports.vision_ticket_allowed 纯函数（零 Qt 依赖），"
                "app.py 改为调用；closed-tab 判断属 UI 层仍留在原处"
            ),
            "before":
                "9fde3d7b9038244c51b8dccebdaf87374137f55063ec8fc4915cbd0db99ada8e",
            "after":  # S0 改后实测
                "3713da8e1853cf25b72a30dbf1afe9052e35d0d18cb93aec90af11b8e0477c0e",
        }, {
            "ticket": "S1",
            "reason": (
                "旧 QT 剥离第一刀：原生设置子进程链退役——删除 open_settings/"
                "request_settings/settings_ready 与 input_host 的 settings 模式；"
                "F3/托盘/tab 三入口与设置事务守卫改认 HTML 设置页新契约"
            ),
            "before":
                "3713da8e1853cf25b72a30dbf1afe9052e35d0d18cb93aec90af11b8e0477c0e",
            "after":  # S1 改后实测
                "1e66b8dfe34719dd24aed31379b992bdc8c1309ee72d123f0e38671ce3a74b5c",
        }, {
            "ticket": "nav-search-requery",
            "reason": (
                "顶栏放大镜/回车=一次新查询：on_query_submitted 在 process_text 成功后"
                "补 feed_clipboard 把初判页喂回 WebShell（与复制路径同构），"
                "否则界面停在结果页看似无反应；硬拦截/None 不喂"
            ),
            "before":
                "1e66b8dfe34719dd24aed31379b992bdc8c1309ee72d123f0e38671ce3a74b5c",
            "after":  # 改后实测
                "29b07b267a95ff179586cd47ab2938019eaf1e5ce618c23f97da271a7dd9dd6d",
        }, {
            "ticket": "followup-two-option",
            "reason": (
                "原生图片识别回载路径同步两项规格：老载荷兼容默认从 auto 改为"
                "指定 LaTeX 公式模板；force_route 去掉 auto 特判，直接钉具体模板"
            ),
            "before":
                "29b07b267a95ff179586cd47ab2938019eaf1e5ce618c23f97da271a7dd9dd6d",
            "after":  # 两项改造改后实测（链尾）
                "8aef79a40b4c3b97b070ceea5c8db492767a7e450170e860aa060298f7c233d0",
        }, {
            "ticket": "settings-reload-on-save",
            "reason": (
                "Web 设置页保存后就地重算判定：chain 两条保存路径统一回调 "
                "StudioApp.reload_settings（原 settings_saved 事件无人消费），"
                "删/加决策类别当场生效，无需退出软件重启"
            ),
            "before":
                "8aef79a40b4c3b97b070ceea5c8db492767a7e450170e860aa060298f7c233d0",
            "after":  # 改后实测（链尾）
                "c6c33f9ecf67ec235c8556e3da37384f96cce7a367c499cf8ab02ceadf2ee7d2",
        }, {
            "ticket": "cleanup-20261211",
            "reason": (
                "技术债清理：apply_env_model_fallback 不再读 AGNES 环境变量，"
                "主模型留空就留空（本地预览），只认设置页手填值"
            ),
            "before":
                "c6c33f9ecf67ec235c8556e3da37384f96cce7a367c499cf8ab02ceadf2ee7d2",
            "after":  # 实测链尾
                "d129dc12e0e342bda1b083e438026a2487f3ef44f299ea06a32c2cf39074afe4",
        }],
    },
}


def setUpModule():
    global _APP
    _APP = QApplication.instance() or QApplication([])


def _need(dlg, attr):
    """Named RED instead of an opaque AttributeError when a control is absent."""
    widget = getattr(dlg, attr, None)
    if widget is None:
        raise AssertionError(f"缺少折叠控件 {attr}（票据10 高级设置）")
    return widget


def _policy_widgets(dlg):
    page = dlg.policy_tab.widget()
    layout = page.layout()
    return [layout.itemAt(i).widget() for i in range(layout.count())
            if layout.itemAt(i).widget() is not None]


def _note_widget(dlg):
    return next((w for w in _policy_widgets(dlg)
                 if isinstance(w, QLabel) and w.text() == GENERAL_NOTE_V14), None)


def _select_first_route(dlg):
    """The combo starts with no selection; drive the real widget to select one."""
    rid = None
    for i in range(dlg.route_combo.count()):
        candidate = dlg.route_combo.itemData(i)
        if candidate:
            rid = candidate
            break
    if rid is None:
        raise AssertionError("夹具必须能在下拉里找到一条真实路由")
    # 票 32 兼容口径：JSON 编辑区的 sections 排序（settings.route_template_json）
    # 仍按老字符串字段读取；这些门测的是折叠/编辑/落盘 UI 链，字段形态由票 32
    # 的专门门验证，这里把夹具读成兼容字符串数组，保持 UI 断言逐字不变。
    pack = dlg.data["routes"].get(rid) or {}
    if pack.get("fields"):
        pack["fields"] = list(field_names(pack["fields"]))
    idx = dlg.route_combo.findData(rid)
    dlg.route_combo.setCurrentIndex(idx)
    if dlg.route_combo.currentData() != rid:
        raise AssertionError("夹具未能选中路由")
    return rid


def _flat(dlg):
    return json.loads(dlg.decision_model_json_edit.toPlainText())


def _set_flat(dlg, pack):
    dlg.decision_model_json_edit.setPlainText(
        json.dumps(pack, ensure_ascii=False, indent=2))


def _pack(dlg, *, instructions=DEFAULT_INSTRUCTIONS, add=None, drop=()):
    pack = {"_instructions": instructions}
    for key, value in (dlg.data.get("decision_model_categories") or {}).items():
        if key not in drop:
            pack[key] = value
    if add:
        pack.update(add)
    return pack


class TestAdvancedSectionStructure(unittest.TestCase):
    """RED gates: real collapse controls, default collapsed, anchors intact."""

    def setUp(self):
        self.dlg = SettingsDialog(load_defaults())

    def tearDown(self):
        self.dlg.close()

    def test_toggles_are_real_widgets_in_the_right_pages(self):
        pt = _need(self.dlg, "policy_advanced_toggle")
        rt = _need(self.dlg, "route_advanced_toggle")
        self.assertIsInstance(pt, QAbstractButton)
        self.assertIsInstance(rt, QAbstractButton)
        self.assertIn("高级设置", pt.text())
        self.assertIn("高级设置", rt.text())
        page = self.dlg.policy_tab.widget()
        rpage = self.dlg.prompts_tab.widget()
        self.assertEqual(len(page.findChildren(QAbstractButton,
                                               "policyAdvancedToggle")), 1,
                         "拦截页必须恰有一个高级设置开关且已进布局")
        self.assertEqual(len(rpage.findChildren(QAbstractButton,
                                                "routeAdvancedToggle")), 1,
                         "模板页必须恰有一个高级设置开关且已进布局")

    def test_default_is_collapsed_and_content_is_hidden(self):
        pt = _need(self.dlg, "policy_advanced_toggle")
        rt = _need(self.dlg, "route_advanced_toggle")
        self.assertFalse(pt.isChecked(), "决策页高级设置默认必须收起")
        self.assertFalse(rt.isChecked(), "模板页高级设置默认必须收起")
        note = _note_widget(self.dlg)
        self.assertIsNotNone(note, "拦截页缺少 v14 逐字说明")
        for name, widget in (("说明文字", note),
                             ("JSON 框", self.dlg.decision_model_json_edit),
                             ("派生按钮", self.dlg.decision_model_json_apply)):
            self.assertTrue(widget.isHidden(), f"默认收起时{name}必须隐藏")
        self.assertTrue(self.dlg.route_prompt.isHidden(),
                        "默认收起时模板 JSON 框必须隐藏")

    def test_anchors_stay_visible_while_content_is_collapsed(self):
        _need(self.dlg, "policy_advanced_toggle")
        _need(self.dlg, "route_advanced_toggle")
        widgets = _policy_widgets(self.dlg)
        self.assertTrue(widgets, "拦截页顶层布局为空")
        title = widgets[0]
        self.assertEqual(title.text(), "决策模型配置")
        self.assertFalse(title.isHidden(), "『决策模型配置』标题必须常显")
        self.assertFalse(self.dlg.category_cards.isHidden(), "类别卡必须常显")
        self.assertFalse(self.dlg.route_label_edit.isHidden(), "显示名必须常显")
        self.assertFalse(self.dlg.field_cards.isHidden(), "字段卡必须常显")

    def test_click_expands_then_collapses_both_sections(self):
        pt = _need(self.dlg, "policy_advanced_toggle")
        rt = _need(self.dlg, "route_advanced_toggle")
        pt_text, rt_text = pt.text(), rt.text()
        pt.click()
        rt.click()
        self.assertTrue(pt.isChecked())
        self.assertTrue(rt.isChecked())
        self.assertFalse(self.dlg.decision_model_json_edit.isHidden(),
                         "点击后决策 JSON 框必须展开")
        self.assertFalse(self.dlg.route_prompt.isHidden(),
                         "点击后模板 JSON 框必须展开")
        self.assertNotEqual(pt.text(), pt_text, "展开态必须有可见的状态提示")
        self.assertNotEqual(rt.text(), rt_text, "展开态必须有可见的状态提示")
        pt.click()
        rt.click()
        self.assertTrue(self.dlg.decision_model_json_edit.isHidden())
        self.assertTrue(self.dlg.route_prompt.isHidden())
        self.assertEqual(pt.text(), pt_text)
        self.assertEqual(rt.text(), rt_text)

    def test_expanded_state_matches_before_screenshot(self):
        pt = _need(self.dlg, "policy_advanced_toggle")
        rt = _need(self.dlg, "route_advanced_toggle")
        pt.click()
        rt.click()
        note = _note_widget(self.dlg)
        self.assertIsNotNone(note)
        self.assertFalse(note.isHidden())
        self.assertEqual(note.text(), GENERAL_NOTE_V14,
                         "展开后说明文字必须与现状逐字一致")
        pack = _flat(self.dlg)
        self.assertEqual(next(iter(pack)), "_instructions")
        self.assertEqual(pack["_instructions"], DEFAULT_INSTRUCTIONS)
        apply_buttons = [b for b in self.dlg.policy_tab.widget().findChildren(
            QPushButton) if b.text() == "保存并派生模板"]
        self.assertEqual(len(apply_buttons), 1)
        self.assertFalse(apply_buttons[0].isHidden())
        _select_first_route(self.dlg)
        route_pack = editor_json(self.dlg)
        self.assertIn("prompt", route_pack)
        self.assertIn("query_type", route_pack,
                      "展开后必须仍能看到 query_type 编辑入口")

    # --- GREEN-at-RED regression guards: original layout order is untouched --
    def test_original_policy_order_is_preserved(self):
        widgets = _policy_widgets(self.dlg)
        self.assertEqual(widgets[0].objectName(), "section")
        self.assertEqual(widgets[0].text(), "决策模型配置")
        note = _note_widget(self.dlg)
        self.assertIsNotNone(note)
        self.assertEqual(widgets.index(note), 1, "总说明必须紧贴总标题")
        self.assertEqual(widgets.index(note) + 1,
                         widgets.index(self.dlg.decision_model_json_edit))
        rules_idx = next(i for i, w in enumerate(widgets)
                         if isinstance(w, QLabel) and w.text() == "拦截规则")
        self.assertLess(widgets.index(self.dlg.decision_model_json_apply),
                        rules_idx)
        self.assertEqual(len(self.dlg.policy_tab.widget().findChildren(
            QPushButton, "decisionModelJsonApply")), 0)  # no duplicate by name


class _TempConfigHome(unittest.TestCase):
    def setUp(self):
        self._old_xdg = os.environ.get("XDG_CONFIG_HOME")
        self._tmp = tempfile.TemporaryDirectory()
        os.environ["XDG_CONFIG_HOME"] = self._tmp.name
        self.dlg = None

    def tearDown(self):
        if self.dlg is not None:
            self.dlg.close()
        self._tmp.cleanup()
        if self._old_xdg is None:
            os.environ.pop("XDG_CONFIG_HOME", None)
        else:
            os.environ["XDG_CONFIG_HOME"] = self._old_xdg

    def _disk(self):
        path = config_mod.config_path()
        self.assertTrue(path.exists(), f"save_config 未写盘：{path}")
        return json.loads(path.read_text(encoding="utf-8"))

    def _ok(self):
        self.dlg.findChild(QDialogButtonBox).button(QDialogButtonBox.Ok).click()


class TestAdvancedSectionBehavior(_TempConfigHome):
    """Drive the real widgets; never call a save/apply handler directly."""

    def setUp(self):
        super().setUp()
        self._net = patch("urllib.request.urlopen",
                          side_effect=AssertionError("no real network"))
        self._net.start()
        self.dlg = SettingsDialog(load_defaults())

    def tearDown(self):
        self._net.stop()
        super().tearDown()

    def test_toggling_never_mutates_data_dirty_or_editor_text(self):
        pt = _need(self.dlg, "policy_advanced_toggle")
        rt = _need(self.dlg, "route_advanced_toggle")
        before = json.dumps(self.dlg.data, ensure_ascii=False, sort_keys=True)
        dirty_before = self.dlg._decision_model_json_user_edited
        policy_text = self.dlg.decision_model_json_edit.toPlainText()
        route_text = self.dlg.route_prompt.toPlainText()
        status_before = self.dlg.status_hint.text()
        for _ in range(2):
            pt.click()
            rt.click()
        self.assertEqual(json.dumps(self.dlg.data, ensure_ascii=False,
                                    sort_keys=True), before)
        self.assertEqual(self.dlg._decision_model_json_user_edited, dirty_before,
                         "折叠/展开不得触发误 dirty")
        self.assertEqual(self.dlg.decision_model_json_edit.toPlainText(),
                         policy_text)
        self.assertEqual(self.dlg.route_prompt.toPlainText(), route_text)
        self.assertEqual(self.dlg.status_hint.text(), status_before)

    # --- GREEN-at-RED regression guards: save/derive/error/disabled unchanged -
    def test_derive_still_works_with_box_collapsed(self):
        self.assertNotIn(CUSTOM_INSTRUCTIONS,
                         str(self.dlg.data.get("decision_model_instructions") or ""))
        self.assertNotIn(DERIVE_CATEGORY,
                         self.dlg.data.get("decision_model_categories") or {})
        _set_flat(self.dlg, _pack(self.dlg, instructions=CUSTOM_INSTRUCTIONS,
                                 add={DERIVE_CATEGORY: DERIVE_DESCRIPTION}))
        # 隐藏按钮仍必须自己接线；下面的断言在『确定』之前，排除 dirty 兜底路径。
        self.dlg.decision_model_json_apply.click()
        self.assertIn("已应用并派生模板", self.dlg.status_hint.text(),
                      "派生按钮必须仍接线，不能只靠右下角确定兜底")
        self.assertEqual(self.dlg.data["decision_model_instructions"],
                         CUSTOM_INSTRUCTIONS)
        self.assertIn(DERIVE_CATEGORY, self.dlg.data["routes"])
        # 票 47：派生路由只写路由元数据，正文/字段来自 freeform_template
        # 唯一权威；不再往 route_prompts 注入第二套模板。
        self.assertNotIn(DERIVE_CATEGORY,
                         self.dlg.data.get("route_prompts") or {})
        self.assertFalse(self.dlg._decision_model_json_user_edited)
        self._ok()
        self.assertEqual(self.dlg.result(), 1)
        disk = self._disk()
        self.assertEqual(disk["decision_model_instructions"], CUSTOM_INSTRUCTIONS)
        self.assertIn(DERIVE_CATEGORY, disk["routes"])

    def test_prompt_and_query_type_persist_with_box_hidden(self):
        rid = _select_first_route(self.dlg)
        pack = editor_json(self.dlg)
        pack["prompt"] = CUSTOM_PROMPT
        pack["query_type"] = CUSTOM_QUERY_TYPE
        self.dlg.route_prompt.setPlainText(
            json.dumps(pack, ensure_ascii=False, indent=2))
        self._ok()
        self.assertEqual(self.dlg.result(), 1)
        disk = self._disk()
        self.assertEqual(disk["route_prompts"][rid], CUSTOM_PROMPT)
        self.assertEqual(disk["routes"][rid]["query_type"], CUSTOM_QUERY_TYPE)

    def test_error_state_stays_persistent_and_blocks_ok(self):
        self.dlg.decision_model_json_edit.setPlainText("{ 这不是合法 JSON")
        self._ok()
        self.assertNotEqual(self.dlg.result(), 1, "解析错误时确定不得接受")
        self.assertIn("⚠", self.dlg.status_hint.text(),
                      "失败不弹错，用常驻 ⚠ 提示")
        self.assertFalse(config_mod.config_path().exists(), "错误时绝不写盘")

    def test_disabled_guards_unchanged_after_toggling(self):
        pt = _need(self.dlg, "policy_advanced_toggle")
        rt = _need(self.dlg, "route_advanced_toggle")
        self.assertTrue(self.dlg.route_prompt.isEnabled(),
                        "隐藏不得等于禁用：模板 JSON 框仍需可用")
        derive = self.dlg.decision_model_json_apply
        self.assertTrue(derive.isEnabled(), "派生按钮不得被折叠禁用")
        pt.click()
        rt.click()
        self.assertTrue(self.dlg.route_prompt.isEnabled())
        self.assertTrue(derive.isEnabled())

    def test_empty_editor_content_survives_toggle_without_new_error(self):
        rt = _need(self.dlg, "route_advanced_toggle")
        _select_first_route(self.dlg)
        self.dlg.route_prompt.setPlainText("")
        warning = self.dlg.status_hint.text()
        self.assertIn("⚠", warning, "夹具：空 JSON 触发既有解析错误提示")
        rt.click()
        self.assertFalse(self.dlg.route_prompt.isHidden())
        self.assertEqual(self.dlg.route_prompt.toPlainText(), "")
        self.assertEqual(self.dlg.status_hint.text(), warning,
                         "展开动作本身不得新增或清除错误提示")


class TestFrozenArtifacts(unittest.TestCase):
    def test_frozen_file_hashes_match_baseline(self):
        for rel, expected in FROZEN_HASHES.items():
            with self.subTest(path=rel):
                actual = hashlib.sha256((ROOT / rel).read_bytes()).hexdigest()
                self.assertEqual(actual, expected, f"冻结文件被改动：{rel}")

    def test_mutable_file_hashes_match_change_ledger(self):
        ledger = globals().get("CHANGE_LEDGER")
        self.assertIsNotNone(ledger, "缺少变更登记表：CHANGE_LEDGER")
        for rel, record in ledger.items():
            with self.subTest(path=rel):
                self.assertIn("baseline", record, f"变更登记缺基准锚点：{rel}")
                changes = record.get("changes") or []
                self.assertTrue(changes, f"可变组无变更登记：{rel}")
                chain_head = record["baseline"]
                for idx, change in enumerate(changes):
                    self.assertTrue(change.get("ticket"),
                                    f"变更登记缺票号/ADR：{rel}#{idx}")
                    self.assertTrue(change.get("reason"),
                                    f"变更登记缺理由：{rel}#{idx}")
                    before = change.get("before")
                    after = change.get("after")
                    self.assertTrue(before and after,
                                    f"变更登记缺改前/改后哈希：{rel}#{idx}")
                    self.assertEqual(before, chain_head,
                                     f"账不连续：{rel}#{idx}")
                    chain_head = after
                actual = hashlib.sha256((ROOT / rel).read_bytes()).hexdigest()
                self.assertEqual(chain_head, actual,
                                 f"登记哈希与实际不一致：{rel}")


if __name__ == "__main__":
    unittest.main()
