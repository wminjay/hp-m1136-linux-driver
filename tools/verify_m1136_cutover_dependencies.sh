#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-or-later
# Run on the configured Bookworm armhf Pi with checked local .deb files.
set -eu
export LC_ALL=C
umask 077
test "$#" = 3
test "$(id -u)" = 0
test "$(dpkg --print-architecture)" = armhf
old=$(realpath -e "$1")
new=$(realpath -e "$2")
companion=$(realpath -e "$3")
for path in "$old" "$new"; do test "$(dpkg-deb -f "$path" Package)" = m1136-independent; done
test "$(dpkg-deb -f "$companion" Package)" = m1136-independent-airsane-lineart
test "$(readlink -e /usr/sbin/ip)" = "$(readlink -e /bin/ip)"
dpkg-query -S /bin/ip | grep -Fx 'iproute2: /bin/ip'
dpkg-query -W -f='${Package}\t${Version}\n' iproute2
sha256sum /usr/share/doc/iproute2/copyright
baseline=$(dpkg-deb -f "$old" Depends)
candidate=$(dpkg-deb -f "$new" Depends)
test "$candidate" = "$(printf '%s\n' "$baseline" | sed 's/, curl, /, curl, iproute2, /')"
test "$baseline" != "$candidate"
printf 'Old Depends: %s\nNew Depends: %s\n' "$baseline" "$candidate"

work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
root=$work/root
admin=$root/var/lib/dpkg
mkdir -p "$root/etc" "$admin/info"
getent passwd root lp > "$root/etc/passwd"
getent group root lp > "$root/etc/group"
for dependency in cups cups-filters curl libcups2 libqpdf29 libsane1 libstdc++6 libusb-1.0-0 psmisc python3 systemd; do
    dpkg-query -s "$dependency" >> "$admin/status"
    printf '\n' >> "$admin/status"
done

offline_dpkg() {
    dpkg --root="$root" --admindir="$admin" --force-script-chrootless "$@"
}

# Prove the prior package could configure without the tool's provider.
offline_dpkg --install "$old"
offline_dpkg --unpack "$new"
if offline_dpkg --configure m1136-independent > "$work/missing.log" 2>&1; then
    echo 'Candidate configured without iproute2 in the isolated package database' >&2
    exit 1
fi
grep -F 'm1136-independent depends on iproute2' "$work/missing.log"
grep -F 'Package iproute2 is not installed' "$work/missing.log"
printf '\n' >> "$admin/status"
dpkg-query -s iproute2 >> "$admin/status"
printf '\n' >> "$admin/status"
offline_dpkg --configure m1136-independent
status=$(dpkg-query --admindir="$admin" -W -f='${db:Status-Status} ${Version}' m1136-independent)
test "$status" = "installed $(dpkg-deb -f "$new" Version)"
echo 'Isolated configuration succeeds with iproute2 and fails without it.'

# Check the live Pi's package database without running maintainer scripts.
versions() { dpkg-query -W -f='${Package}\t${Version}\n' m1136-independent m1136-independent-airsane-lineart iproute2; }
versions > "$work/before"
apt-get --simulate --no-download --no-remove install "$new" "$companion" > "$work/simulation"
cat "$work/simulation"
awk '/^Inst / {print $2}' "$work/simulation" | sort > "$work/changes"
printf 'm1136-independent\nm1136-independent-airsane-lineart\n' | cmp - "$work/changes"
versions > "$work/after"
cmp "$work/before" "$work/after"
echo 'Live APT simulation changes only the two candidates; installed versions are unchanged.'
