#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-or-later
# Use a reviewed driver package for one legacy-target recovery window, not installation.
set -eu
umask 077
export LC_ALL=C
if [ "$#" != 5 ]; then
    echo "Usage: $0 --check|--restore-legacy DRIVER.deb DRIVER_SHA256 root-control CHILD_SHA256" >&2
    exit 2
fi
mode=$1
case "$mode" in
    --check|--restore-legacy) ;;
    *) echo 'Choose --check or explicitly authorize --restore-legacy.' >&2; exit 2 ;;
esac
require_pin() {
    case "$1" in
        ''|*[!0-9a-f]*) return 1 ;;
    esac
    test "${#1}" = 64
}
if ! require_pin "$3" || ! require_pin "$5"; then
    echo 'Expected lowercase SHA-256 for both the package and the child receipt.' >&2
    exit 2
fi
test "$(id -u)" = 0
test "$(uname -n)" = printpi
test "$(uname -m)" = armv6l
test "$(dpkg --print-architecture)" = armhf
bundle=$(realpath -e -- "$2")
control=$(realpath -e -- "$4")
test "${control##*/}" = root-control
work=$(mktemp -d /var/tmp/m1136-staged-recovery.XXXXXX)
# Keep the root-owned stage until the transient unit is known to be finished.
# A lost client session does not prove the unit stopped; never auto-delete it.
chmod 0755 "$work"
install -m 0600 -- "$bundle" "$work/candidate.deb"
printf '%s  %s\n' "$3" "$work/candidate.deb" | sha256sum -c -
test "$(dpkg-deb -f "$work/candidate.deb" Package)" = m1136-independent
test "$(dpkg-deb -f "$work/candidate.deb" Architecture)" = armhf
stage=$work/unpacked
dpkg-deb --raw-extract "$work/candidate.deb" "$stage"
chmod 0755 "$stage"
(cd "$stage"; md5sum -c --strict --quiet DEBIAN/md5sums)
recover=$stage/usr/sbin/m1136-usb-recover
test ! -L "$recover"
test -x "$recover"
runtime=/usr/lib/m1136-independent
unit=${work##*/}.service
printf 'Recovery stage: %s; unit: %s; mode: %s\n' "$stage" "$unit" "$mode"
# Deliberately not PrivateDevices: the actual restore needs the USB node.
# Separate mount namespace, read-only package runtime, no persistent bind,
# and no scanner or printer traffic from the preflight invocation.
systemd-run --wait --pipe --collect --unit="$unit" --property=PrivateNetwork=yes \
    --property=WorkingDirectory=/ --property=RuntimeMaxSec=480 \
    --property="BindReadOnlyPaths=$stage$runtime:$runtime" \
    /bin/sh -eu -c '
        recover=$1; control=$2; digest=$3; mode=$4
        /usr/bin/python3 -I -B -c "import runpy, sys; runpy.run_path(sys.argv[1])[\"require_scan_probe_runtime\"]()" "$recover"
        echo "Matched scan recovery runtime available in this unit."
        /usr/bin/python3 -I -B "$recover" "$control" "$digest"
        if [ "$mode" = --restore-legacy ]; then
            exec /usr/bin/python3 -I -B "$recover" "$control" "$digest" --restore
        fi
    ' sh "$recover" "$control" "$5" "$mode"
