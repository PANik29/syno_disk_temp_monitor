#!/bin/sh
set -eu
ROOT="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
VERSION="0.2.0-0015"
OUT="$ROOT/dist"
WORK="$ROOT/.build"
rm -rf "$WORK" "$OUT"
mkdir -p "$WORK/payload/web" "$WORK/spk/scripts" "$WORK/spk/conf" "$OUT"
cp "$ROOT/app.py" "$WORK/payload/app.py"
cp "$ROOT/web/index.html" "$WORK/payload/web/index.html"
chmod 755 "$WORK/payload/app.py"
# Synology packages are built with root-owned entries, even when CI runs as uid 1001.
tar --owner=0 --group=0 --numeric-owner -czf "$WORK/spk/package.tgz" -C "$WORK/payload" .
cp "$ROOT/INFO" "$WORK/spk/INFO"
cp "$ROOT/conf/privilege" "$WORK/spk/conf/privilege"
cp "$ROOT/scripts/start-stop-status" "$WORK/spk/scripts/start-stop-status"
cp "$ROOT/scripts/postinst" "$WORK/spk/scripts/postinst"
cp "$ROOT/scripts/postuninst" "$WORK/spk/scripts/postuninst"
chmod 755 "$WORK/spk/scripts/"*
# INFO must be the first SPK member; normalize all archive owners to root:root.
tar --format=ustar --owner=0 --group=0 --numeric-owner -cf "$OUT/DiskTempMonitor-$VERSION.spk" -C "$WORK/spk" ./INFO ./package.tgz ./scripts ./conf
test "$(tar -tf "$OUT/DiskTempMonitor-$VERSION.spk" | head -n 1)" = "./INFO"
tar -tf "$OUT/DiskTempMonitor-$VERSION.spk" | grep -Fx './package.tgz' >/dev/null
grep -Fx 'version="0.2.0-0015"' "$WORK/spk/INFO" >/dev/null
grep -Fx 'os_min_ver="7.0-40000"' "$WORK/spk/INFO" >/dev/null
tar -tzf "$WORK/spk/package.tgz" >/dev/null
python3 - "$OUT/DiskTempMonitor-$VERSION.spk" "$WORK/spk/package.tgz" <<'PY'
import sys, tarfile
for path, mode in ((sys.argv[1], "r:"), (sys.argv[2], "r:gz")):
    with tarfile.open(path, mode) as archive:
        bad = [(m.name, m.uid, m.gid) for m in archive.getmembers()
               if m.uid != 0 or m.gid != 0]
        if bad:
            raise SystemExit(f"non-root archive ownership in {path}: {bad}")
PY
echo "Created and validated $OUT/DiskTempMonitor-$VERSION.spk"
