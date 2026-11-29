#!/bin/sh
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
    cat > "$staged/printers.conf" <<'PRINTER'
NextPrinterId 2
<Printer M1136Independent>
PrinterId 1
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
test -r "$state/config/ppd/M1136Independent.ppd"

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
DataDir /usr/share/cups
Printcap $run/printcap
CreateSelfSignedCerts No
FileDevice No
CONFIG
cat > "$run/cupsd.conf" <<CONFIG
Listen $run/cups.sock
Browsing Off
WebInterface No
LogLevel info
PreserveJobHistory Yes
PreserveJobFiles No
<Location />
  Order deny,allow
  Allow localhost
</Location>
<Location /admin>
  Order deny,allow
  Allow localhost
  AuthType Default
  Require user @SYSTEM
</Location>
CONFIG
