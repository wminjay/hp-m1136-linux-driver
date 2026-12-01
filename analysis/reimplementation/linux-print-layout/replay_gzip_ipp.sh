#!/bin/sh
set -eu

repo=$(git rev-parse --show-toplevel)
lab="$repo/analysis/reimplementation/linux-print-layout"
image=${M1136_LAYOUT_IMAGE:-m1136-ipp-layout-native-env:local}
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT

mkdir -p "$stage/source/tools"
cp "$repo/tools/print_jbig_decode_reference.c" "$stage/source/tools/"
cp "$repo/analysis/reference-source/jbigkit-2.2/jbigkit-2.2.tar.gz" "$stage/source/"
cp "$lab/verify.py" "$lab/verify_gzip_ipp.py" "$lab/raw_ipp.py" "$stage/"
sed 's/^probe=verify\.py$/probe=verify_gzip_ipp.py/' "$lab/lab.sh" > "$stage/lab.sh"
python3 "$repo/tools/build_m1136_linux_deb.py" --source-output "$stage/candidate.tar.gz" \
    --version 0.1.0~gzipreplay --epoch 1795996800
limactl shell default -- nerdctl image inspect "$image" --format '{{.Id}} {{.Architecture}}'

# Reuse the harness's real scheduler, native filter and file-only backend.
COPYFILE_DISABLE=1 tar --format=ustar -cf "$stage/replay.tar" -C "$stage" \
    source verify.py verify_gzip_ipp.py raw_ipp.py lab.sh candidate.tar.gz
limactl shell default -- nerdctl run --rm --pull=never --network none -i \
    -e M1136_ISOLATED_AUDIT=1 -e M1136_LAYOUT_NATIVE_RANGES=1 -e M1136_LAYOUT_PDF_STDIN=0 \
    "$image" sh -ec '
        test ! -e /dev/bus/usb
        dpkg -S /usr/lib/cups/filter/gziptoany
        mkdir -p /tmp/m1136-layout
        cd /tmp/m1136-layout
        tar -xf -
        mkdir candidate
        tar -xf candidate.tar.gz --strip-components=1 -C candidate
        # Exercise package assembly on the container architecture. The target
        # CLI still requires armhf, and no package is installed.
        PYTHONPATH=candidate python3 -c '"'"'
from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess
from tools.build_m1136_linux_deb import build

arch = subprocess.check_output(["dpkg", "--print-architecture"], text=True).strip()
with TemporaryDirectory() as temp:
    build(Path(temp), Path.cwd() / "candidate.deb", "0.1.0~gzipreplay", arch, "cc", [], 1795996800)
'"'"'
        dpkg-deb -x candidate.deb package
        export M1136_LAYOUT_PACKAGE_ROOT="$PWD/package"
        ln -s "$M1136_LAYOUT_PACKAGE_ROOT/usr/lib/m1136-independent/driver_reimplementation" source/
        exec sh lab.sh
    ' < "$stage/replay.tar"
