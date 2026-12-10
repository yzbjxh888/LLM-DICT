"""票30 ③ 渲染容器 + 四库白名单：sha256 权威、qrc 派生标签、DOM 挂载点。"""
from __future__ import annotations

import hashlib

from PySide6.QtCore import QFile

ROOT_HASHES = {
    "plotly.js": "6d21266ce1bd7d9e5ab4e115989c70c20de0382fd973a8f26ab58619eba4d603",
    "ECharts": "e84270bd0cd5bdf60fefc26d00c2a391cb2e81f4d26a7a9ee16185a54773a3cf",
    "KaTeX": "45fbe318fea878fdc0a111913dc1f87894b2c439360d0228c086ef313f213efc",
    "Mermaid": "336df803d87a38b70a01e736e666c8f7601d2ce42f5e47c8fafe5d721074b9a3",
}


def _qrc_text(url: str) -> str:
    handle = QFile(url.replace("qrc:/", ":/", 1))
    assert handle.open(QFile.OpenModeFlag.ReadOnly), url
    data = bytes(handle.readAll()).decode("utf-8")
    handle.close()
    return data


def test_four_library_whitelist_matches_vendor_sha256():
    from clipllm02.studio.web.whitelist import LIBRARIES, VENDOR_DIR
    assert {lib.name for lib in LIBRARIES} == set(ROOT_HASHES)
    for lib in LIBRARIES:
        path = VENDOR_DIR / lib.file
        assert path.is_file(), lib.file
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        assert digest == ROOT_HASHES[lib.name], lib.name
        assert digest == lib.sha256, lib.name


def test_whitelist_script_tags_only_qrc_and_derived_from_rows():
    from clipllm02.studio.web.whitelist import LIBRARIES, script_tags
    tags = script_tags()
    for lib in LIBRARIES:
        assert f'src="qrc:/vendor/{lib.file}"' in tags, lib.name
    assert tags.count("<script") == len(LIBRARIES)
    for bad in ("http://", "https://", "file://", "data:"):
        assert bad not in tags, bad


def test_container_html_is_real_html_with_mount_point():
    from clipllm02.studio.web.host import CONTAINER_URL
    text = _qrc_text(CONTAINER_URL)
    assert "<!doctype html>" in text.lower()
    assert 'id="render-root"' in text
    assert "window.qtFeed" in text
    assert "window.bridge" in text
    assert "__LIB_SCRIPTS__" not in text  # 生成时已按白名单替换
