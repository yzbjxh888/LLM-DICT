"""票30 渲染容器：四库白名单（唯一权威）。

加库 = 本表加一行 + 把文件放进 vendor/ + 重编 qrc；不改容器代码。
来源 / 许可证 / sha256 见同目录 vendor/README.md。
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

VENDOR_DIR = Path(__file__).resolve().parent / "vendor"


@dataclass(frozen=True)
class Library:
    name: str
    file: str
    sha256: str
    version: str
    license: str


LIBRARIES: tuple[Library, ...] = (
    Library("plotly.js", "plotly.min.js",
            "6d21266ce1bd7d9e5ab4e115989c70c20de0382fd973a8f26ab58619eba4d603",
            "2.35.2", "MIT"),
    Library("ECharts", "echarts.min.js",
            "e84270bd0cd5bdf60fefc26d00c2a391cb2e81f4d26a7a9ee16185a54773a3cf",
            "5.5.1", "Apache-2.0"),
    Library("KaTeX", "katex.min.js",
            "45fbe318fea878fdc0a111913dc1f87894b2c439360d0228c086ef313f213efc",
            "0.17.0", "MIT"),
    Library("Mermaid", "mermaid.min.js",
            "336df803d87a38b70a01e736e666c8f7601d2ce42f5e47c8fafe5d721074b9a3",
            "—", "MIT"),
)


def _selected(names=None) -> tuple[Library, ...]:
    if names is None:
        return LIBRARIES
    wanted = set(names)
    return tuple(lib for lib in LIBRARIES if lib.name in wanted)


def library_urls(names=None) -> tuple[str, ...]:
    """只产出 qrc:// URL，绝不产出 http/https/file/data。"""
    return tuple(f"qrc:/vendor/{lib.file}" for lib in _selected(names))


def script_tags(names=None) -> str:
    """容器按白名单生成的 <script> 标签串（测试与容器共用同一派生）。"""
    return "".join(f'<script src="{url}"></script>' for url in library_urls(names))
