#!/bin/sh
# Run once after the test sheet is confirmed on the platen.
set -eu
umask 077
export LC_ALL=C
test "$#" -eq 1
stage=$1
work="$stage/scan-once"
socket=/run/m1136-independent-airsane/eSCL.sock
cups=/run/m1136-independent-cups/cups.sock
state=/var/lib/m1136-independent
lease="$state/usb.lease"
captures=/var/lib/m1136-independent-airsane
device=/sys/bus/usb/devices/1-1.3
test "$(cat "$device/idVendor"):$(cat "$device/idProduct")" = 03f0:042a
test "$(cat "$device/serial")" = 000000000QHDAGR6PR1a
test -S "$socket"
test -f "$lease" && test ! -s "$lease"
test ! -e "$state/print/device.pending"
pending=$(CUPS_SERVER="$cups" lpstat -W not-completed -o)
test -z "$pending"
mkdir "$work"
capture_list() {
    find "$captures" -mindepth 1 -maxdepth 1 -type d -name 'capture-*' -print > "$1.unsorted"
    sort "$1.unsorted" > "$1"
    rm "$1.unsorted"
}
capture_list "$work/captures-before"
cat > "$work/scan.xml" <<'XML'
<scan:ScanSettings xmlns:scan="http://schemas.hp.com/imaging/escl/2011/05/03"
                   xmlns:pwg="http://www.pwg.org/schemas/2010/12/sm">
  <pwg:Version>2.0</pwg:Version>
  <pwg:InputSource>Platen</pwg:InputSource>
  <scan:XResolution>150</scan:XResolution><scan:YResolution>150</scan:YResolution>
  <scan:ColorMode>Grayscale8</scan:ColorMode><pwg:DocumentFormat>image/png</pwg:DocumentFormat>
  <pwg:ScanRegions><pwg:ScanRegion>
    <pwg:ContentRegionUnits>escl:ThreeHundredthsOfInches</pwg:ContentRegionUnits>
    <pwg:XOffset>0</pwg:XOffset><pwg:YOffset>0</pwg:YOffset>
    <pwg:Width>2478</pwg:Width><pwg:Height>3507</pwg:Height>
  </pwg:ScanRegion></pwg:ScanRegions>
</scan:ScanSettings>
XML
http() { curl -q -sS --max-time 180 --unix-socket "$socket" "$@"; }
http -H 'Content-Type: application/xml' --data-binary "@$work/scan.xml" \
    -D "$work/job.headers" -o "$work/job.body" http://localhost/eSCL/ScanJobs
grep -qE '^HTTP/1\.[01] 201 ' "$work/job.headers"
location=$(awk 'tolower($1)=="location:" {gsub(/\r/, "", $2); print $2}' "$work/job.headers")
printf '%s\n' "$location" | grep -qxE '/eSCL/ScanJobs/[0-9a-fA-F-]+'
printf '%s\n' "$location" > "$work/next-document-intent"
sync -f "$work/next-document-intent"
http -D "$work/document.headers" -o "$work/document.bin" "http://localhost$location/NextDocument"
head -1 "$work/document.headers"
capture_list "$work/captures-after"
comm -13 "$work/captures-before" "$work/captures-after" > "$work/capture-path"
test "$(wc -l < "$work/capture-path")" -eq 1
record=$(cat "$work/capture-path")
grep -qE '^HTTP/1\.[01] 200 ' "$work/document.headers"
grep -qi '^content-type: image/png' "$work/document.headers"
test -f "$lease" && test ! -s "$lease"
/usr/bin/python3 -I "$stage/verify-gray-scan.py" "$record" "$work/document.bin" > "$work/verified.json"
cat "$work/verified.json"
