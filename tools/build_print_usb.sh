#!/bin/sh
# Build only. Never install, open USB, run the result, or stop services.
set -eu
if [ "$(uname -s)" != Linux ]; then
    printf '%s\n' 'Refusing live build: Linux only (Darwin timeout/cancel semantics differ).' >&2
    exit 1
fi
if [ "$#" -ne 1 ]; then
    printf '%s\n' 'Usage: sh tools/build_print_usb.sh NEW_OUTPUT_DIRECTORY' >&2
    exit 2
fi
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
version=$(pkg-config --modversion libusb-1.0)
if [ "$version" != 1.0.26 ]; then
    printf '%s\n' 'Only reviewed libusb 1.0.26 accepted. No installation/upgrade attempted.' >&2
    exit 1
fi
# Caller must trust the local compiler/pkg-config and parent directory.
# Deliberately ignore CFLAGS/CPPFLAGS: no test-platform macro or fake source.
flags=$(pkg-config --cflags libusb-1.0)
libs=$(pkg-config --libs libusb-1.0)
umask 077
mkdir -- "$1"
"${CC:-cc}" -std=c11 -D_POSIX_C_SOURCE=200809L -O2 -Wall -Wextra -Werror \
    $flags -I"$root/driver_reimplementation/native" \
    "$root/driver_reimplementation/native/print_usb_linux.c" \
    "$root/driver_reimplementation/native/print_usb_journal.c" \
    "$root/driver_reimplementation/native/print_usb_transaction_main.c" \
    $libs -o "$1/m1136-print-usb"
cp "$root/driver_reimplementation/licenses/JBIG-GPL-2.0.txt" "$1/GPL-2.0.txt"
printf '%s\n' 'Built only; NOT executed. Production policy activation remains disabled; no hardware authorization.'
