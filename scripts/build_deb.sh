#!/usr/bin/env bash
# 打包为可跨机安装的 .deb（离线安装到 /opt/clipllm02，依赖目标机系统 python3）。
# 依赖：dpkg-deb、uv、可访问 PyPI（构建时下载 PySide6-Essentials / Pygments）。
#
# 关键约束（两代根因）：
#   1) 绝不能用 `pip install -e`。editable 会把**构建时的临时路径**
#      （/tmp/clipllm02-deb/.../opt/clipllm02）写进 site-packages，
#      装到 /opt/clipllm02 后路径不存在，import clipllm02 必然失败。
#      运行期用 PYTHONPATH 指到 /opt/clipllm02/src，包目录不进 site-packages。
#   2) 绝不能用 venv。uv venv 的 bin/python 是指向**构建机**绝对路径的符号链接
#      （如 /home/zhang/.hermes/tools/python-3.14.9.../bin/python3.14），
#      换台机器即失效。改为把依赖装进普通目录 /opt/clipllm02/deps，
#      启动器用目标机 /usr/bin/python3。
#      PySide6 家族（Essentials/Addons/shiboken6）均为 cp310-abi3 wheel，一份依赖可跑任意 Python 3.10+。
#      锁 6.11.1：WebEngine 仍在 addons 内、官方支持 <3.15，是覆盖 3.14 目标机的最后一版。
set -euo pipefail
cd "$(dirname "$0")/.."

APP=clipllm02
VERSION=$(grep '^version' pyproject.toml | head -1 | sed 's/.*"\(.*\)".*/\1/')
ROOT="/tmp/${APP}-deb"
ARCH="$(dpkg --print-architecture)"
PKGROOT="${ROOT}/${APP}_${VERSION}_${ARCH}"
INSTALL="${PKGROOT}/opt/${APP}"
ICONS="16 24 32 48 64 128 256 512"

echo "== 打包 ${APP} ${VERSION}（自带依赖目录 + 图标，跨机安装）=="
rm -rf "$ROOT"
mkdir -p "$INSTALL" "${PKGROOT}/DEBIAN" "${PKGROOT}/usr/bin" \
         "${PKGROOT}/usr/share/applications" \
         "${PKGROOT}/usr/share/icons/hicolor/scalable/apps"
for s in $ICONS; do
    mkdir -p "${PKGROOT}/usr/share/icons/hicolor/${s}x${s}/apps"
done

# 源码 + 数据 + 图标；README 是 pyproject 的 readme，缺了 pip 会报错
cp -r src spec assets "$INSTALL"/
cp pyproject.toml "$INSTALL"/
# README 是可选文档：缺失时跳过，不让构建被一个文档文件卡死
if [ -f README.md ]; then cp README.md "$INSTALL"/; echo "  已包含 README.md"; else echo "  跳过 README.md（缺失，不影响运行）"; fi
# 发布前保险：用户配置不在包里，但若源码混进真实密钥就直接中止打包
if grep -rEl 'sk-[A-Za-z0-9_-]{16,}|AKIA[0-9A-Z]{12,}' \
        "$INSTALL/src" "$INSTALL/spec" "$INSTALL/README.md" >/dev/null 2>&1; then
    echo "打包中止：源码中发现疑似 API 密钥，请先清除再打包" >&2
    exit 1
fi
# 源码是唯一真源：不带构建机上的字节码，避免排错时路径指向临时目录
find "$INSTALL/src" -type d -name __pycache__ -prune -exec rm -rf {} + 2>/dev/null || true
find "$INSTALL/src" -type f -name '*.pyc' -delete 2>/dev/null || true

# 依赖装进普通目录，绝不建 venv（venv 会留下指向构建机的 python 符号链接）。
# PySide6 家族的 wheel 都是 cp310-abi3，一份依赖可供目标机任意 Python 3.10+ 使用。
PYTHON_BIN=""
for candidate in python3.14 python3.13 python3.12 python3.11 python3.10 python3; do
    if command -v "$candidate" >/dev/null 2>&1 && \
       "$candidate" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)'; then
        PYTHON_BIN=$(command -v "$candidate")
        break
    fi
done
if [ -z "$PYTHON_BIN" ]; then
    echo "打包中止：未找到 python3.10+ 解释器" >&2
    exit 1
fi
if ! command -v uv >/dev/null 2>&1; then
    echo "打包中止：需要 uv（uv pip install --target 生成与解释器无关的依赖目录）" >&2
    exit 1
fi
uv pip install --python "$PYTHON_BIN" --target "$INSTALL/deps" --no-compile \
    'PySide6-Essentials==6.11.1' 'PySide6-Addons==6.11.1' 'Pygments>=2.15'
# uv --target 会生成 pyside6-* / pygmentize 等开发期控制台脚本，其 shebang
# 绑定构建机解释器；运行期用不到（qrc 已在源码里编好），直接剔除。
rm -rf "$INSTALL/deps/bin"
# WebEngine 依赖守护：QtWebEngineCore/Widgets 是应用运行必需的模块。
# 版本链陷阱（换机失效根因）：
#   - PySide6 <=6.10.0 只支持 <3.14，与目标机 Python 3.14 冲突；
#   - PySide6 6.12.x 把 WebEngine 拆成独立包 PySide6-WebEngine，单装 addons 会缺模块；
#   - 6.10.1~6.11.1 官方支持 <3.15 且 WebEngine 仍在 addons 里，故锁 6.11.1（abi3，跨 3.10~3.14）。
# 这里显式校验模块到位，缺了就中止，不再让"能装能导入但启动崩溃"混过构建。
if [ ! -f "$INSTALL/deps/PySide6/QtWebEngineCore.abi3.so" ] || \
   [ ! -f "$INSTALL/deps/PySide6/QtWebEngineWidgets.abi3.so" ] || \
   [ ! -f "$INSTALL/deps/PySide6/Qt/libexec/QtWebEngineProcess" ]; then
    echo "打包中止：依赖目录缺 QtWebEngine 模块（Most likely addons 版本选错，见脚本注释）" >&2
    exit 1
fi
# 防回归：依赖目录不得残留绝对符号链接、venv 标记或构建机路径
if find "$INSTALL/deps" -type l -lname '/*' | grep -q .; then
    echo "打包中止：依赖目录含指向构建机的绝对符号链接" >&2
    find "$INSTALL/deps" -type l -lname '/*' -printf '  %p -> %l\n' >&2
    exit 1
fi
if find "$INSTALL/deps" -name '_virtualenv.pth' -o -name 'pyvenv.cfg' | grep -q .; then
    echo "打包中止：依赖目录混入 venv 标记" >&2
    exit 1
fi
if grep -rlE '/home/zhang|/tmp/clipllm02-deb' "$INSTALL/deps" \
        --exclude='*.so' 2>/dev/null | grep -q .; then
    echo "打包中止：依赖目录残留构建机路径" >&2
    grep -rlE '/home/zhang|/tmp/clipllm02-deb' "$INSTALL/deps" --exclude='*.so' 2>/dev/null | head >&2
    exit 1
fi

# 图标（hicolor 各尺寸 + 矢量）
for s in $ICONS; do
    cp "assets/png/${APP}-${s}.png" \
       "${PKGROOT}/usr/share/icons/hicolor/${s}x${s}/apps/${APP}.png"
done
cp assets/icon.svg "${PKGROOT}/usr/share/icons/hicolor/scalable/apps/${APP}.svg"

# 启动器：PYTHONPATH 指向源码 + 依赖目录；解释器用目标机系统 python3
cat > "${PKGROOT}/usr/bin/clipllm02-desktop" <<'EOF'
#!/usr/bin/env bash
export PYTHONPATH="/opt/clipllm02/src:/opt/clipllm02/deps${PYTHONPATH:+:$PYTHONPATH}"
PY=/usr/bin/python3
[ -x "$PY" ] || PY=$(command -v python3)
exec "$PY" -m clipllm02.studio "$@"
EOF
chmod 755 "${PKGROOT}/usr/bin/clipllm02-desktop"

# 诊断入口：桌面点不开时让用户在终端跑一条命令拿到原因
cat > "${PKGROOT}/usr/bin/clipllm02-doctor" <<'EOF'
#!/usr/bin/env bash
export PYTHONPATH="/opt/clipllm02/src:/opt/clipllm02/deps${PYTHONPATH:+:$PYTHONPATH}"
PY=/usr/bin/python3
[ -x "$PY" ] || PY=$(command -v python3)
echo "== 解释器 =="
"$PY" -V || true
echo "== 导入自检 =="
"$PY" -c "import clipllm02, sys; print('ok', clipllm02.__file__)" || true
echo "== 依赖自检 =="
"$PY" -c "import PySide6; print('PySide6', PySide6.__version__)" || true
echo "== WebEngine 自检 =="
"$PY" -c "from PySide6.QtWebEngineCore import QWebEngineUrlRequestInterceptor; from PySide6.QtWebEngineWidgets import QWebEngineView; print('WebEngine OK')" || echo "  !! WebEngine 模块缺失 —— 依赖打包漏了 PySide6-Addons，运行会立即崩溃"
echo "== 应用诊断 =="
exec "$PY" -m clipllm02.studio --doctor
EOF
chmod 755 "${PKGROOT}/usr/bin/clipllm02-doctor"

cat > "${PKGROOT}/DEBIAN/control" <<EOF
Package: ${APP}
Version: ${VERSION}
Architecture: ${ARCH}
Maintainer: you <you@example.com>
Depends: python3 (>= 3.10), libgl1, libxkbcommon0, libegl1
Section: utils
Priority: optional
Description: clip-llm 词典式内容解释（初判 + 大模型请求双层）
 复制或选中内容后自动弹出初判菜单，选择一个查询方式再请求大模型。
EOF

cat > "${PKGROOT}/usr/share/applications/clipllm02.desktop" <<'EOF'
[Desktop Entry]
Type=Application
Name=clip-llm 词典
GenericName=内容解释词典
Comment=复制或选中内容后弹出初判与解释
Exec=clipllm02-desktop
Icon=clipllm02
Terminal=false
Categories=Utility;Education;Qt;
Keywords=dict;dictionary;translate;latex;词典;翻译;
StartupNotify=false
StartupWMClass=clipllm02
EOF

cat > "${PKGROOT}/DEBIAN/postinst" <<'EOF'
#!/bin/sh
# 安装后自检：只提示、不阻断，避免用户装不上或卸不掉
set -e
PY=/usr/bin/python3
[ -x "$PY" ] || PY=$(command -v python3 || true)
if [ -z "$PY" ]; then
    echo "clipllm02: 未找到系统 python3（需 >= 3.10）" >&2
else
    if ! PYTHONPATH=/opt/clipllm02/src:/opt/clipllm02/deps "$PY" \
            -c "import clipllm02, PySide6; from PySide6.QtWebEngineCore import QWebEngineUrlRequestInterceptor" >/dev/null 2>&1; then
        echo "clipllm02: 导入自检失败，请运行 clipllm02-doctor 查看详情" >&2
    fi
fi
command -v gtk-update-icon-cache >/dev/null 2>&1 && \
    gtk-update-icon-cache -q -t /usr/share/icons/hicolor 2>/dev/null || true
command -v update-desktop-database >/dev/null 2>&1 && \
    update-desktop-database -q /usr/share/applications 2>/dev/null || true
exit 0
EOF
chmod 755 "${PKGROOT}/DEBIAN/postinst"

mkdir -p dist
OUT="dist/${APP}_${VERSION}_${ARCH}.deb"
dpkg-deb --build --root-owner-group "$PKGROOT" "$OUT"
echo "产出：$OUT"
