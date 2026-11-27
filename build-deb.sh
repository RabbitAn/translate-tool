#!/bin/bash
# 打包成 .deb：./build-deb.sh [版本号]   产物在 dist/
set -euo pipefail
cd "$(dirname "$0")"
VER="${1:-1.0.1}"
PKG="translate-tool_${VER}_all"
ROOT="build/$PKG"

rm -rf build "dist/$PKG.deb"
mkdir -p "$ROOT"/DEBIAN \
         "$ROOT"/usr/bin "$ROOT"/usr/lib/translate-tool \
         "$ROOT"/usr/share/applications \
         "$ROOT"/usr/share/icons/hicolor/scalable/apps \
         "$ROOT"/usr/share/doc/translate-tool \
         "$ROOT"/etc/xdg/autostart

install -m 755 translator.py                  "$ROOT/usr/lib/translate-tool/translator.py"
install -m 755 packaging/hotkeys-hook         "$ROOT/usr/lib/translate-tool/hotkeys-hook"
install -m 755 packaging/translate-tool       "$ROOT/usr/bin/translate-tool"
install -m 644 packaging/translate-tool.desktop "$ROOT/usr/share/applications/translate-tool.desktop"
install -m 644 packaging/autostart.desktop    "$ROOT/etc/xdg/autostart/translate-tool.desktop"
install -m 644 packaging/translate-tool.svg   "$ROOT/usr/share/icons/hicolor/scalable/apps/translate-tool.svg"
install -m 644 README.md                      "$ROOT/usr/share/doc/translate-tool/README.md"
install -m 644 LICENSE                        "$ROOT/usr/share/doc/translate-tool/copyright"
gzip -9n -c packaging/changelog > "$ROOT/usr/share/doc/translate-tool/changelog.Debian.gz"
chmod 644 "$ROOT/usr/share/doc/translate-tool/changelog.Debian.gz"

SIZE=$(du -sk --exclude=DEBIAN "$ROOT" | cut -f1)
sed -e "s/@VERSION@/$VER/" -e "s/@SIZE@/$SIZE/" packaging/control > "$ROOT/DEBIAN/control"
install -m 755 packaging/postinst "$ROOT/DEBIAN/postinst"
install -m 755 packaging/prerm    "$ROOT/DEBIAN/prerm"

dpkg-deb --root-owner-group -Zxz --build "$ROOT" "dist/$PKG.deb" >/dev/null
echo "已生成：dist/$PKG.deb"
ls -lh "dist/$PKG.deb" | awk '{print "大小：" $5}'
