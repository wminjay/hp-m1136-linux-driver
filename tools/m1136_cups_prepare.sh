#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-or-later
# Initialize the independent queue once and write this instance's runtime CUPS configuration.
set -eu
umask 077
test "$#" -eq 2
state=$1
run=$2
entry=$(readlink -f -- "$0")
prefix=${entry%/usr/lib/m1136-independent/cups-prepare}
test "$prefix" != "$entry"
model="$prefix/usr/share/ppd/m1136-independent/m1136.ppd"
serverbin="$prefix/usr/lib/m1136-independent/cups"
test -r "$model"
test -x "$serverbin/backend/m1136usb"

install -d -m 755 "$state" "$run"
token=$(mktemp "$run/.render-token.XXXXXX")
trap 'rm -f -- "$token"' EXIT
dd if=/dev/urandom of="$token" bs=32 count=1 iflag=fullblock status=none
chown root:lp "$token"
chmod 0640 "$token"
mv -fT -- "$token" "$run/render-token"
trap - EXIT
install -d -m 700 "$state/cache" "$state/spool" "$state/state"
install -d -o lp -g lp -m 700 "$state/tmp"
if [ ! -d "$state/config" ]; then
    staged=$(mktemp -d "$state/.config.XXXXXX")
    cleanup() {
        rm -f -- "$staged/ppd/M1136Independent.ppd" "$staged/printers.conf"
        rmdir -- "$staged/ppd" "$staged"
    }
    trap cleanup EXIT
    mkdir -m 755 "$staged/ppd"
    install -m 644 "$model" "$staged/ppd/M1136Independent.ppd"
    uuid=$(cat /proc/sys/kernel/random/uuid)
    cat > "$staged/printers.conf" <<PRINTER
NextPrinterId 2
<Printer M1136Independent>
PrinterId 1
UUID urn:uuid:$uuid
Info HP LaserJet M1136 Independent
DeviceURI m1136usb:/printer
State Idle
Accepting Yes
Shared No
JobSheets none none
OpPolicy default
ErrorPolicy abort-job
</Printer>
PRINTER
    chmod 755 "$staged"
    mv -T -- "$staged" "$state/config"
    trap - EXIT
fi
test -r "$state/config/printers.conf"
queue_ppd="$state/config/ppd/M1136Independent.ppd"
test -r "$queue_ppd"

# Sync queue Shared flag and ensure a persistent UUID exists before cupsd starts.
lan_profile="$prefix/etc/m1136-independent/lan.conf"
desired_shared="No"
if [ -f "$lan_profile" ]; then
    desired_shared="Yes"
fi
/usr/bin/python3 -I -B -c '
import os, re, sys, uuid
path, shared = sys.argv[1], sys.argv[2]
with open(path, "r", encoding="utf-8") as f:
    original = f.read()
updated = original
if not re.search(r"^UUID urn:uuid:[0-9a-f-]{36}$", updated, re.MULTILINE):
    new_uuid = str(uuid.uuid4())
    updated = re.sub(r"^(PrinterId\s+.+)$", rf"\1\nUUID urn:uuid:{new_uuid}", updated, count=1, flags=re.MULTILINE)
if re.search(r"^Shared (?:Yes|No)$", updated, re.MULTILINE):
    updated = re.sub(r"^Shared (?:Yes|No)$", f"Shared {shared}", updated, count=1, flags=re.MULTILINE)
if updated != original:
    tmp = f"{path}.tmp.{os.getpid()}"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
    try:
        os.write(fd, updated.encode("utf-8"))
        os.fsync(fd)
    finally:
        os.close(fd)
    os.replace(tmp, path)
' "$state/config/printers.conf" "$desired_shared"

# Refresh an unmodified 0.2 through 0.6 template in an existing queue. A customized
# PPD may contain administrator defaults or options and stays in place.
if [ ! -L "$queue_ppd" ] && ! cmp -s "$queue_ppd" "$model"; then
    digest=$(sha256sum < "$queue_ppd")
    case "${digest%% *}" in
        3325d837790e883fac9cb4895444a015b94f3882c8539eaddc7478a68c417efa|\
        9cee56e21dfba738e5d7d9185a07c65b995b9871c67181179165bcbb5a2915fa|\
        8584f0ad90b53de4f868258fd71aa479e0be19866a913895b5955e3395f7d1cf|\
        dfd698f85f1393b7a22e1b3e91aed4b31187f78a8ba2e612cf28a9034065d4ad|\
        4f34cef87b9223bc79f695b980fd425863e54f2718cb616481352af8d8e44b09)
            updated=$(mktemp "$state/config/ppd/.M1136Independent.XXXXXX")
            trap 'rm -f -- "$updated"' EXIT
            install -m 644 "$model" "$updated"
            mv -fT -- "$updated" "$queue_ppd"
            trap - EXIT
            ;;
    esac
fi

cat > "$run/cups-files.conf" <<CONFIG
User lp
Group lp
SystemGroup root lpadmin
AccessLog stderr
ErrorLog stderr
PageLog stderr
CacheDir $state/cache
RequestRoot $state/spool
StateDir $state/state
TempDir $state/tmp
ServerRoot $state/config
ServerBin $serverbin
SetEnv M1136_RENDER_TOKEN_FILE $run/render-token
DataDir /usr/share/cups
Printcap $run/printcap
CreateSelfSignedCerts No
FileDevice No
CONFIG
/usr/bin/python3 -I -B "$prefix/usr/lib/m1136-independent/m1136-network" cups "$run" \
    --profile "$lan_profile" > "$run/cupsd.conf"
/usr/bin/python3 -I -B "$prefix/usr/lib/m1136-independent/m1136-network" avahi "$state" \
    --profile "$lan_profile" --avahi-dir "$prefix/etc/avahi/services"
