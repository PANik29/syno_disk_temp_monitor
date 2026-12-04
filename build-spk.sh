#!/bin/sh
set -eu
ROOT="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
VERSION="0.2.1-0001"
PACKAGE="DiskTempMonitorDocker"
IMAGE="ghcr.io/panik29/syno-disk-temp-monitor:$VERSION"
OUT="$ROOT/dist"
WORK="$ROOT/.build"
rm -rf "$WORK" "$OUT"
mkdir -p "$WORK/target/web" "$WORK/target/compose" "$WORK/scripts" "$WORK/conf" "$OUT"
cp "$ROOT/app.py" "$WORK/target/app.py"
cp "$ROOT/web/index.html" "$WORK/target/web/index.html"
cp "$ROOT/compose/docker-compose.yaml" "$WORK/target/compose/docker-compose.yaml"
cp "$ROOT/compose/docker-compose.yaml" "$WORK/target/compose/compose.yaml"
printf '%s\n' "$IMAGE" > "$WORK/target/image"
cp "$ROOT/INFO" "$WORK/INFO"
cp "$ROOT/conf/privilege" "$WORK/conf/privilege"
cp "$ROOT/conf/resource" "$WORK/conf/resource"
cp "$ROOT/scripts/postinst" "$WORK/scripts/postinst"
cp "$ROOT/scripts/postuninst" "$WORK/scripts/postuninst"
cp "$ROOT/scripts/start-stop-status" "$WORK/scripts/start-stop-status"
chmod 755 "$WORK/scripts/"*
chmod 644 "$WORK/conf/"*
( cd "$WORK/target" && find . -mindepth 1 -maxdepth 1 -print | sed 's#^\./##' | sort | tar --owner=0 --group=0 --numeric-owner -cf - -T - | gzip -n > "$WORK/package.tgz" )
CHECKSUM="$(md5sum "$WORK/package.tgz" | cut -d' ' -f1)"
printf '\nchecksum="%s"\n' "$CHECKSUM" >> "$WORK/INFO"
( cd "$WORK" && tar --sort=name --owner=0 --group=0 --numeric-owner -cf "$OUT/$PACKAGE-$VERSION.spk" INFO conf scripts package.tgz )
python3 - "$OUT/$PACKAGE-$VERSION.spk" <<'PY'
import sys, tarfile, io
with tarfile.open(sys.argv[1]) as outer:
    names=outer.getnames()
    assert names[:4] == ["INFO","conf","conf/privilege","conf/resource"], names
    info=outer.extractfile("INFO").read().decode()
    assert 'package="DiskTempMonitorDocker"' in info
    assert 'version="0.2.1-0001"' in info
    assert 'os_min_ver="7.2-63134"' in info
    package=outer.extractfile("package.tgz").read()
with tarfile.open(fileobj=io.BytesIO(package),mode="r:gz") as inner:
    names=inner.getnames()
    assert "compose/docker-compose.yaml" in names
    assert "compose/compose.yaml" in names
    assert "app.py" in names and "web/index.html" in names
PY
echo "Created $OUT/$PACKAGE-$VERSION.spk"
