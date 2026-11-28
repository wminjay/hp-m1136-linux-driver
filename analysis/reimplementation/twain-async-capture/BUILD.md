# Asynchronous bound TWAIN acquisition

GPL-2.0-or-later; see COPYING. C11/Python3, pthreads for concurrent synthetic
tests and Pillow for inherited image decoding. No acquired HP/SDK binary is
required to rebuild the source ZIP.

```sh
python3 -B -m unittest -v test_twain_async test_capture_win32
```

The source package runs65 isolated methods. New O2/ASan/UBSan checks execute22
scenarios each with real pthread scheduling and a synthetic capture provider.
They cover immutable worker snapshots, main-thread publication/DSM reentry,
early close/disable/reset/end, cooperative cancellation, known pending timeout
followed by settlement, notifications before thread exit, stale/duplicate
wakes, clean/dirty acquisition errors and handle/notification/release failures.
Bound capture retains450 synthetic Win32 API cases per build. These tests
never access a scanner, Windows, real GDI or a user document.

The production capture DS now registers tw_async_backend. EnableDS validates
its fixed request/budgets, initializes palettes and starts a1MiB-stack worker,
then returns state6 without waiting for hardware or pixel processing. ShowUI
is still unsupported. An unnamed manual-reset event supplies cooperative
cancel. The worker owns a private Source snapshot; only that thread calls the
USB engine. Its page, palette and conversion caches are published to the live
Source only after a successful thread wait and handle settlement. App-thread
settings and failed foreign-owner calls cannot mutate the worker's request.

The worker posts0x108a with session/scan generation tags. Stale or duplicate
completion messages cannot publish another scan or send duplicate ready
notifications. A completion message may precede thread exit; its handler waits
for termination before reading the snapshot. A known pending worker retains
ownership on timeout and can be collected later. Close/disable/reset/end
signal cancel at most once, wait up to5s, and keep a live worker on timeout.
Failed waits, unknown handle cleanup, dirty error outputs and page-release
failures quarantine ownership without retry. No TerminateThread is imported.

Capture samples cancel before allocation, at protocol command/frame boundaries
and around completed image processing. It does not forcibly abort an active
native request from another thread. A stalled request may outlast the5s close
wait; its owner continues the existing bounded settlement path. An application
must keep the DS loaded while a worker, page or quarantined context remains.
Self-retained DLL lifetime and native unload/recovery acceptance remain open.

Successful collection validates the page and copies only the owned output
metadata. Clean error/cancel results publish no image; image transfer returns
CANCEL/CC0 and requests CLOSEDSREQ. Diagnostic acquisition errors can be read
through STATUS. Pending GET waits up to5s and reports failure while work is
still pending, instead of inventing a zero result. Completed asynchronous
pages report pending countFFFF. ENDXFER returns state6 and sends CLOSEDSREQ
when count reaches0; RESET returns5. Internal idle contrast/palette selection
also accepts state6 with no active acquisition or held/uncertain page.

The acquired Pending GET waits without this finite bound, and the original
worker can call DSM directly on its worker thread. This implementation
publishes and notifies on the serialized application thread. Those deliberate
differences, original SDK multi-image queues and native DSM behavior remain
part of Windows acceptance; they are not declared fully equivalent here.

The current bound C pipeline emits204 full transfer streams/408 frames, with
204 independently decoded Native/FILE images. Pixel/cache bytes retain the
preceding stage's exact output. New x86/x64 PE instruction checks execute42
entry/callback calls, including two actual worker callbacks under an already-
signalled cancel-event fixture, thread/event creation failures, full-width
handles/pointers, saved registers and stack/argument layout. They call no USB
import and do not constitute native Windows execution.

Cross-build the bound candidate with explicit tools into a fresh directory:

```sh
python3 tools/build_capture_win32.py --arch x86 --output /absolute/new-capture-x86 --clang /absolute/clang --dlltool /absolute/llvm-dlltool --linker /absolute/lld-link
```

Repeat x64; macOS lld may require --linker-library-path. Both DS variants still
export only DS_Entry. Four DS files change and twelve client/math PEs retain
prior bytes. Unbound providers remain synchronous and report NODS normally;
the new worker is enabled only in the bound capture frontend.

Real settings/preview/progress UI, complete SDK/CRT/object/edit/multi-image
contracts, native Windows x86/x64/DSM and DLL lifetime, a confirmed non-sensitive
physical scan, WIA/kernel/print recovery/remaining modes, installation/
uninstallation/rollback and full driver acceptance remain open.
