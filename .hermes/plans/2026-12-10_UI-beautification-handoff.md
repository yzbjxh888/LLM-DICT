# UI 美化交接（新会话开场读这份）

## 现状一句话
软件界面已经全部是 Web 页（PySide6 QWebEngine + QWebChannel），原生 QT 界面已封存（见冻结守卫 24f6d85）。
美化只动 Web 页面文件，不碰原生 QT、不碰冻结主干。

## 要改的文件（真实路径 + 行数，2026-12-10 实测）

运行时页面（都在 src/clipllm02/studio/web/pages/）：

  detect.html      237 行 / 10KB   初判页 = 软件启动后的起始页（复制内容后弹出的那一页）
  result.html      300 行 / 14KB   结果页 = 查询后的回答页，含追问区、右键菜单、新标签、搜索引擎下拉
  settings.html   1169 行 / 58KB   设置页 = 最大的一页，字段编辑器、决策模型、查询方式、搜索引擎都在这里
  container.html    73 行 /  3KB   渲染容器壳，无样式、无可见按钮，一般不用改

CSS 现状（关键）：
- 四个页面的样式全部内联在各自 HTML 的单个 <style> 块里，没有独立 .css 文件。
- settings.html 有 5 个 CSS 变量：--gap:10px --pad:8px --accent:#4a90d9 --muted:#888 --warn:#c0392b
- detect.html / result.html 没有 CSS 变量，颜色是硬编码的，美化时建议把变量抽出来统一。
- 唯一外部 CSS 是 vendor/katex.min.css（21KB，公式排版专用，不要改）。

外部 JS（通过 qrc 引用，别动路径）：
  qrc:///qtwebchannel/qwebchannel.js   （Qt 内置）
  qrc:/vendor/katex.min.js             （公式渲染，result.html）
  qrc:/vendor/plotly.min.js / echarts.min.js / mermaid.min.js（图表渲染，动态注入）

## 改完必须重编资源（否则运行中的软件看不到新 HTML）

  cd src/clipllm02/studio/web
  /home/zhang/Vault/Code/桌面词典2/.venv/bin/pyside6-rcc resources.qrc -o resources_rc.py

改的是 HTML → 重编 resources_rc.py → 提交两个文件。
运行中的软件进程不会自动加载新资源，必须重启应用。

## 设计基准（非常有价值，别重新设计）

  design/sketches/DESIGN.md   87 行   临时设计基准，第 3 轮已定稿：
    - 布局方向选 02「更宽松多留白」，单列大卡片、字更大、留白更多、只一层滚动
    - 配色：底色 #f5f4ed 米白纸色 / 卡片 #faf9f5 / 主文字 #141413 / 次要 #5e5d59
            强调色 #c96442 陶土色 / 边线 #e8e6dc / 选中浅底 #f0eee6
    - 字体：标题 "Noto Serif CJK SC","Songti SC",Georgia,serif；正文 "Noto Sans CJK SC",system-ui,sans-serif
    - 圆角 10px、边线 1px；强调色一次只出现一处
    - 顶栏只留 3 个内联 SVG 图标：查询 / 搜索 / 新标签（图片识别 Ctrl+Alt+S、设置 F3 走快捷键）
    - 禁止 Lorem ipsum，状态用真实内容（NaCl / E=mc² / 中文长句）

  design/sketches/02/index.html  451 行   定稿方向的原型（首选参考）
  design/sketches/01/index.html  411 行   更紧凑方向（备选）
  design/sketches/03/index.html  453 行   左侧导航方向（备选）
  design/sketches/04/index.html  336 行   一体感自适应（备选）
  design/sketches/05/词典UI-现代简洁版.html  356 行   现代简洁重制（备选）
  design/sketches/06/index.html  194 行   极简卡片语言（备选，最小）
  各目录还有 README.md 说明该方向的取舍。

  注意：这些草图是一次性原型，文件开头写明「选定方向后转成正式实现，不要继续维护这些 HTML」。
  不要把草图直接拷进运行时页面——它们是参考，落地要写进 pages/ 下的三个真实页面。

## 约束与红线

- 冻结主干哈希守卫（tests/test_json_boxes_collapse.py 的 FROZEN_HASHES）锁死 4 个文件：
  models.py / studio/json_render.py / pyproject.toml / __init__.py —— 美化一律不碰。
- CHANGE_LEDGER 登记了 prompts.py / app.py 等一批文件的哈希链。三个 HTML 页面目前不在守卫表内，
  改 HTML 本身不触发账本守卫；但若顺手改了被登记的文件，必须续哈希链（before=上一条 after，after=改后实测）。
- vendor 里的库文件（katex/plotly/echarts/mermaid + 20 个 woff2 字体）有 sha256 白名单
  （tests/test_ticket30_render.py），不要改它们；改 CSS 路径会破坏字体加载。
- settings_skin / theme_tokens.py 是原生 QT 的 QSS 皮肤（已冻结），Web 页面用不上，不要动。
  想统一配色就把 DESIGN.md 的色值写成 Web 页面的 CSS 变量，不要动 theme_tokens.py。

## 测试与验证命令

  cd /home/zhang/Vault/Code/桌面词典2
  .venv/bin/python -m pytest tests/test_ticket30_render.py -q     # 资源/白名单守卫
  .venv/bin/python -m pytest -q                                    # 全套（约 1700 条）
  QT_QPA_PLATFORM=offscreen .venv/bin/python -m pytest -q          # 避免 GUI 段错误的跑法

## 当前仓库状态（开工前）

  HEAD 5e63c97，本地与 GitHub yzbjxh888/yitu-cidian.git 的 main 同步。
  工作区有一个未跟踪的分析产物 .hermes/plans/2026-12-10_legacy-qt-strip-map-v2-verified.md（剥离地图，与美化无关）。
  最新备份：~/Vault/Backups/桌面词典2-src-20261210_11*.tar.gz（按时间戳找最新的）。

## 新会话开场建议

直接说「按交接文件做美化」，然后先确认改哪个页面（初判/结果/设置），
一次改一个页面 + 重编 qrc + 跑守卫和全套 + 重启软件截图验收。
