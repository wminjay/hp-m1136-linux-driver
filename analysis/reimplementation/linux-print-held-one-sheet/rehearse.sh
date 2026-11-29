#!/bin/sh
# Exercise the installed CUPS backend against a synthetic lease. No native USB library is staged.
set -eu
umask 077
export LC_ALL=C
test "$#" -eq 1
document=$1
input_digest=78922b56363121520d59a0f0a9f4f1230d23d1fa093cf2f268bb1e16fcffb643
output_digest=9838d32c97c3a51e88a5105c884e0d6215bd80c7a16d09af5358d959e25243a0
printf '%s  %s\n' "$input_digest" "$document" | sha256sum -c -

root=$(mktemp -d /tmp/m1136-held-sheet.XXXXXX)
printf 'Private rehearsal root %s\n' "$root"
chmod 755 "$root"
serverbin="$root/usr/lib/cups"
runtime="$root/usr/lib/m1136-independent"
lease="$root/var/lib/m1136-independent/usb.lease"
print_state="$root/var/lib/m1136-independent/print"
mkdir -p -m 755 "$serverbin/backend" "$serverbin/filter" "$runtime" "$print_state" \
    "$root/config" "$root/cache" "$root/spool" "$root/state" "$root/temp" "$root/capture"
chmod 700 "$print_state" "$root/temp" "$root/capture"
chown lp:lp "$print_state" "$root/temp" "$root/capture"
# mkdir -p creates intermediate components with modes derived from the umask.
chmod 755 "$root/usr" "$root/usr/lib" "$serverbin" "$root/var" "$root/var/lib" "$root/var/lib/m1136-independent"
cp -a /usr/lib/m1136-independent/driver_reimplementation "$runtime/"
install -m 555 /usr/lib/cups/backend/m1136usb "$serverbin/backend/m1136usb"
install -m 555 /usr/lib/cups/filter/rastertom1136 "$runtime/rastertom1136"
install -m 644 /usr/share/ppd/m1136-independent/m1136.ppd "$root/model.ppd"
install -m 644 "$document" "$root/document.pdf"
test ! -e "$runtime/libdevice_usb_linux.so"
printf 'scan\n' > "$lease"
chown root:lp "$lease"
chmod 660 "$lease"
ln -s /usr/lib/cups/daemon "$serverbin/daemon"
for filter in pdftopdf gstoraster; do
    ln -s "/usr/lib/cups/filter/$filter" "$serverbin/filter/$filter"
done
cat > "$serverbin/filter/rastertom1136" <<EOF
#!/bin/bash
set -eu -o pipefail
capture=\$(mktemp '$root/capture/raster.XXXXXX')
'$runtime/rastertom1136' "\$@" | /usr/bin/tee "\$capture"
EOF
chmod 555 "$serverbin/filter/rastertom1136"
cat > "$root/cups-files.conf" <<EOF
AccessLog stderr
ErrorLog stderr
PageLog stderr
CacheDir $root/cache
RequestRoot $root/spool
StateDir $root/state
TempDir $root/temp
ServerRoot $root/config
ServerBin $serverbin
DataDir /usr/share/cups
Printcap $root/printcap
CreateSelfSignedCerts No
FileDevice No
EOF
cat > "$root/cupsd.conf" <<EOF
Listen $root/cups.sock
Browsing Off
WebInterface No
LogLevel debug
PreserveJobHistory Yes
PreserveJobFiles No
<Location />
  Order deny,allow
  Allow localhost
</Location>
<Location /admin>
  Order deny,allow
  Allow localhost
</Location>
EOF

snapshot() {
    lsusb -d 03f0:042a
    dpkg-query -W m1136-independent
    systemctl show -p Id,ActiveState,InvocationID cups.service cups.socket cups.path airsaned.service
    sha256sum /etc/cups/printers.conf /var/lib/m1136-independent/usb.lease
}
snapshot > "$root/production.before"
/usr/sbin/cupsd -t -c "$root/cupsd.conf" -s "$root/cups-files.conf" > "$root/config.log" 2>&1 || {
    tail -15 "$root/config.log"
    exit 1
}
/usr/sbin/cupsd -f -c "$root/cupsd.conf" -s "$root/cups-files.conf" > "$root/scheduler.log" 2>&1 &
pid=$!
finish() {
    kill "$pid" 2>/dev/null || true
    wait "$pid" 2>/dev/null || true
}
trap finish EXIT
for tick in 1 2 3 4 5; do
    [ ! -S "$root/cups.sock" ] || break
    sleep 1
done
test -S "$root/cups.sock"
export CUPS_SERVER="$root/cups.sock"
queue=M1136OneSheet
lpadmin -p "$queue" -E -v m1136usb:/printer -P "$root/model.ppd" \
    -o printer-is-shared=false -o printer-error-policy=abort-job
test "$(lpstat -v "$queue")" = "device for $queue: m1136usb:/printer"
request=$(lp -d "$queue" -H hold -n 1 -o media=A4 -o sides=one-sided -o job-sheets=none,none \
    -t M1136-One-Sheet "$root/document.pdf")
case "$request" in
    "request id is $queue-1 "*"1 file(s)"*) ;;
    *) printf 'Unexpected CUPS request: %s\n' "$request"; exit 1 ;;
esac
lpstat -W not-completed -o "$queue" | grep -F "$queue-1"
test -z "$(find "$root/capture" "$print_state" -type f -print)"
printf 'Initially held job has not started the filter or backend.\n'
lp -i "$queue-1" -H resume

remaining=30
until grep -F 'Job held indefinitely due to backend errors' "$root/scheduler.log"; do
    remaining=$((remaining-1))
    if [ "$remaining" -eq 0 ] || grep -qF 'Job aborted due to' "$root/scheduler.log"; then
        tail -25 "$root/scheduler.log"
        exit 1
    fi
    sleep 1
done
grep -F '[Job 1] Previous M1136 USB operation needs reconciliation' "$root/scheduler.log"
lpstat -W not-completed -o "$queue" | grep -F "$queue-1"
test "$(cat "$lease")" = scan
test -z "$(find "$print_state" -type f -print)"
set -- "$root/capture"/raster.*
test "$#" -eq 1
printf '%s  %s\n' "$output_digest" "$1" | sha256sum -c -
test "$(wc -c < "$1")" -eq 3079

# Clearing only the synthetic marker must not dispatch the held job again.
: > "$lease"
sleep 3
lpstat -W not-completed -o "$queue" | grep -F "$queue-1"
test "$(grep -Fc 'Job held indefinitely due to backend errors' "$root/scheduler.log")" -eq 1
test "$(grep -Fc "[Job 1] Started backend $serverbin/backend/m1136usb" "$root/scheduler.log")" -eq 1
grep -F "($serverbin/backend/m1136usb) stopped with status 3" "$root/scheduler.log"
test "$(find "$root/capture" -type f | wc -l)" -eq 1
test -z "$(find "$print_state" -type f -print)"
cancel "$queue-1"
grep -F '[Job 1] Job canceled' "$root/scheduler.log"
lpstat -W completed -o "$queue" | grep -F "$queue-1"
test -z "$(lpstat -W not-completed -o "$queue")"
finish
trap - EXIT
snapshot > "$root/production.after"
cmp "$root/production.before" "$root/production.after"
printf 'One verified 3079-byte filter stream, held once and canceled. Production snapshot matches.\n'
