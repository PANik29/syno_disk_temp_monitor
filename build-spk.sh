#!/bin/sh
set -eu
ROOT="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
VERSION="0.2.0-0002"
OUT="$ROOT/dist"
WORK="$ROOT/.build"
rm -rf "$WORK" "$OUT"
mkdir -p "$WORK/payload/web" "$WORK/spk/scripts" "$WORK/spk/conf" "$OUT"
cp "$ROOT/app.py" "$WORK/payload/app.py"
cp "$ROOT/web/index.html" "$WORK/payload/web/index.html"
chmod 755 "$WORK/payload/app.py"
tar -czf "$WORK/spk/package.tgz" -C "$WORK/payload" .
cp "$ROOT/INFO" "$WORK/spk/INFO"
cp "$ROOT/conf/privilege" "$WORK/spk/conf/privilege"
cp "$ROOT/scripts/start-stop-status" "$WORK/spk/scripts/start-stop-status"
cp "$ROOT/scripts/postinst" "$WORK/spk/scripts/postinst"
cp "$ROOT/scripts/postuninst" "$WORK/spk/scripts/postuninst"
chmod 755 "$WORK/spk/scripts/"*
# DSM expects the SPK archive entries to be rooted with ./ (not bare INFO).
tar -cf "$OUT/DiskTempMonitor-$VERSION.spk" -C "$WORK/spk" ./INFO ./package.tgz ./scripts ./conf
# Basic structural validation before publishing the package.
tar -tf "$OUT/DiskTempMonitor-$VERSION.spk" | grep -Fx './INFO' >/dev/null
tar -tf "$OUT/DiskTempMonitor-$VERSION.spk" | grep -Fx './package.tgz' >/dev/null
tar -tzf "$WORK/spk/package.tgz" >/dev/null
echo "Created and validated $OUT/DiskTempMonitor-$VERSION.spk"
