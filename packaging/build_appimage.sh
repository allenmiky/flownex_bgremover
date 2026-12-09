#!/usr/bin/env bash
# build_appimage.sh - wrap the PyInstaller build into a Linux AppImage.
#
# Run from anywhere; the script cd's to the repo root:
#     VERSION=0.1.0 bash packaging/build_appimage.sh
#
# Requirements: python + requirements-build.txt installed, curl, squashfs-tools.
# On Ubuntu: sudo apt install squashfs-tools
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

VERSION="${VERSION:-0.1.0}"
ARCH="${ARCH:-x86_64}"
OUT="Flownex-${VERSION}-${ARCH}.AppImage"
TOOLS="$ROOT/.appimage-tools"

echo "==> 1/3 PyInstaller onedir build"
python -m PyInstaller --noconfirm --clean Flownex.spec

echo "==> 2/3 Assembling AppDir"
rm -rf AppDir
mkdir -p "AppDir/usr/bin/flownex" \
         "AppDir/usr/share/applications" \
         "AppDir/usr/share/icons/hicolor/256x256/apps"

# Whole onedir build goes inside the AppImage.
cp -a dist/Flownex/. "AppDir/usr/bin/flownex/"

install -m 644 packaging/flownex.desktop "AppDir/flownex.desktop"
install -m 644 packaging/flownex.desktop "AppDir/usr/share/applications/flownex.desktop"
install -m 644 packaging/flownex.png "AppDir/flownex.png"
install -m 644 packaging/flownex.png "AppDir/usr/share/icons/hicolor/256x256/apps/flownex.png"
install -m 755 packaging/AppRun "AppDir/AppRun"

echo "==> 3/3 appimagetool"
mkdir -p "$TOOLS"
if [ ! -x "$TOOLS/appimagetool" ]; then
    curl -L --fail -o "$TOOLS/appimagetool" \
        "https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-${ARCH}.AppImage"
    chmod +x "$TOOLS/appimagetool"
fi

# appimagetool tries to download its runtime itself, but GitHub answers that
# request with a redirect that it does not follow. Fetch the runtime once and
# pass it explicitly instead.
RUNTIME="$TOOLS/runtime-${ARCH}"
if [ ! -f "$RUNTIME" ]; then
    curl -L --fail -o "$RUNTIME" \
        "https://github.com/AppImage/type2-runtime/releases/download/continuous/runtime-${ARCH}"
    chmod +x "$RUNTIME"
fi

# --appimage-extract-and-run also lets appimagetool work without FUSE.
ARCH="$ARCH" "$TOOLS/appimagetool" --appimage-extract-and-run \
    --no-appstream --runtime-file "$RUNTIME" AppDir "$OUT"

echo "==> Done: $OUT ($(du -h "$OUT" | cut -f1))"
echo "Test it with:  chmod +x $OUT && ./$OUT"
