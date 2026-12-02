#!/bin/sh
# Verify reviewed project packages in a fresh dpkg root on the target Pi.
set -eu
umask 077
export LC_ALL=C
test "$(id -u)" = 0
test "$(uname -m)" = armv6l
test "$#" -eq 5
old_driver=$(realpath -e "$1")
old_airsane=$(realpath -e "$2")
new_driver=$(realpath -e "$3")
new_airsane=$(realpath -e "$4")
checksums=$(realpath -e "$5")
driver=m1136-independent
airsane=m1136-independent-airsane-lineart
test "$(dpkg-deb -f "$old_driver" Package)" = "$driver"
test "$(dpkg-deb -f "$new_driver" Package)" = "$driver"
test "$(dpkg-deb -f "$old_airsane" Package)" = "$airsane"
test "$(dpkg-deb -f "$new_airsane" Package)" = "$airsane"
dpkg --compare-versions "$(dpkg-deb -f "$old_driver" Version)" lt "$(dpkg-deb -f "$new_driver" Version)"
dpkg --compare-versions "$(dpkg-deb -f "$old_airsane" Version)" lt "$(dpkg-deb -f "$new_airsane" Version)"

work=$(mktemp -d /var/tmp/m1136-paired-lifecycle.XXXXXX)
printf 'Isolated dpkg evidence %s\n' "$work"
sha256sum -- "$old_driver" "$old_airsane" "$new_driver" "$new_airsane" > "$work/packages.sha256"
cmp "$checksums" "$work/packages.sha256"
cat "$work/packages.sha256"
root="$work/root"
admin="$root/var/lib/dpkg"
mkdir -p "$root/etc" "$admin/info"
getent passwd root lp > "$root/etc/passwd"
getent group root lp > "$root/etc/group"
for dependency in cups cups-filters curl iproute2 libavahi-client3 libavahi-common3 libc6 libcups2 libgcc-s1 \
    libjpeg62-turbo libpng16-16 libqpdf29 libsane1 libstdc++6 libusb-1.0-0 libxml2 psmisc python3 systemd; do
    dpkg-query -s "$dependency" >> "$admin/status"
    printf '\n' >> "$admin/status"
    dependency_id=$(dpkg-query -W -f='${binary:Package}' "$dependency")
    : > "$admin/info/$dependency_id.list"
done

offline_dpkg() {
    dpkg --root="$root" --admindir="$admin" --force-script-chrootless "$@"
}

production() {
    dpkg-query -W "$driver" "$airsane"
    systemctl show -p Id,ActiveState,InvocationID cups.service cups.socket cups.path airsaned.service \
        m1136-cupsd.service m1136-airsaned.service
    cat /proc/sys/kernel/random/boot_id
    cat /sys/bus/usb/devices/1-1.3/devnum /sys/bus/usb/devices/1-1.3/urbnum
    sha256sum /etc/cups/printers.conf /var/lib/m1136-independent/usb.lease
}

installed() {
    for archive in "$@"; do
        package=$(dpkg-deb -f "$archive" Package)
        version=$(dpkg-deb -f "$archive" Version)
        test "$(dpkg-query --admindir="$admin" -W -f='${db:Status-Eflag} ${db:Status-Status}: ${Version}' "$package")" = "ok installed: $version"
        test -z "$(offline_dpkg --verify "$package")"
        printf '%s %s verified\n' "$package" "$version"
    done
}

durable() {
    stat -c '%i %a %u %g' "$lease" "$attempt"
    sha256sum "$lease" "$attempt"
}

production > "$work/production.before"
offline_dpkg --install "$old_driver" "$old_airsane"
installed "$old_driver" "$old_airsane"
state="$root/var/lib/$driver"
lease="$state/usb.lease"
attempt="$state/print/isolated-attempt"
printf 'scan\n' > "$lease"
printf 'Isolated print receipt\n' > "$attempt"
durable > "$work/durable.before"

offline_dpkg --install "$new_driver" "$new_airsane"
installed "$new_driver" "$new_airsane"
durable > "$work/durable.upgraded"
cmp "$work/durable.before" "$work/durable.upgraded"
mkdir "$state/cutover"
for marker in boot.json boot-restoring.json; do
    receipt="$state/cutover/$marker"
    touch "$receipt"
    if offline_dpkg --unpack "$old_driver" > "$work/$marker.log" 2>&1; then
        printf 'Unexpected downgrade with an independent-boot receipt\n' >&2
        exit 1
    fi
    grep -F 'Run m1136-cutover disable-on-boot' "$work/$marker.log"
    test -f "$receipt"
    rm "$receipt"
    installed "$new_driver" "$new_airsane"
done
offline_dpkg --install "$old_driver" "$old_airsane"
installed "$old_driver" "$old_airsane"
durable > "$work/durable.rolled-back"
cmp "$work/durable.before" "$work/durable.rolled-back"
offline_dpkg --install "$new_driver" "$new_airsane"
installed "$new_driver" "$new_airsane"
if offline_dpkg --remove "$driver" > "$work/unpaired-removal.log" 2>&1; then
    printf 'Unexpected removal while companion remains installed\n' >&2
    exit 1
fi
grep -F 'dependency problems prevent removal' "$work/unpaired-removal.log"
installed "$new_driver" "$new_airsane"
offline_dpkg --remove "$airsane" "$driver"
test ! -e "$root/usr/lib/cups/backend/m1136usb"
test ! -e "$root/usr/lib/$driver/airsaned-lineart"
durable > "$work/durable.removed"
cmp "$work/durable.before" "$work/durable.removed"
production > "$work/production.after"
cmp "$work/production.before" "$work/production.after"
printf 'Paired upgrade, rollback, dependency guard and removal passed with unchanged durable and production state.\n'
