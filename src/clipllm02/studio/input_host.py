"""独立输入进程：唯一允许使用 Wayland text-input（中文输入法）的地方。

主进程默认禁用全部 text-input 接口以彻底消除与 fcitx5 / Chrome 的串扰；
需要打字时由 ``InputBridge`` 用 QProcess 拉起本模块，独立进程里清除禁用变量，
因此可以正常输入中文。结果通过 ``--output`` 指定的 JSON 文件回传。

模式：
- line      单行输入（查询栏 / 自由输入）
- prompt    多行输入（提示词编辑）

S1：原 settings 模式（原生设置子进程）已退役，设置统一走 HTML 设置页。
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path


def _clear_isolation() -> None:
    # QProcess 已传干净环境，这里再兜底一次，确保 QApplication 创建前生效
    for key in ("QT_WAYLAND_TEXT_INPUT_PROTOCOL", "QT_WAYLAND_DISABLED_INTERFACES"):
        os.environ.pop(key, None)


def _write(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")


def _line_dialog(title: str, placeholder: str, initial: str, multiline: bool) -> str | None:
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import (
        QDialog, QDialogButtonBox, QLineEdit, QPlainTextEdit,
        QVBoxLayout, QLabel,
    )

    dialog = QDialog()
    dialog.setWindowTitle(title)
    dialog.setWindowFlags(dialog.windowFlags() | Qt.WindowStaysOnTopHint)
    dialog.resize(560, 220 if multiline else 130)
    dialog.setAttribute(Qt.WA_ShowWithoutActivating, False)
    layout = QVBoxLayout(dialog)
    layout.addWidget(QLabel(title))
    if multiline:
        edit = QPlainTextEdit()
        edit.setPlainText(initial)
        layout.addWidget(edit, 1)
        value = lambda: edit.toPlainText().strip()
    else:
        edit = QLineEdit()
        edit.setPlaceholderText(placeholder)
        edit.setText(initial)
        layout.addWidget(edit)
        value = lambda: edit.text().strip()
        edit.returnPressed.connect(dialog.accept)
    buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    buttons.button(QDialogButtonBox.Ok).setText("确定")
    buttons.button(QDialogButtonBox.Cancel).setText("取消")
    buttons.accepted.connect(dialog.accept)
    buttons.rejected.connect(dialog.reject)
    layout.addWidget(buttons)
    edit.setFocus()
    return value() if dialog.exec() == QDialog.Accepted else None


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="clipllm02-input")
    parser.add_argument("--mode", choices=["line", "prompt"], required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--title", default="输入")
    parser.add_argument("--placeholder", default="")
    parser.add_argument("--initial", default="")
    args = parser.parse_args(argv)

    _clear_isolation()
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication([])
    output = Path(args.output)
    result: dict = {"ok": False}

    try:
        offscreen = os.environ.get("QT_QPA_PLATFORM") == "offscreen"
        if args.mode in ("line", "prompt"):
            # offscreen 下没有用户可交互，直接回传 initial，供自动化回归使用
            text = (args.initial or "offscreen") if offscreen else _line_dialog(
                args.title, args.placeholder, args.initial, args.mode == "prompt")
            if text is not None:
                result = {"ok": True, "text": text}
    except Exception as exc:            # 独立进程崩溃不能拖垮主进程
        result = {"ok": False, "error": str(exc)}
    _write(output, result)
    app.quit()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
