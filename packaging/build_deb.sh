#!/usr/bin/env bash
#
# Сборка .deb для Mandarin Desktop.
#
#   packaging/build_deb.sh              → packaging/output/mandarin-desktop_1.0.0_amd64.deb
#   OUT_DIR=/tmp/out packaging/build_deb.sh
#   PYTHON=/usr/bin/python3 packaging/build_deb.sh   # если PySide6 стоит системно
#
# Пакет самодостаточный: вместе с кодом кладутся Qt 6 и PySide6 из окружения
# сборки, поэтому на целевой машине не нужны pip-пакеты, но нужны системные
# библиотеки X11/GL (см. Depends в control).
set -euo pipefail

PKG="mandarin-desktop"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VERSION="$(sed -n 's/^__version__ = "\([^"]*\)"/\1/p' "$ROOT/mandarin/__init__.py" | head -n1)"
ARCH="${DEB_ARCH:-amd64}"
OUT="${OUT_DIR:-$ROOT/packaging/output}"
BUILD="$ROOT/build/deb/${PKG}_${VERSION}_${ARCH}"
PREFIX="$BUILD/usr/lib/mandarin-desktop"
LIB="$PREFIX/lib"
APP="$PREFIX/app"

log() { printf '\033[1;33m==>\033[0m %s\n' "$*"; }
die() {
    printf '\033[1;31mОшибка:\033[0m %s\n' "$*" >&2
    exit 1
}

[ -n "$VERSION" ] || die "не удалось определить версию из mandarin/__init__.py"
command -v dpkg-deb >/dev/null 2>&1 || die "нужен dpkg-deb (пакет dpkg)"

PY="${PYTHON:-$ROOT/.venv/bin/python}"
[ -x "$PY" ] || PY="$(command -v python3 || true)"
[ -n "$PY" ] || die "не найден python3"

SITE="$("$PY" -c 'import pathlib, PySide6; print(pathlib.Path(PySide6.__file__).resolve().parent.parent)' 2>/dev/null || true)"
[ -n "$SITE" ] || die "PySide6 не найден: установите его (pip install PySide6) или укажите PYTHON=/usr/bin/python3"
QT="$SITE/PySide6/Qt"
[ -f "$QT/lib/libQt6Core.so.6" ] || die "не найдены библиотеки Qt в $QT/lib"

log "Версия $VERSION, архитектура $ARCH"
log "PySide6 из $SITE"

rm -rf "$BUILD"
mkdir -p "$LIB/PySide6" "$LIB/shiboken6" "$APP" \
    "$BUILD/usr/bin" "$BUILD/usr/share/applications" "$BUILD/usr/share/metainfo" \
    "$BUILD/usr/share/doc/$PKG" "$BUILD/usr/share/man/man1" \
    "$BUILD/DEBIAN"

# --------------------------------------------------------------------------
# Код приложения
# --------------------------------------------------------------------------
log "Копирую код приложения"
cp -a "$ROOT/mandarin" "$APP/mandarin"
find "$APP" -name '__pycache__' -type d -prune -exec rm -rf {} + 2>/dev/null || true
find "$APP" -name '*.py[co]' -delete 2>/dev/null || true

# --------------------------------------------------------------------------
# PySide6: python-модули
# --------------------------------------------------------------------------
log "Копирую Python-модули PySide6"
for file in __init__.py _config.py _git_pyside_version.py; do
    [ -f "$SITE/PySide6/$file" ] && install -m 644 "$SITE/PySide6/$file" "$LIB/PySide6/$file"
done
cp -a "$SITE/PySide6/support" "$LIB/PySide6/support"

for module in QtCore QtGui QtWidgets QtNetwork QtSvg QtWebSockets; do
    [ -f "$SITE/PySide6/$module.abi3.so" ] || die "нет модуля $module.abi3.so"
    install -m 755 "$SITE/PySide6/$module.abi3.so" "$LIB/PySide6/$module.abi3.so"
done
install -m 755 "$SITE/PySide6/libpyside6.abi3.so.6.12" "$LIB/PySide6/libpyside6.abi3.so.6.12"

for file in __init__.py _config.py _git_shiboken_module_version.py; do
    [ -f "$SITE/shiboken6/$file" ] && install -m 644 "$SITE/shiboken6/$file" "$LIB/shiboken6/$file"
done
install -m 755 "$SITE/shiboken6/Shiboken.abi3.so" "$LIB/shiboken6/Shiboken.abi3.so"
install -m 755 "$SITE"/shiboken6/libshiboken6.abi3.so.* "$LIB/shiboken6/"

# --------------------------------------------------------------------------
# Qt: библиотеки и плагины (замыкание по ldd)
# --------------------------------------------------------------------------
mkdir -p "$LIB/PySide6/Qt/lib" "$LIB/PySide6/Qt/plugins" "$LIB/PySide6/Qt/translations"

declare -A COPIED_LIBS=()

copy_qt_deps() {
    local file="$1" name
    while IFS= read -r name; do
        [ -n "$name" ] || continue
        [ -f "$QT/lib/$name" ] || continue
        if [ -z "${COPIED_LIBS[$name]:-}" ]; then
            COPIED_LIBS[$name]=1
            install -m 644 "$QT/lib/$name" "$LIB/PySide6/Qt/lib/$name"
            copy_qt_deps "$QT/lib/$name"
        fi
    done < <(readelf -d "$file" 2>/dev/null | sed -n 's/.*(NEEDED).*\[\(.*\)\]/\1/p')
}

log "Собираю библиотеки Qt по зависимостям"
for module in QtCore QtGui QtWidgets QtNetwork QtSvg QtWebSockets; do
    copy_qt_deps "$SITE/PySide6/$module.abi3.so"
done
copy_qt_deps "$SITE/shiboken6/Shiboken.abi3.so"

copy_plugin() {
    local relative="$1"
    local source="$QT/plugins/$relative"
    local target="$LIB/PySide6/Qt/plugins/$relative"
    [ -f "$source" ] || return 0
    mkdir -p "$(dirname "$target")"
    install -m 755 "$source" "$target"
    copy_qt_deps "$source"
}

log "Копирую плагины Qt"
for plugin in \
    platforms/libqxcb.so \
    platforms/libqoffscreen.so \
    platforms/libqminimal.so \
    platforms/libqwayland.so \
    xcbglintegrations/libqxcb-glx-integration.so \
    xcbglintegrations/libqxcb-egl-integration.so \
    imageformats/libqjpeg.so \
    imageformats/libqsvg.so \
    imageformats/libqico.so \
    imageformats/libqgif.so \
    iconengines/libqsvgicon.so \
    platforminputcontexts/libcomposeplatforminputcontextplugin.so \
    platforminputcontexts/libibusplatforminputcontextplugin.so \
    platformthemes/libqxdgdesktopportal.so; do
    copy_plugin "$plugin"
done
for wayland_plugin in \
    wayland-graphics-integration-client/libqt-plugin-wayland-egl.so \
    wayland-graphics-integration-client/libshm-emulation-server.so \
    wayland-shell-integration/libfullscreen-shell-v1.so \
    wayland-shell-integration/libivi-shell.so \
    wayland-shell-integration/libqt-shell.so \
    wayland-shell-integration/libwl-shell-plugin.so \
    wayland-shell-integration/libxdg-shell.so; do
    copy_plugin "$wayland_plugin"
done
for tls_plugin in "$QT"/plugins/tls/*.so; do
    [ -e "$tls_plugin" ] || continue
    copy_plugin "tls/$(basename "$tls_plugin")"
done

for translation in qtbase_ru.qm qt_ru.qm; do
    [ -f "$QT/translations/$translation" ] \
        && install -m 644 "$QT/translations/$translation" "$LIB/PySide6/Qt/translations/$translation"
done

# --------------------------------------------------------------------------
# Запуск, меню, иконки, шрифты, документация
# --------------------------------------------------------------------------
log "Копирую launcher и ярлык"
install -m 755 "$ROOT/packaging/mandarin-desktop" "$BUILD/usr/bin/mandarin-desktop"
install -m 644 "$ROOT/packaging/mandarin-desktop.desktop" \
    "$BUILD/usr/share/applications/mandarin-desktop.desktop"
install -m 644 "$ROOT/packaging/mandarin-desktop.metainfo.xml" \
    "$BUILD/usr/share/metainfo/mandarin-desktop.metainfo.xml"
gzip -9nc "$ROOT/packaging/mandarin-desktop.1" > "$BUILD/usr/share/man/man1/mandarin-desktop.1.gz"
chmod 644 "$BUILD/usr/share/man/man1/mandarin-desktop.1.gz"

log "Рисую иконки"
EXTRA_LIBS=""
[ -d /tmp/stublibs ] && EXTRA_LIBS="/tmp/stublibs"
LD_LIBRARY_PATH="$EXTRA_LIBS${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}" \
QT_QPA_PLATFORM=offscreen \
PYTHONPATH="$ROOT" \
"$PY" - "$BUILD" <<'PY'
import pathlib
import sys

from PySide6.QtGui import QGuiApplication

app = QGuiApplication([])
from mandarin.ui import icons  # noqa: E402

root = pathlib.Path(sys.argv[1])
for size in (16, 24, 32, 48, 64, 128, 256, 512):
    target = root / "usr/share/icons/hicolor" / f"{size}x{size}" / "apps"
    target.mkdir(parents=True, exist_ok=True)
    icons.logo_pixmap(size, dpr=1).save(str(target / "mandarin-desktop.png"), "PNG")

pixmaps = root / "usr/share/pixmaps"
pixmaps.mkdir(parents=True, exist_ok=True)
icons.logo_pixmap(256, dpr=1).save(str(pixmaps / "mandarin-desktop.png"), "PNG")
PY

log "Копирую шрифты Inter"
install -d "$BUILD/usr/share/fonts/truetype/inter"
for font in "$ROOT"/packaging/fonts/Inter-*.ttf; do
    install -m 644 "$font" "$BUILD/usr/share/fonts/truetype/inter/$(basename "$font")"
done

# Чистим байткод, попавший вместе с пакетами PySide6
find "$BUILD" -name '__pycache__' -type d -prune -exec rm -rf {} + 2>/dev/null || true
find "$BUILD" -name '*.py[co]' -delete 2>/dev/null || true

install -m 644 "$ROOT/packaging/copyright" "$BUILD/usr/share/doc/$PKG/copyright"
install -m 644 "$ROOT/packaging/licenses/Inter-OFL.txt" "$BUILD/usr/share/doc/$PKG/Inter-OFL.txt"
install -m 644 "$ROOT/README.md" "$BUILD/usr/share/doc/$PKG/README.md"
gzip -9n "$BUILD/usr/share/doc/$PKG/README.md"

{
    printf '%s (%s) unstable; urgency=medium\n\n' "$PKG" "$VERSION"
    printf '  * Сборка Mandarin Desktop: клиент CLEMA 2.0 на Python и Qt 6,\n'
    printf '    встроенные Qt 6.12 и PySide6 6.12, демо-режим и 40 тестов.\n\n'
    printf ' -- Mandarin Desktop contributors <vetos26@users.noreply.github.com>  %s\n' \
        "Tue, 16 Dec 2026 00:00:00 +0000"
} > "$BUILD/usr/share/doc/$PKG/changelog.Debian"
gzip -9n "$BUILD/usr/share/doc/$PKG/changelog.Debian"
chmod 644 "$BUILD/usr/share/doc/$PKG/"*

# --------------------------------------------------------------------------
# Управляющая информация
# --------------------------------------------------------------------------
log "Готовлю DEBIAN/"
INSTALLED_SIZE="$(du -sk --exclude=DEBIAN "$BUILD" | cut -f1)"
sed -e "s|@VERSION@|$VERSION|g" \
    -e "s|@ARCH@|$ARCH|g" \
    -e "s|@INSTALLED_SIZE@|$INSTALLED_SIZE|g" \
    "$ROOT/packaging/control.in" > "$BUILD/DEBIAN/control"
chmod 644 "$BUILD/DEBIAN/control"

install -m 755 "$ROOT/packaging/postinst" "$BUILD/DEBIAN/postinst"
install -m 755 "$ROOT/packaging/postrm" "$BUILD/DEBIAN/postrm"

(
    cd "$BUILD"
    find . -path ./DEBIAN -prune -o -type f -printf '%P\0' \
        | sort -z | xargs -0 -r md5sum
) > "$BUILD/DEBIAN/md5sums"
chmod 644 "$BUILD/DEBIAN/md5sums"

# --------------------------------------------------------------------------
# Сборка
# --------------------------------------------------------------------------
mkdir -p "$OUT"
DEB="$OUT/${PKG}_${VERSION}_${ARCH}.deb"
rm -f "$DEB"
log "dpkg-deb --build"
dpkg-deb --root-owner-group -Zxz -z6 --build "$BUILD" "$DEB" >/dev/null

log "Готово: $DEB ($(du -h "$DEB" | cut -f1))"
dpkg-deb --info "$DEB" | sed 's/^/    /'
