#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-or-later
# Stage a reviewed Pi package and rehearse only the recovery entrypoints, with no USB.
set -eu
umask 077
export LC_ALL=C
test "$#" = 2
test "$(id -u)" = 0
test "$(uname -m)" = armv6l
test "$(dpkg --print-architecture)" = armhf
bundle=$(realpath -e -- "$1")
pin=$2
printf '%s\n' "$pin" | grep -Eq '^[0-9a-f]{64}$'
work=$(mktemp -d /var/tmp/m1136-recovery-runtime.XXXXXX)
staged=$work/unpacked
# The recovery parent launches the probe as saned. Make the verified root-owned
# payload traversable but keep the input archive and all temporary logs private.
chmod 0755 "$work"
install -m 0600 -- "$bundle" "$work/candidate.deb"
printf '%s  %s\n' "$pin" "$work/candidate.deb" | sha256sum -c -
test "$(dpkg-deb -f "$work/candidate.deb" Package)" = m1136-independent
test "$(dpkg-deb -f "$work/candidate.deb" Architecture)" = armhf
dpkg-deb --raw-extract "$work/candidate.deb" "$staged"
chmod 0755 "$staged"
(cd "$staged"; md5sum -c --strict --quiet DEBIAN/md5sums)
recover=$staged/usr/sbin/m1136-usb-recover
runtime=/usr/lib/m1136-independent
probe=$runtime/scan-reconnect-probe
lease=/var/lib/m1136-independent/usb.lease

test ! -L "$recover"
test -x "$recover"
test ! -L "$staged$probe"
test -x "$staged$probe"
sha256sum -- "$recover" "$staged$probe" "$staged$runtime/libscan_usb_linux.so"
snapshot() {
    dpkg-query -W -f='${Package}\t${Version}\n' m1136-independent m1136-independent-airsane-lineart
    systemctl show -p Id,ActiveState,InvocationID cups.service cups.socket cups.path airsaned.service \
        m1136-cupsd.service m1136-airsaned.service
    sha256sum "$lease"
}
snapshot > "$work/production.before"
if [ ! -e "$probe" ]; then
    printf 'Installed runtime has no %s\n' "$probe"
fi
# Keep /var/tmp visible to this unit's read-only package comparison.
systemd-run --quiet --wait --pipe --collect \
    --property=PrivateNetwork=yes --property=PrivateDevices=yes \
    --property=ProtectSystem=strict --property=InaccessiblePaths=/sys/bus/usb \
    --property=RuntimeMaxSec=60 --property="BindReadOnlyPaths=$staged$runtime:$runtime" \
    /bin/sh -eu -c '
        recover=$1; probe=$2; stage=$3
        test ! -e /dev/bus/usb
        test ! -r /sys/bus/usb/devices/1-1.3/devnum
        cmp -- "$probe" "$stage$probe"
        cmp -- /usr/lib/m1136-independent/libscan_usb_linux.so \
            "$stage/usr/lib/m1136-independent/libscan_usb_linux.so"
        /usr/bin/python3 -I -B "$recover" --help | grep -F -- "--restore"
        /usr/sbin/runuser -u saned -- "$probe" --help | grep -F -- "--lease-fd"
        rc=0
        output=$(/usr/sbin/runuser -u saned -- "$probe" --address 1 --lease-fd 99) || rc=$?
        test "$rc" = 2
        test "$output" = setup
        echo "Packaged probe resolved as saned; invalid lease fd refused before USB."
    ' sh "$recover" "$probe" "$staged"
snapshot > "$work/production.after"
cmp "$work/production.before" "$work/production.after"
printf 'Root-owned recovery payload: %s\n' "$staged"
echo 'Rehearsal only; no recovery, USB request, service start or package installation.'
