# 评估：要不要增加 GitHub 探测工具做代码复用 / 找现成 Linux 应用

日期：2026-12-02
触发：用户问「需不需要增加一些 github 仓库的探测工具，做到代码复用、不重复造轮子，还能找一些 ubuntu/linux 应用直接用」

## 一、先核实现状（不凭印象）

| 能力 | 现状（我实测） | 结论 |
|---|---|---|
| GitHub 仓库搜索 | `gh search repos "关键词" --limit N` 实测能返回结果（如 pyside6 clipboard 搜到 terminushiro/paste-tool） | **已具备，不是缺口** |
| GitHub 代码搜索 | `gh search code --help` 可用 | **已具备** |
| GitHub 认证 | gh 已登录 yzbjxh888，token scopes 含 repo，上次 push 成功 | **已具备** |
| 仓库元数据/许可证 | `gh api repos/<o>/<r>` / `gh repo view`；external-tool-evaluation 技能有完整评估流程（读真源码、查许可证、验元数据） | **已具备** |
| Ubuntu 包探测 | `apt-cache` 在、本机 2024 个包；`apt-cache search/show/policy` 可用 | **已具备** |
| 专门 GitHub MCP 工具 | 169 个工具里没有 | 缺，但 gh CLI 已覆盖其功能 |

**关键发现：用户说的"探测工具"其实已经全部有了**——`gh` CLI + `external-tool-evaluation` 技能 + `apt-cache`，只是没有一个统一入口把它们串起来。

## 二、用户软件里有没有"重复造轮子"？

实测 `pyproject.toml`：核心 `dependencies = []`（纯标准库），desktop 可选依赖只有 PySide6 + Pygments。自研模块 12 个（classify/features/policy/prompts/suggest/settings/cards…）。

判断：
- **核心链路是业务专属逻辑**（决策模型类别→派生模板→查询视角→拦截规则），GitHub 上没有现成轮子可复用——这恰恰是这个软件的差异化，不该换。
- **真正的通用件已用现成库**：GUI=PySide6、高亮=Pygments、HTTP=标准库 urllib、配置=标准库 json。
- **可能值得查的只有边缘件**：剪贴板监听、LaTeX 渲染、图片 OCR 这些——但它们要么已在 PySide6 里，要么涉及敏感数据处理，换第三方库要重新做凭据扫描（票 21 的教训）。

**所以"重复造轮子"在当前项目里并不严重。**

## 三、诚实结论

**不建议"增加工具"——能力已够，缺的是流程和触发习惯，不是工具。** 具体来说：
1. 已有 `gh search` + `external-tool-evaluation` 技能 + `apt-cache` → 工具层面零缺口。
2. 真正有价值的不是"加工具"，而是**把"动手写之前先搜一下"变成 habit**：遇到通用需求（剪贴板、加密、缓存、进程管理）先 `gh search` / `apt-cache search` 花 2 分钟看有没有现成的。
3. 对单用户项目，**引入第三方依赖的代价被低估**：许可证核查、凭据扫描、打包体积、升级破坏——每一样都要花时间。造一个 50 行的轮子，可能比引入并维护一个库更省。

## 四、什么情况下值得做（给出触发条件，不是空洞建议）

- 当某个自研模块超过 ~200 行、且有成熟库覆盖（如未来做 LaTeX 渲染、PDF 导出）→ 值得先搜再决定。
- 当需要一个 Linux 系统级能力（如全局热键、剪贴板历史、OCR）→ 先 `apt-cache search`，系统工具通常比自己写稳。
- 当考虑引入外部 GitHub 项目 → 走 `external-tool-evaluation` 技能：读真源码而非 README、查许可证原文、验元数据，然后给用户拍板，不自动装。

## 2026-12-02 跟进：四个候选仓库的实读评估（用户点名要评）

协议：读真源码/文档非 README 宣传，查元数据/许可证。

| 仓库 | 元数据（实测） | 读到的真相 | 判断 |
|---|---|---|---|
| **zamalali/DeepGit** | 930★ MIT，push 2026-08，6MB | 真 agentic 引擎；`pyproject` 依赖 dspy+langgraph+langchain+vertexai+groq+numpy+mcp；README 自述"typically 2 LLM calls"，语义召回要 LanceDB+fastembed | **太重**。用它找库要先给它 LLM key 和一堆云 SDK；对单用户项目是引入一套新栈 |
| **chriscarrollsmith/github_repo_classifier** | 17★ **无 LICENSE**，push 2025-05，39KB | 7 个文件全是 bash（search_repos.sh/classify_repos.sh…）串 `repomix`+`llm`+`gh` | **无 license 是硬伤**；代码是薄脚本，方法论可看、几乎无可复用代码 |
| **Lipdog/fossick-mcp** | 5★ MIT，push 2026-04，2.5MB，有 PyPI 包+单测 | 真 MCP server：search_repos/search_code/find_symbol/get_file/repo_tree/list_tags/search_packages，45 文件结构清晰 | **四个里最贴合"探测工具"**，但 5 星小众；装了要多一个 MCP server（改配置、要 GITHUB_TOKEN） |
| **chittychat-studio/replore** | 1★ MIT，push 2026-11，36MB | SKILL.md 写好（安全规则/先问场景/出对比表+许可证自由度）；但 36MB 主要是营销视频，仓库有 MONETIZATION.md/PRIVACY.md | **1 星 + 商业化导向，不整套装**；方法论（先问你要做什么、按可否商用排序）值得借鉴 |

**共同盲点**：四个全是"找 GitHub repo"，**没有一个覆盖"找 Ubuntu/Linux 现成应用"**——那半需求它们都不管（apt-cache 已够）。

**诚实结论**：四个都不值得整套引入。DeepGit 太重、classifier 无 license、replore 太新太商业化；fossick 最实用但要新增 MCP。真正的收益在于**借 replore 的交互方法论**（先问场景→出对比表→看许可证）+ **复用已有 gh search + apt-cache**，做一个零新依赖的中文 skill。见 clarify 决策。

## 2026-12-02 网页版实测（replore.cardzo.co.in，无需注册）

用户给了网页版让我亲自试。实测过程：
- 输入具体场景「a desktop clipboard tool that classifies copied text with an LLM and shows explanation options」，点 Find repos → 返回 33 results。
- **前四名**：awesome-llm-apps(147k★)、simonw/llm(13k★)、llm-course(85k★)、anything-llm(69k★)——全是名字带 `llm` 的大项目；每条标 `Keyword fit: Matches: llm`。第 5 名 OpenWiki（剪贴板+知识库）才略沾边。
- 页面上 `Keyword fit` 出现 8 次，`AI fit/semantic/relevance score` **0 次**。
- 宣传语 "SEARCH BY WORDS AND MEANING"，但免费档实测只有 words（关键词+星数）；页面明写 "AI ranking has usage limits"，AI 排序属 Pro（8 USD/月，首年 36 USD）。

**结论**：replore 免费版的"语义理解"名不副实，本质是关键词搜索 + 许可证标注 + 星数排序。它真正值钱的只剩两样：①许可证标注（Free for commercial use / Apache-2.0 / GPL-3.0 直接显示）；②给 agent 的 prompt/插件接口设计。这两样本地用 gh + 读 LICENSE 就能做。**实测后更确认：不装 replore，只借许可证呈现方式。**

**对三选一的影响**：fossick 仍是最实用的工具层；DeepGit 的语义召回是唯一真缺口但重；replore 连语义都要付费，作为"探索引擎"性价比最低。

## 2026-12-02 源码深读：DeepGit vs fossick（回答"能不能让 vibe coding 更容易"）

**DeepGit 源码实证**（pipeline.py / reasoning/signatures.py）：
- 把意图拆成 3–6 短查询 + `topic:xxx sort:stars-desc`（捞 README 没写关键词的旗舰项目）；并发搜、去重、生成"证据卡"（signals+topics+README 摘要 700 字）；LLM 打契合分 0–1 + strong/partial/weak/off_target + must-have 检查；confidence gate 拿不准才升级读码；输出 🥇🥈🥉 报告。
- **覆盖 vibe coding 链条只有②找轮子**：①说需求/③判许可证/④集成读码/⑤写码调试都不管。且每次搜索烧 LLM（`llm_calls` 显式统计）。结论：找轮子阶段加速器，非全流程加速器。

**fossick 源码实证**（pyproject / search_repos.py / search_code.py / search_packages.py / github_client.py）：
- 依赖极轻：httpx/mcp/pydantic/tree-sitter，**无 LLM 依赖、不烧 token**。
- 7 个只读工具；`search_code` 支持正则/symbol:/布尔/限定 repo/path；`find_symbol`/`get_file`/`repo_tree` 可钻源码；`search_packages` 直查 PyPI/npm（不占 GitHub 额度）返回 version/description/**license**/GitHub URL。
- 鉴权零配置：`_resolve_token()` 自动读 `gh auth token`（用户已登录，直接可用）。
- 为 agent 优化：read-only/idempotent 标注、TTL 缓存、限流退避、`structured_output=False` 省 token。
- 风险：5★、2026-04 最后 push、单作者；但 MIT + PyPI 包 + 只读无副作用，停更也只是某天 API 变了要修。
- 结论：**判断交给我、刀给它**，正好补链条②④，且零 LLM 成本、零新密钥。

**最终建议**：三选一 → **fossick**（唯一工具层、覆盖最多场景、风险最小、零配置）；DeepGit 留作"④找隐藏项目真不够用时"的升级项；replore 排除（免费无语义、付费才有）。

## 2026-12-02 安装记录（fossick MCP，已完整安装并验证）

- 用户拍板「完整安装」。备份：`~/.hermes/skills/.curator_backups/fossick-mcp-install-20261202-084637/`（config.yaml.before + mcp-servers-before.txt）。
- **配置**（`hermes config set mcp_servers.fossick`，已回读确认）：
  `command=/home/zhang/.local/bin/uvx`，`args=[--with, mcp<2, --with, httpx[socks], fossick-mcp]`，`enabled=true`，`timeout=120`。
- **装过程中实测抓到两个真问题**（README 没写，靠实测发现）：
  1. fossick 0.1.4 依赖声明 `mcp>=1.26` 无上限 → uvx 拉 mcp 2.x → `mcp.server.fastmcp` 被改名 `MCPServer` → ModuleNotFoundError。修复：`--with 'mcp<2'` pin 旧版。
  2. 本机有 SOCKS 代理变量，httpx 缺 socksio → stdio 启动 ImportError。修复：`--with 'httpx[socks]'`（装了之后不剥代理也能启动）。
- **验证**（标准 MCP 协议握手 + 真实工具调用，用持久进程）：
  - initialize → serverInfo `fossick 1.30.0` ✅
  - tools/list → 7 个工具全列出：find_symbol / get_file / list_tags / repo_tree / search_code / search_packages / search_repos ✅
  - tools/call `search_packages(pygments)` → 返回 v2.21.0、描述、GitHub 链接、下一步建议 ✅（license 显示 unknown，PyPI 该字段本身缺失，非工具问题）
- **兼容性结论**：fossick 不是 Claude Code 专用——`__main__.py` 用 `mcp.run(transport="stdio")`、`server.py` 用标准 FastMCP；README 明说支持所有 stdio MCP 客户端。Hermes 配法与现有 docker MCP 同构。
- **注意**：当前 WebUI 会话还需重启/重连才会加载新 MCP 工具（配置已写入，握手实测已过，但运行时工具列表要新会话刷新）。
- 回退：`hermes config set mcp_servers.fossick.enabled false`，或删该 key；备份 config 在上述目录。

## 五、决策选项（交给用户）

见 clarify；不自动安装任何东西。
