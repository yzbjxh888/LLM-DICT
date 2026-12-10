#!/usr/bin/env bash
# 打包为可跨机安装的 .deb（离线安装到 /opt/clipllm02，依赖目标机系统 python3）。
# 依赖：dpkg-deb；依赖包从本仓库 .venv 复制（离线构建，不访问 PyPI）。
#
# 关键约束（三代根因）：
#   1) 绝不能用 `pip install -e`。editable 会把**构建时的临时路径**
#      （/tmp/clipllm02-deb/.../opt/clipllm02）写进 site-packages，
#      装到 /opt/clipllm02 后路径不存在，import clipllm02 必然失败。
#      运行期用 PYTHONPATH 指到 /opt/clipllm02/src，包目录不进 site-packages。
#   2) 绝不能把 venv 整个搬进包。uv venv 的 bin/python 是指向**构建机**绝对路径
#      的符号链接，换台机器即失效。只复制 .venv/site-packages 里的纯依赖目录
#      到普通目录 /opt/clipllm02/deps，启动器用目标机 /usr/bin/python3。
#   3) PySide6 必须钉死 6.8.3（= 本仓库 .venv 已长期验证可用的那套）。
#      放开成 >=6.8 会解析到 6.12.1，其 GBM/SCANOUT 渲染路径在这台机器上
#      SIGABRT，桌面图标一双击就闪退。Essentials 单独不含 WebEngine，
#      必须是 Essentials + Addons（Addons 才带 QtWebEngine*）。
#      wheel 标签 cp39-abi3-manylinux_2_28，目标机需 Python >= 3.10。
set -euo pipefail
cd "$(dirname "$0")/.."

APP=clipllm02
VERSION=$(grep '^version' pyproject.toml | head -1 | sed 's/.*"\(.*\)".*/\1/')
ROOT="/tmp/${APP}-deb"
PKGROOT="${ROOT}/${APP}_${VERSION}_amd64"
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
cp pyproject.toml README.md "$INSTALL"/
# 发布前保险：用户配置不在包里，但若源码混进真实密钥就直接中止打包
if grep -rEl 'sk-[A-Za-z0-9_-]{16,}|AKIA[0-9A-Z]{12,}' \
        "$INSTALL/src" "$INSTALL/spec" "$INSTALL/README.md" >/dev/null 2>&1; then
    echo "打包中止：源码中发现疑似 API 密钥，请先清除再打包" >&2
    exit 1
fi
# 源码是唯一真源：不带构建机上的字节码，避免排错时路径指向临时目录
find "$INSTALL/src" -type d -name __pycache__ -prune -exec rm -rf {} + 2>/dev/null || true
find "$INSTALL/src" -type f -name '*.pyc' -delete 2>/dev/null || true

# 依赖从本仓库 .venv 复制（已验证 6.8.3 + WebEngine），绝不联网、绝不建 venv。
# 只复制纯依赖目录，不复制 venv 的 bin/python（那个符号链接绑构建机路径）。
VENV_SITE=""
for d in .venv/lib/python*/site-packages; do
    if [ -d "$d/PySide6" ] && [ -d "$d/PySide6_Addons-6.8.3.dist-info" ] \
       && [ -d "$d/PySide6_Essentials-6.8.3.dist-info" ]; then
        VENV_SITE="$d"
        break
    fi
done
if [ -z "$VENV_SITE" ]; then
    echo "打包中止：未找到含 PySide6 6.8.3（Essentials+Addons）的 .venv/site-packages" >&2
    exit 1
fi
mkdir -p "$INSTALL/deps"
cp -a "$VENV_SITE/PySide6" "$VENV_SITE/shiboken6" "$VENV_SITE/pygments" \
      "$VENV_SITE/PySide6_Essentials-6.8.3.dist-info" \
      "$VENV_SITE/PySide6_Addons-6.8.3.dist-info" \
      "$VENV_SITE/shiboken6-6.8.3.dist-info" \
      "$VENV_SITE/pygments-2.21.0.dist-info" \
      "$INSTALL/deps/"
# 版本闸门：绝不让 6.9+ 混进来（它的 GBM/SCANOUT 路径在本机 SIGABRT）
if grep -rqiE '^Version: 6\.(9|1[0-9])' "$INSTALL/deps"/*.dist-info/METADATA 2>/dev/null; then
    echo "打包中止：依赖目录混入 PySide6 >= 6.9（本机渲染不兼容）" >&2
    exit 1
fi
# 构建期自检：必须能 import 真实启动路径用到的全部 WebEngine 模块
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
if ! PYTHONPATH="$INSTALL/deps" "$PYTHON_BIN" \
        -c 'import PySide6; assert PySide6.__version__ == "6.8.3"; import PySide6.QtWebEngineCore, PySide6.QtWebEngineWidgets, PySide6.QtWebChannel' >/dev/null 2>&1; then
    echo "打包中止：依赖不是 PySide6 6.8.3 或缺 QtWebEngine 模块" >&2
    exit 1
fi
# 依赖里的 __pycache__ 绑构建机 Python 版本，目标机版本不同会误判；统一剔除。
find "$INSTALL/deps" -type d -name __pycache__ -prune -exec rm -rf {} + 2>/dev/null || true
find "$INSTALL/deps" -type f -name '*.pyc' -delete 2>/dev/null || true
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
        --exclude='*.so' --exclude='*.pyc' 2>/dev/null | grep -q .; then
    echo "打包中止：依赖目录残留构建机路径" >&2
    grep -rlE '/home/zhang|/tmp/clipllm02-deb' "$INSTALL/deps" --exclude='*.so' --exclude='*.pyc' 2>/dev/null | head >&2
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
echo "== 应用诊断 =="
exec "$PY" -m clipllm02.studio --doctor
EOF
chmod 755 "${PKGROOT}/usr/bin/clipllm02-doctor"

cat > "${PKGROOT}/DEBIAN/control" <<EOF
Package: ${APP}
Version: ${VERSION}
Architecture: amd64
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
            -c "import clipllm02, PySide6.QtWebEngineCore, PySide6.QtWebEngineWidgets" >/dev/null 2>&1; then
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
OUT="dist/${APP}_${VERSION}_amd64.deb"
dpkg-deb --build --root-owner-group "$PKGROOT" "$OUT"
echo "产出：$OUT"
