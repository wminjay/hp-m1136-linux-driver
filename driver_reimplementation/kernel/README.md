# EWS kernel candidate

This is an independent, **unvalidated** KMDF USB function driver candidate.
It has compiled and linked for Windows 7 and Windows 10, on x86 and x64.
Windows 7 candidates bind KMDF 1.9.7600 (396 functions); Windows 10 candidates
bind 1.15 (444 functions). It has **never
loaded in Windows or transferred USB data**. The INF is a draft without a
signed catalog. This does not complete the driver replication goal.

`ews.c` uses the same interface GUID and eleven buffered IOCTL numbers found
in the acquired EWS kernel. Bulk IN/OUT, asynchronous completion, cancellation,
USB descriptors, timeout settings, pipe abort/reset, port reset, a continuous
interrupt reader, pending interrupt requests, one-shot event registration and
PnP notifications have candidate implementations. Microsoft KMDF and kernel
libraries supply operating-system framework support; no HP executable code is
linked. The separate user-mode EWS owner has not yet run against this kernel.

The original x86 and x64 binaries bind **KMDF 1.5.6000, 387 functions**. The
original INF requests **KMDF 1.9** and ships that coinstaller. These are separate
facts; see [binary evidence](../../analysis/reimplementation/ews-kernel/original-bind-facts.json).
These are separate from the candidate's selected framework and OS target.
XP/Vista remain open requirements; an older framework binding alone does not
establish OS compatibility.

## Build

Use `tools/build_ews_kernel.py --help`. Supply absolute paths to clang,
lld-link and the extracted official WDK/SDK package roots, plus a new output
directory. The default remains Windows 10 x64 with Microsoft.Windows.WDK.x64
10.0.26100.6584 and Microsoft.Windows.SDK.CPP 10.0.26100.3916. For the added
targets use the official WDK 19041.5738 headers/libraries and SDK.CPP
10.0.19041.5, `--kit-version 10.0.19041.0`, `--arch x86|x64` and
`--minimum-windows 7|10`. Windows 7 uses its downlevel import libraries and
KMDF 1.9; Windows 10 uses 1.15. See the [target instructions](../../analysis/reimplementation/ews-kernel-legacy/BUILD.md).
Local acquisition receipts and SHA256 values are in `toolchain/windows-driver-lab`. Microsoft tooling is
not included in the source archive and retains its own license.

The build runs compilation with warnings as errors, clang static analysis and
kernel linking. A build manifest records the inputs, commands and output hash.
The builder also records the compiler's actual header dependencies and emits
an architecture/OS/framework-specific `m1136ews.inf` from the default template.
Catalog creation and INF installation validation remain outstanding.
This is structural validation, not kernel behavior or device validation.

The x86 build uses the WDK's stdcall default and HAL import library. With the
19041 headers, clang 20 x64 needs an explicit `mov cr8` implementation for the
IRQL guard; current-kit builds retain the standard API. Windows 7 selects its
nonpaged pool type because NX nonpaged pools start in Windows 8. Its pool is
therefore executable by that OS's design; the Windows 10 target retains NX
allocation. The default current-kit Windows 10 x64 binary is byte-identical to
the previous candidate despite the added target paths.

## Synchronization and ownership

Queue handlers execute at PASSIVE_LEVEL, with separate sequential queue locks
for control, read and write. Timeout values and ready/maintenance flags use
interlocked operations. Reset/abort runs in a work item without automatic
serialization; no callback or driver wait lock is held across target-stop
waits. New data submissions report busy during maintenance. A submission that
already passed this check may queue on the stopped target and run after it is
restarted. The power-managed control request remains owned until maintenance
finishes, so power stop is not acknowledged while the worker can still use USB.
Cancel during reset does not prove that the device operation was prevented.

An event spin lock protects subscriber references, file cleanup and
interrupt-reader failure state. Submitted data requests are completed by their
completion routine; power stop requests cancellation and does not complete
them a second time. Hardware resource lifetime relies on KMDF's power-managed
queue quiescence; this still requires Windows/Verifier and race validation.

Event handles are resolved in the requestor's process in EvtIoInCallerContext,
using the requestor's access mode, with native/WoW64 input widths. References
are consumed by registration or released before failure completion, with a
request cleanup fallback. Subscription belongs to one file on one device.
Notification, explicit unregister, file cleanup, reader failure and power exit
detach and signal it once. Up to 64 interrupt requests can be pending; one
interrupt callback processes at most 64 requests, including concurrent refill.
The kernel validates buffer lengths and never copies an output buffer's entire
capacity from a shorter USB packet.

## Compatibility differences and remaining work

- Windows 7/10 x86/x64 and the M1136-family
  `VID_03F0&PID_042A&MI_01` installation entry are build targets. The Windows 10 x86 candidate and the test-signed x64
  candidate built with WDK 19041 run in WinPE with a virtual M1136 USB device.
  The other candidate builds and physical USB still need load validation. XP/Vista, other acquired device IDs and
  the full project's remaining platforms still require implementation and
  validation.
- Both bulk directions use relative millisecond timeouts. The original write code multiplies by
  **positive** 10,000 at x86 VA 0x11941 and x64 VA 0x1171d. With a nonzero
  write timeout, both original builds timed out before sending bulk OUT in
  WinPE. The x86 candidate completed the same GET with a 3000 ms write
  timeout. [WinPE comparison](../../analysis/reimplementation/ews-usb-fixture/REPORT.md#原厂双架构与复刻版的超时对照). Invalid selectors now fail instead of accepting unspecified output or
  pipe pointers. Failed transfers return zero information.
- Descriptor IOCTLs expose the KMDF view of the EWS function. In x86 WinPE,
  the candidate and original returned the same function descriptors and
  UTF-16 bytes. The candidate checked exact and short output buffers.
  [Descriptor comparison](../../analysis/reimplementation/ews-usb-fixture/REPORT.md#x86-winpe-描述符返回契约).
  Notification structures
  use initialized native-size storage. Duplicate bulk or interrupt endpoint
  roles fail preparation instead of selecting the last matching endpoint.
- Event ownership is per device/file, rather than a driver-global pointer.
  Reader failure stops, drains pending waits and signals the subscriber instead
  of requesting unlimited automatic restarts. Pipe reset/abort stops and then
  restarts the target with a bounded reset/abort request.
- Timeout selector 2 is stored and reported. On virtual USB in WinPE, both
  original architectures and the x86 candidate kept interrupt requests
  pending past the configured selector value and completed them after caller
  cancellation. Original selective-suspend and wake policy, allocation-failure
  notification behavior and full PnP equivalence still need validation.
  [Interrupt timeout comparison](../../analysis/reimplementation/ews-usb-fixture/REPORT.md#中断超时选择器的原厂对照).
- Whole-port reset uses the synchronous OS reset API and does not have a new
  hard deadline. Cancellation cannot force that API to stop immediately.
- INF verification, catalog creation/signing, load/unload, KMDF/Driver Verifier,
  normal/error/cancel/removal/power races and actual USB tests remain undone.
  Port reset is a whole-device operation that still needs integration with
  the print/scan maintenance coordinator.

The broader print, scan, Windows user components, SDK, UI and installer
acceptance matrix remains in [the full matrix](../../analysis/full-driver/REIMPLEMENTATION-MATRIX.md).
This directory's independent code is MIT licensed; existing project components
keep their existing licenses.
