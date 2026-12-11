#!/usr/bin/env bash
# 打包为可跨机安装的 .deb（离线安装到 /opt/clipllm02，依赖目标机系统 python3）。
# 依赖：dpkg-deb；默认从本仓库 .venv 离线复制依赖，无可用 .venv 时才联网（uv）。
#
# 关键约束（三代根因）：
#   1) 绝不能用 `pip install -e`。editable 会把**构建时的临时路径**
#      （/tmp/clipllm02-deb/.../opt/clipllm02）写进 site-packages，
#      装到 /opt/clipllm02 后路径不存在，import clipllm02 必然失败。
#      运行期用 PYTHONPATH 指到 /opt/clipllm02/src，包目录不进 site-packages。
#   2) 绝不能把 venv 整个搬进包。uv venv 的 bin/python 是指向**构建机**绝对路径
#      的符号链接，换台机器即失效。只复制 .venv/site-packages 里的纯依赖目录
#      到普通目录 /opt/clipllm02/deps，启动器用目标机 /usr/bin/python3。
#   3) PySide6 走可用区间 [6.8.3, 6.12)，不写死单一版本：
#      - 下界 6.8.3 = 本仓库 .venv 长期验证可用、本机 Python 3.14 实跑通过；
#      - <=6.10.0 官方只支持 <3.14，与目标机 Python 3.14 冲突；
#      - 6.12.x 把 WebEngine 拆成独立包 PySide6-WebEngine，单装 Addons 会缺模块，
#        且其 GBM/SCANOUT 渲染路径在本机曾 SIGABRT，桌面图标一双击就闪退；
#      - 故上界取 6.12（不含）。区间内任一版本只要过下面的"版本一致 + WebEngine
#        三件套 + 离屏启动冒烟"守卫即可打包，换机器/换 Python 都能复用。
#      - Essentials 单独不含 WebEngine，必须 Essentials + Addons 同版本。
#      wheel 标签 cp310-abi3，一份依赖可跑任意 Python 3.10+。
set -euo pipefail
cd "$(dirname "$0")/.."

APP=clipllm02
VERSION=$(grep '^version' pyproject.toml | head -1 | sed 's/.*"\(.*\)".*/\1/')
ROOT="/tmp/${APP}-deb"
ARCH="$(dpkg --print-architecture)"
PKGROOT="${ROOT}/${APP}_${VERSION}_${ARCH}"
INSTALL="${PKGROOT}/opt/${APP}"
ICONS="16 24 32 48 64 128 256 512"
PYSIDE6_MIN="6.8.3"
PYSIDE6_MAX="6.12.0"

# 目标机解释器（也是构建期守卫用的解释器）：优先高版本，须 >= 3.10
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

# 版本区间判定：6.8.3.140 这类四段号只看前三段；不在区间返回 1
version_in_range() {
    "$PYTHON_BIN" - "$1" "$PYSIDE6_MIN" "$PYSIDE6_MAX" <<'PY' >/dev/null 2>&1
import sys
def parsed(s):
    parts = s.split('.')[:3]
    if len(parts) != 3 or not all(p.isdigit() for p in parts):
        return None
    return tuple(int(p) for p in parts)
v, lo, hi = (parsed(x) for x in sys.argv[1:4])
raise SystemExit(0 if v and lo and hi and lo <= v < hi else 1)
PY
}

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

# 依赖优先从本仓库 .venv 离线复制：挑落在区间内、且 WebEngine 文件齐全的那套。
# 断网可打包，且版本是本机实跑验证过的；找不到才回退到联网按同一区间安装。
VENV_SITE=""
PYSIDE_VER=""
for d in .venv/lib/python*/site-packages; do
    [ -d "$d" ] || continue
    for di in "$d"/PySide6_Essentials-*.dist-info; do
        [ -d "$di" ] || continue
        v=$(basename "$di" | sed 's/^PySide6_Essentials-//; s/\.dist-info$//')
        version_in_range "$v" || continue
        [ -d "$d/PySide6_Addons-${v}.dist-info" ] || continue
        [ -f "$d/PySide6/QtWebEngineCore.abi3.so" ] || continue
        [ -f "$d/PySide6/QtWebEngineWidgets.abi3.so" ] || continue
        VENV_SITE="$d"
        PYSIDE_VER="$v"
    done
done

mkdir -p "$INSTALL/deps"
if [ -n "$VENV_SITE" ]; then
    echo "  离线复用 .venv 依赖（PySide6 ${PYSIDE_VER}，区间 [${PYSIDE6_MIN}, ${PYSIDE6_MAX})）"
    cp -a "$VENV_SITE/PySide6" "$VENV_SITE/shiboken6" "$VENV_SITE/pygments" \
          "$VENV_SITE/PySide6_Essentials-${PYSIDE_VER}.dist-info" \
          "$VENV_SITE/PySide6_Addons-${PYSIDE_VER}.dist-info" \
          "$INSTALL/deps/"
    for pat in shiboken6-*.dist-info [Pp]ygments-*.dist-info; do
        for f in "$VENV_SITE"/$pat; do
            if [ -e "$f" ]; then cp -a "$f" "$INSTALL/deps/"; fi
        done
    done
else
    echo "  未找到区间内的 .venv 依赖，联网按区间 [${PYSIDE6_MIN}, ${PYSIDE6_MAX}) 安装"
    if ! command -v uv >/dev/null 2>&1; then
        echo "打包中止：离线依赖不可用，联网安装需要 uv" >&2
        exit 1
    fi
    uv pip install --python "$PYTHON_BIN" --target "$INSTALL/deps" --no-compile \
        "PySide6-Essentials>=${PYSIDE6_MIN},<${PYSIDE6_MAX}" \
        "PySide6-Addons>=${PYSIDE6_MIN},<${PYSIDE6_MAX}" \
        'Pygments>=2.15'
    # uv --target 会生成 pyside6-* / pygmentize 等控制台脚本，其 shebang
    # 绑定构建机解释器；运行期用不到（qrc 已在源码里编好），直接剔除。
    rm -rf "$INSTALL/deps/bin"
fi

# 守卫一：Essentials 与 Addons 必须同版本，且落在可用区间内
ess=$(find "$INSTALL/deps" -maxdepth 1 -type d -name 'PySide6_Essentials-*.dist-info' | head -1)
add=$(find "$INSTALL/deps" -maxdepth 1 -type d -name 'PySide6_Addons-*.dist-info' | head -1)
if [ -z "$ess" ] || [ -z "$add" ]; then
    echo "打包中止：依赖缺 PySide6 Essentials/Addons 元数据" >&2
    exit 1
fi
ever=$(basename "$ess" | sed 's/^PySide6_Essentials-//; s/\.dist-info$//')
aver=$(basename "$add" | sed 's/^PySide6_Addons-//; s/\.dist-info$//')
if [ "$ever" != "$aver" ] || ! version_in_range "$ever"; then
    echo "打包中止：PySide6 Essentials(${ever})/Addons(${aver}) 版本不一致或不在区间 [${PYSIDE6_MIN}, ${PYSIDE6_MAX})" >&2
    exit 1
fi
echo "  已装 PySide6 ${ever}（WebEngine 三件套 + 离屏冒烟校验中）"

# 守卫二：WebEngine 三件套缺一即中止，不让"能装能导入但启动崩溃"混过构建
if [ ! -f "$INSTALL/deps/PySide6/QtWebEngineCore.abi3.so" ] || \
   [ ! -f "$INSTALL/deps/PySide6/QtWebEngineWidgets.abi3.so" ] || \
   [ ! -f "$INSTALL/deps/PySide6/Qt/libexec/QtWebEngineProcess" ]; then
    echo "打包中止：依赖目录缺 QtWebEngine 模块（Addons 版本/来源不对）" >&2
    exit 1
fi

# 依赖里的 __pycache__ 绑构建机 Python 版本，目标机版本不同会误判；统一剔除
find "$INSTALL/deps" -type d -name __pycache__ -prune -exec rm -rf {} + 2>/dev/null || true
find "$INSTALL/deps" -type f -name '*.pyc' -delete 2>/dev/null || true

# 守卫三：用目标机解释器真创建一次 QWebEngineView（离屏），抓出 SIGABRT/缺库
if ! QT_QPA_PLATFORM=offscreen PYTHONPATH="$INSTALL/deps" "$PYTHON_BIN" \
        -c 'import PySide6; from PySide6.QtWidgets import QApplication; import PySide6.QtWebEngineCore, PySide6.QtWebEngineWidgets, PySide6.QtWebChannel; from PySide6.QtWebEngineWidgets import QWebEngineView; app = QApplication([]); QWebEngineView().setHtml("<h1>ok</h1>"); print("SMOKE_OK", PySide6.__version__)' >/dev/null 2>&1; then
    echo "打包中止：PySide6 ${ever} 无法真机导入/创建 WebEngine 视图（见脚本区间说明）" >&2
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
OUT="dist/${APP}_${VERSION}_${ARCH}.deb"
dpkg-deb --build --root-owner-group "$PKGROOT" "$OUT"
echo "产出：$OUT（PySide6 ${ever}）"
