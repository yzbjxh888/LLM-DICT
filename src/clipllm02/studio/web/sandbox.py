"""票30 页面层：沙箱策略。禁联网、禁读盘、只许 qrc://。

系统层不动：本模块只管 QWebEngine 内容侧的策略，不碰剪贴板 / Esc / 输入法 / 窗口 / 托盘。
"""
from __future__ import annotations

import os
from dataclasses import dataclass

from PySide6.QtCore import QUrl
from PySide6.QtWebEngineCore import QWebEngineUrlRequestInterceptor


@dataclass(frozen=True)
class SandboxPolicy:
    allowed_scheme: str = "qrc"
    allow_remote_urls: bool = False
    allow_file_urls: bool = False
    local_storage: bool = False
    javascript: bool = True
    chromium_flags: tuple[str, ...] = (
        "--disable-local-file-access",
        "--disable-background-networking",
        "--disable-component-update",
        "--disable-sync",
        "--disable-default-apps",
        "--disable-features=Translate,BackForwardCache,MediaRouter",
    )


DEFAULT_POLICY = SandboxPolicy()


def describe(policy: SandboxPolicy = DEFAULT_POLICY) -> dict:
    """把沙箱参数变成可打印、可断言的字典（验收命令直接打印它）。"""
    return {
        "allowed_schemes": [policy.allowed_scheme],
        "allow_remote_urls": policy.allow_remote_urls,
        "allow_file_urls": policy.allow_file_urls,
        "local_storage": policy.local_storage,
        "javascript": policy.javascript,
        "chromium_flags": list(policy.chromium_flags),
    }


def install_chromium_flags(policy: SandboxPolicy = DEFAULT_POLICY) -> str:
    """在 QApplication 创建前调用；把禁联网/禁读盘写进 Chromium 进程参数。"""
    current = os.environ.get("QTWEBENGINE_CHROMIUM_FLAGS", "")
    merged = list(dict.fromkeys(current.split() + list(policy.chromium_flags)))
    os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = " ".join(merged)
    return os.environ["QTWEBENGINE_CHROMIUM_FLAGS"]


def apply_to_settings(settings, policy: SandboxPolicy = DEFAULT_POLICY) -> None:
    """把策略落到 QWebEngineSettings。"""
    from PySide6.QtWebEngineCore import QWebEngineSettings

    attr = QWebEngineSettings.WebAttribute
    settings.setAttribute(attr.LocalContentCanAccessRemoteUrls,
                          policy.allow_remote_urls)
    settings.setAttribute(attr.LocalContentCanAccessFileUrls,
                          policy.allow_file_urls)
    settings.setAttribute(attr.LocalStorageEnabled, policy.local_storage)
    settings.setAttribute(attr.JavascriptEnabled, policy.javascript)


class QrcOnlyInterceptor(QWebEngineUrlRequestInterceptor):
    """任何非 qrc:// 请求一律 block；这是"只许 qrc"的硬闸。"""

    def __init__(self, policy: SandboxPolicy = DEFAULT_POLICY, parent=None):
        super().__init__(parent)
        self._policy = policy

    def interceptRequest(self, info) -> None:
        info.block(QUrl(info.requestUrl()).scheme() != self._policy.allowed_scheme)
