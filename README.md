# LLM-DICT

词典式内容解释工具：复制或选中内容后弹出初判界面，再按需向大模型发起解释请求。

命令行包名沿用 `clipllm02`，配置目录 `~/.config/clip-llm02`。

## 环境要求

| 项目 | 要求 |
| --- | --- |
| 系统架构 | x86_64 (amd64) |
| Python | 系统 `python3` ≥ 3.10（解释器由目标机提供，**不在包内**） |
| glibc | ≥ 2.28（Ubuntu 20.04 / Debian 11 及以上） |
| 桌面会话 | X11 或 Wayland，需能访问剪贴板 |
| deb 声明依赖 | `python3 (>= 3.10)`、`libgl1`、`libxkbcommon0`、`libegl1` |

## 依赖关系

deb 自带依赖目录 `/opt/clipllm02/deps`，**不建 venv、不访问 PyPI**：

| 依赖 | 版本 | 说明 |
| --- | --- | --- |
| PySide6-Essentials | 6.8.3 | Qt 基础模块 |
| PySide6-Addons | 6.8.3 | 提供 WebEngine（初判/结果界面依赖它）；Essentials 单独不含 |
| shiboken6 | 6.8.3 | PySide6 运行时绑定 |
| Pygments | 2.21.0 | 代码高亮 |

版本取自可用区间 `[6.8.3, 6.12)`：下界 6.8.3 是本机长期验证可用的那套；6.12.x 把 WebEngine 拆成独立包 `PySide6-WebEngine` 且 GBM/SCANOUT 渲染路径在部分机器上会让桌面启动直接 SIGABRT，故上界卡在 6.12（不含）。打包脚本优先离线复用 `.venv` 中落在区间内的整套依赖，找不到才联网按区间安装；无论哪条路都必须通过"Essentials/Addons 同版本 + WebEngine 三件套 + 离屏真创建 QWebEngineView 冒烟"三道守卫，残缺或会闪退的版本进不了包。PySide6 / shiboken6 的 wheel 为 `cp39-abi3-manylinux_2_28_x86_64`，一份依赖可跑任意 Python ≥ 3.10。

CLI 核心本身只用标准库（`pyproject.toml` 中 `dependencies` 为空）；上表依赖只在图形界面模式下需要。

## 安装

从 [Releases](https://github.com/yzbjxh888/LLM-DICT/releases) 下载 `clipllm02_0.2.60_amd64.deb`（约 191 MB）后：

```bash
sudo apt install ./clipllm02_0.2.60_amd64.deb
```

覆盖安装 / 升级：

```bash
sudo apt install --reinstall ./clipllm02_0.2.60_amd64.deb
```

卸载：

```bash
sudo apt remove clipllm02
```

deb 包体积超过 GitHub 的 100 MB 单文件上限，因此**不在 git 仓库里**，只作为 Release 附件发布。

## 安装注意事项

- 程序装在 `/opt/clipllm02`（`src/`、`spec/`、`assets/`、`deps/`），启动器在 `/usr/bin/clipllm02-desktop` 和 `/usr/bin/clipllm02-doctor`，桌面菜单项名为「clip-llm 词典」。
- 卸载**不会删除配置**。`~/.config/clip-llm02/`（含 `settings.json`、`WebShell.conf` 和历史备份）保留；需要彻底清除时手动删除该目录。可通过 `XDG_CONFIG_HOME` 改配置根目录。
- 不要替换、升级 `deps/` 里的 PySide6，也不要执行 `pip install -e`：editable 会把构建期临时路径写进 site-packages，移到 `/opt/clipllm02` 后 import 必然失败；升级 PySide6 则会出现上面说的启动崩溃。
- 决策模型的 Key、端点与模型名只在设置页手动填写，不从环境变量读取、不回退到任何内置账号；留空就不发起决策请求（结果页会明确标注「已用本地分类」，并保留本地分类结果）。其他接口地址和模型名同样在设置页里配置。
- 程序是单实例：已有实例在运行时再次双击图标会静默退出，看起来像没反应。先在托盘/进程里确认是否已启动。
- 首次安装后若桌面图标不显示，postinst 已尝试刷新图标缓存和桌面数据库；仍不显示可手动执行 `sudo gtk-update-icon-cache -q -t /usr/share/icons/hicolor`。

## 运行与诊断

```bash
clipllm02-desktop              # 图形界面
clipllm02-desktop --doctor     # 环境诊断（平台/输入法/剪贴板/截图）
clipllm02                      # 命令行入口
```

注册全局快捷键 Ctrl+Alt+S（注册后退出）：

```bash
clipllm02-desktop --register-shortcuts
```

界面用法与配置说明待补充（软件测试完成后补齐）。
