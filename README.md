# LLM-DICT

词典式内容解释工具：复制或选中内容后弹出初判页，再按需向大模型发起解释请求。

命令行包名沿用 `clipllm02`，配置目录 `~/.config/clip-llm02`。

## 安装

从 [Releases](https://github.com/yzbjxh888/LLM-DICT/releases) 下载
`clipllm02_0.2.60_amd64.deb` 后安装：

```bash
sudo apt install ./clipllm02_0.2.60_amd64.deb
```

deb 包不在 git 仓库里（体积超过 GitHub 的 100 MB 单文件上限），只作为 Release 附件发布。

## 运行

桌面菜单启动「clip-llm 词典」，或命令行执行：

```bash
clipllm02-desktop
```

环境诊断：`clipllm02-doctor`。

（完整 README 待补充。）
