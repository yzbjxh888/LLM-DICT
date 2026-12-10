# 渲染库白名单（本地打包，不走联网）

四个库全部本地打包，沙箱只允许 `qrc://` 加载，禁联网、禁读硬盘。加库 = 往本表加一行 + 放入文件 + 重编 qrc，不改渲染容器代码。

| 库 | 文件 | 版本 | 许可证 | 来源 | sha256 |
|---|---|---|---|---|---|
| plotly.js | plotly.min.js | 2.35.2 | MIT | 旧项目 `桌面词典/src/deskdict/web/vendor/plotly.min.js` | `6d21266ce1bd7d9e5ab4e115989c70c20de0382fd973a8f26ab58619eba4d603` |
| ECharts | echarts.min.js | 5.5.1 | Apache-2.0 | jsdelivr `echarts@5.5.1/dist/echarts.min.js`（2026-12-06 用户同意联网获取，头部许可证完整、尾部正常闭合、非错误页） | `e84270bd0cd5bdf60fefc26d00c2a391cb2e81f4d26a7a9ee16185a54773a3cf` |
| KaTeX | katex.min.js | 0.16.x | MIT | VSCode 扩展 `eyanlin.hermes-agent-vscode-0.2.59/media/vendor/katex.min.js`（另有 `hermes-webui/static/vendor/katex/0.16.22/` 同库） | `fa140498b8cfc8302cbe5e7cb1bdbc1f952bc38b3fa258ede09e73edbf9a74bc` |
| Mermaid | mermaid.min.js | — | MIT | VSCode 扩展 `eyanlin.hermes-agent-vscode-0.2.59/media/vendor/mermaid.min.js` | `336df803d87a38b70a01e736e666c8f7601d2ce42f5e47c8fafe5d721074b9a3` |

校验：在 `src/clipllm02/studio/web/vendor/` 下跑 `sha256sum *.js`，与上表逐字比对。

## 分工

- **plotly.js**：交互图 + 3D（马鞍面能拖动旋转）、统计图表。WebGL 图同页超过约 8 张会上下文丢失，注意分页数。
- **ECharts**：图表类型覆盖广、模块化、包体小，静态排版友好。
- **KaTeX**：数学公式排版。
- **Mermaid**：流程图 / 示意图。

## 静态图

不用库自带的导出功能（plotly.js 静态导出对极坐标图失效、要 headless browser）。统一用 QWebEngine 截 DOM 节点存文件。
