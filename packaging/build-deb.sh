#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Copyright 2026 Zevonix LLC
#
# Build dist/zevonix-remote_<version>_all.deb. Needs only dpkg-deb (and gzip).
# Usage: packaging/build-deb.sh
set -euo pipefail
umask 022

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
VERSION="$(python3 -c 'import re,sys; print(re.search(r"__version__ = \"([^\"]+)\"", open(sys.argv[1]).read()).group(1))' "$ROOT/zvxremote/__init__.py")"
PKG=zevonix-remote
MAINTAINER="${DEB_MAINTAINER:-Zevonix LLC <pdomingues@zevonix.com>}"
DATE="$(date -R -u -d "@${SOURCE_DATE_EPOCH:-$(git -C "$ROOT" log -1 --format=%ct 2>/dev/null || date +%s)}")"
BUILD="$(mktemp -d)"
trap 'rm -rf "$BUILD"' EXIT
D="$BUILD/$PKG"

install -d "$D/DEBIAN" "$D/usr/bin" "$D/usr/lib/$PKG/zvxremote/assets" \
  "$D/usr/share/applications" "$D/usr/share/mime/packages" "$D/usr/share/metainfo" \
  "$D/usr/share/man/man1" "$D/usr/share/doc/$PKG"

# Application code (no __pycache__) and branding assets
install -m 644 "$ROOT"/zvxremote/*.py "$D/usr/lib/$PKG/zvxremote/"
install -m 644 "$ROOT"/zvxremote/assets/*.png "$D/usr/lib/$PKG/zvxremote/assets/"

cat > "$D/usr/bin/zvxremote" <<EOF
#!/bin/sh
exec /usr/bin/python3 -P -c 'import sys; sys.path.insert(0, "/usr/lib/$PKG"); from zvxremote.__main__ import main; sys.exit(main())' "\$@"
EOF
chmod 755 "$D/usr/bin/zvxremote"

install -m 644 "$ROOT/packaging/zevonix-remote.desktop" "$D/usr/share/applications/"
install -m 644 "$ROOT/packaging/zevonix-remote-mime.xml" "$D/usr/share/mime/packages/zevonix-remote.xml"
install -m 644 "$ROOT/packaging/cloud.zevonix.remote.metainfo.xml" "$D/usr/share/metainfo/"
gzip -9n -c "$ROOT/packaging/zvxremote.1" > "$D/usr/share/man/man1/zvxremote.1.gz"
chmod 644 "$D/usr/share/man/man1/zvxremote.1.gz"
for s in 16 24 32 48 64 128 256; do
  install -d "$D/usr/share/icons/hicolor/${s}x${s}/apps" "$D/usr/share/icons/hicolor/${s}x${s}/mimetypes"
  install -m 644 "$ROOT/zvxremote/assets/icon-$s.png" "$D/usr/share/icons/hicolor/${s}x${s}/apps/zevonix-remote.png"
  install -m 644 "$ROOT/zvxremote/assets/icon-$s.png" "$D/usr/share/icons/hicolor/${s}x${s}/mimetypes/application-x-rdp.png"
done

# Documentation: Debian copyright file (code Apache-2.0, branding reserved) and changelog
install -m 644 "$ROOT/packaging/debian/copyright" "$D/usr/share/doc/$PKG/copyright"
printf '%s (%s) stable; urgency=medium\n\n  * Release %s. See https://github.com/zevonixit/zevonix-remote/releases\n\n -- %s  %s\n' \
  "$PKG" "$VERSION" "$VERSION" "$MAINTAINER" "$DATE" | gzip -9n > "$D/usr/share/doc/$PKG/changelog.gz"
chmod 644 "$D/usr/share/doc/$PKG/changelog.gz"

SIZE="$(du -sk --exclude=DEBIAN "$D" | cut -f1)"
cat > "$D/DEBIAN/control" <<EOF
Package: $PKG
Version: $VERSION
Section: net
Priority: optional
Architecture: all
Maintainer: $MAINTAINER
Installed-Size: $SIZE
Depends: python3 (>= 3.10), python3-pyside6.qtcore, python3-pyside6.qtgui, python3-pyside6.qtwidgets, python3-keyring, freerdp3-x11 | freerdp-x11 (>= 3.0), xdg-utils
Recommends: xdotool
Homepage: https://zevonix.cloud
Description: Windows-style Remote Desktop Connection for .rdp files
 Zevonix Remote Connection opens Remote Desktop (.rdp) connection files the
 way Windows Remote Desktop Connection does, using FreeRDP 3 for the session.
 It supports RD Gateway access tokens, waits for a fresh file when a portal
 file has expired, saves passwords in the system keyring, and shows clear
 error messages.
EOF

mkdir -p "$ROOT/dist"
OUT="$ROOT/dist/${PKG}_${VERSION}_all.deb"
dpkg-deb --root-owner-group -Zxz --build "$D" "$OUT" >/dev/null
echo "$OUT"
