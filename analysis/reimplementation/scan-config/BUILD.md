# Partial independent scanner configuration profile

This package provides a no-START profile of the existing scanner protocol
runner. It applies one explicitly reviewed150dpi Gray8 job configuration and
withdraws the pending scan before START, then confirms RELEASE and native close.
It is not a complete Windows driver and has no image-capture proof.

From source/, ordinary native tests (no USB/root/library load):

    python3 -B -m unittest -q test_scanner_capture test_scanner_capture_run test_scan_capture_verify test_scanner_configure

The36 checks include exact command guards, fragmented replies, changed GET
settings before LOCK, short SET writes without replay, missing RELEASE ACK,
unexpected replies and refusal to classify a started scan as configuration-only.
The existing normal/optimized local core regression includes323 checks.

Build the corresponding native library on the fixed ARMv6 Debian Pi with
GCC12.2 and libusb1.0.26 headers/library, from a fresh directory containing
scanner_usb_linux.c and scanner_usb_linux.h:

    /usr/bin/gcc -std=c11 -Wall -Wextra -Werror -O1 -g0 -march=armv6 -marm -mfpu=vfp -mfloat-abi=hard -Wl,-z,now -I. -I/usr/include/libusb-1.0 -fPIC -shared scanner_usb_linux.c -lusb-1.0 -o libscan_usb_linux.so
    chmod 500 libscan_usb_linux.so

native/libscan_usb_linux.so is the exact independently built ARM32 library
used for the recorded real transaction. It has no HP plugin/HPMUD dependency.
Its source is under source/driver_reimplementation/native/. The library checks
the fixed03f0:042a device, physical port/serial, configuration and SCAN endpoints.
Changing source or selecting other equipment requires renewed validation.
libusb timeouts are not a hard process deadline; no host cancellation is claimed.

The ordinary-user CLI can preview without opening anything:

    python3 -B -m tools.scan_configure_once --template /absolute/settings.bin --template-sha256 TEMPLATE_SHA256 --library /absolute/libscan_usb_linux.so --library-sha256 LIBRARY_SHA256 --address CURRENT_ADDRESS --output /absolute/new-output --roi 0 0 100 100

Execution adds --execute and requires the four coordinated services already
inactive and the matching fixed device. The exact reviewed GET must match
before taking a protocol lock. A new private output directory is always used.
Exit130 is the deliberate pre-start cancellation, not an image result. The
only permitted command frames are GET6,LOCK0,SET7,RELEASE1; START2 is excluded.
Wire counts and ACKs must agree before the root maintenance entry restores the
original active service set. The Pi preparation/execution wrappers are fixed
project tools referencing existing build/query evidence, not a portable installer.

A successful SET acknowledgement does not prove pixel resolution, physical ROI,
color, image output or persistent settings readback/rollback. Known service
restoration is separate from device-job-setting persistence. No reset/defaults,
unknown-write retry, START, image conversion, installation or Windows execution
was performed by the recorded independent transaction. Started-job cancellation,
remaining profiles, Windows interfaces/UI/SDK/install and the full driver remain
open. Use the separate image-capture entry only after source-image state is known.

Source and tests are GPL-2.0-or-later; the fullGPL2 text is included. The native
library links system libusb; no vendor binaries or original driver code are
redistributed. Evidence contains only the configuration/control transaction.
