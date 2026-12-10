#!/usr/bin/env python3
"""票 38 真机 Wayland 自测探针（非 pytest，打印证据并内联断言）。

用法（不要加 QT_QPA_PLATFORM=offscreen）：
  .venv/bin/python scripts/ticket38_real_wayland_probe.py

证明：真 WebEngine DOM 逐项对照目标图；设置页九页+三容器；
拖大->关闭->重开几何恢复。xvfb/offscreen 代替不了真实合成器窗口管理、
剪贴板投递、输入法组词、托盘点击、指针拖拽手势——那几条在末尾清单。
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

# 明确要求真合成器：offscreen/xvfb 都不能冒充本机验收。
assert "QT_QPA_PLATFORM" not in os.environ, "真机探针禁止 QT_QPA_PLATFORM=offscreen"

from PySide6.QtCore import QByteArray, QEventLoop, QSettings, QTimer  # noqa: E402
from PySide6.QtGui import QGuiApplication  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

APP = QApplication.instance() or QApplication([])
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from clipllm02.settings import load_defaults  # noqa: E402
from clipllm02.studio.config import settings_from_data  # noqa: E402
from clipllm02.studio.web.chain import build_detect_payload  # noqa: E402
from clipllm02.studio.web.host import WebShell  # noqa: E402
from clipllm02.studio.web.settings_io import build_settings_payload  # noqa: E402

SHOTS = ROOT / ".factory/verify/ticket38/shots"
SHOTS.mkdir(parents=True, exist_ok=True)


def settle(ms=150):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def dom(shell, expr):
    raw = shell.js("JSON.stringify((function(){%s})())" % expr)
    return json.loads(raw)


def target_settings():
    """用户目标图：11 个决策模型类别（含哲学术语）。"""
    data = json.loads(json.dumps(load_defaults().data, ensure_ascii=False))
    data["decision_model_categories"].setdefault("哲学术语", "哲学术语判别描述")
    return settings_from_data(data)


def main():
    screen = QGuiApplication.primaryScreen()
    print("PLATFORM=", APP.platformName(),
          "SCREEN=", screen.geometry().getRect(), flush=True)
    assert APP.platformName() == "wayland", "必须真 Wayland 会话"

    shell = WebShell()
    shell.resize(1300, 820)
    shell.show()
    settle()

    # ① 初判页逐项对照用户目标图
    shell.set_page("detect")
    shell.feed(build_detect_payload("profile", settings=target_settings()))
    settle()
    shell.js("document.getElementById('category-more').click()")
    detect = dom(shell, """
      function texts(s){return Array.from(document.querySelectorAll(s))
        .map(function(e){return e.textContent.trim();});}
      var si=document.getElementById('search-input');
      var ci=document.getElementById('custom-input');
      return {search:si?si.placeholder:null,
              icons:texts('#topbar button[data-action]'),
              current:(document.getElementById('category-current')||{}).textContent,
              dropdown:texts('#category-menu button'),
              cards:texts('#angle-cards .angle-card'),
              others:texts('#other_angles .tile'),
              composer:ci?ci.placeholder:null,
              send:(document.getElementById('send-custom')||{}).textContent,
              close:(document.getElementById('category-close')||{}).textContent,
              custom:(document.getElementById('category-custom')||{}).textContent};
    """)
    print("DETECT_DOM=", json.dumps(detect, ensure_ascii=False), flush=True)
    assert detect["search"] == "profile"
    assert detect["icons"] == ["🔍", "🌐", "＋"]
    assert detect["current"] == "英语单词"
    assert len(detect["dropdown"]) == 11
    assert detect["dropdown"][0] == "初判·英语单词"
    assert detect["dropdown"][-1] == "哲学术语"
    assert len(detect["cards"]) == 4
    assert len(detect["others"]) == 6
    assert detect["composer"] == "描述你想怎么解释..."
    assert detect["send"] and detect["close"] == "关闭" and detect["custom"] == "自定义"
    shot = SHOTS / "detect-real-wayland.png"
    assert shell.grab().save(str(shot)), "初判页截图失败"
    print("DETECT_SHOT=", shot, shot.stat().st_size, flush=True)

    # ② 设置页九页 + 三容器 + 回填
    shell.set_page("settings")
    settings = build_settings_payload(load_defaults())
    shell.feed(settings)
    settle()
    conf = dom(shell, """
      return {pages:document.querySelectorAll('.settings-page').length,
              controls:document.querySelectorAll('[data-name]').length,
              filled:Array.from(document.querySelectorAll('[data-name]'))
                .filter(function(e){return e.dataset.filled==='1';}).length,
              cats:document.querySelectorAll('#category-cards .card').length,
              rules:document.querySelectorAll('#rule-cards .card').length,
              tree:document.querySelectorAll('#query-tree .tree-item').length,
              fixedEditable:document.querySelector('#fixed-render-templates [data-fixed-template]')
                .dataset.editable};
    """)
    print("SETTINGS_DOM=", json.dumps(conf, ensure_ascii=False), flush=True)
    assert (conf["pages"], conf["controls"], conf["filled"]) == (9, 100, 100)
    assert conf["cats"] > 0 and conf["rules"] > 0 and conf["tree"] > 0
    assert conf["fixedEditable"] == "0"
    shot2 = SHOTS / "settings-real-wayland.png"
    assert shell.grab().save(str(shot2)), "设置页截图失败"
    print("SETTINGS_SHOT=", shot2, shot2.stat().st_size, flush=True)

    # ③ 拖大 -> 关闭 -> 重开，几何字节一致、尺寸恢复
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "geometry.ini")
        shell2 = WebShell(geometry_settings=QSettings(path, QSettings.IniFormat))
        shell2.resize(1300, 820)
        shell2.show()
        settle()
        before = shell2.saveGeometry()
        shell2.close()
        settle()
        stored = QSettings(path, QSettings.IniFormat).value("geometry", QByteArray())
        print("GEOM_BYTES before=", bytes(before).hex()[:40],
              "stored=", bytes(stored).hex()[:40],
              "identical=", bytes(before) == bytes(stored), flush=True)
        assert bytes(before) == bytes(stored)
        seen = []
        original = WebShell.restoreGeometry

        def spy(this, geometry):
            seen.append(QByteArray(geometry))
            return original(this, geometry)

        WebShell.restoreGeometry = spy
        try:
            reopened = WebShell(geometry_settings=QSettings(
                path, QSettings.IniFormat))
        finally:
            WebShell.restoreGeometry = original
        print("GEOM_RESTORE fed_identical=",
              bool(seen) and bytes(seen[0]) == bytes(stored),
              "size=", (reopened.width(), reopened.height()), flush=True)
        assert bytes(seen[0]) == bytes(stored)
        assert (reopened.width(), reopened.height()) == (1300, 820)
        reopened.hide()

    shell.hide()
    settle()
    print("T38_REAL_WAYLAND=PASS", flush=True)


if __name__ == "__main__":
    main()
