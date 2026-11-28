# Counted module lifetime for asynchronous capture

GPL-2.0-or-later; see COPYING. C11/Python3, pthreads for concurrent synthetic
tests and Pillow for inherited image decoding. No HP/SDK binaries are required
to rebuild the source ZIP.

```sh
python3 -B -m unittest -v test_twain_async test_capture_win32
```

The source package runs65 isolated methods. Async O2 and ASan/UBSan tests now
execute32 real-thread scenarios each, including counted-module acquisition,
startup rollback, pending/worker/result/page retention, clean release, repeated
scans, unknown cleanup and capture/GDI quarantine. Bound capture retains450
synthetic Win32 API cases per build. No test opens a scanner or user document.

The bound worker acquires a counted reference to its own containing module
before creating its cancel event or thread. GetModuleHandleExW uses only
FROM_ADDRESS4 with the actual worker entry address: no borrowed unchanged-
refcount handle and no process-lifetime PIN. The reference survives worker
termination, collection and application-held page ownership. Existing normal
API callers still hold their module while invoking source entry/callbacks.

The private async backend now has a mandatory finish callback. The core calls
it only after worker settlement and successful page release (or an empty clean
result). Native finish verifies no capture-owned device/buffer/page/quarantine
and no unresolved GDI reader DC before releasing its reference. Snapshot
storage is retired then. An idle repeated finish performs no loader call.
Failed page/handle cleanup or uncertain resource ownership keeps the reference
and the existing no-retry quarantine. Startup failures close known resources
and release the reference only when those component states are settled.

GetModuleHandleEx failure with its documented null output creates no worker.
Contradictory injected API outputs are rejected before resource creation.
FreeLibrary failure latches uncertainty and is not retried. No worker frees
its own executing module, no TerminateThread is imported, and successful jobs
do not permanently pin the module.

New capture/GDI ownership queries inspect local state after the owner has
finished; they perform no OS read/release and do not retry unknown handles.
The counted reference protects late worker callbacks and module-backed state
while async resources are retained, including when a client temporarily drops
its separate loader reference. Native loader/DSM unload and process-shutdown
acceptance still requires Windows; a valid caller reference is required for
each synchronous API invocation. Future UI windows/classes need their own
lifetime contract and are not implemented here.

Current x86/x64 PE instruction tests execute74 entry/callback calls with four
worker callbacks. Their reference-count model removes the external caller
reference during worker execution, restores it before API calls, and verifies
the internal guard stays through the result and is released once or retained
on failure. Typed arguments, full-width pointers, saved registers and stack
guards are checked. These are CPU/import fixtures, not actual Windows unload.

The current bound driver also emits204 full transfer streams/408 frames and
204 independently decoded Native/FILE images. All pixel/cache bytes match the
preceding async stage. Tests record module references independently from DSM
library references and application-owned DIB handles.

Cross-build in a new directory with explicit tools:

```sh
python3 tools/build_capture_win32.py --arch x86 --output /absolute/new-capture-x86 --clang /absolute/clang --dlltool /absolute/llvm-dlltool --linker /absolute/lld-link
```

Repeat x64; macOS lld may require --linker-library-path. Four DS files change;
twelve client/math PEs retain prior bytes. Every DS exports only DS_Entry.
The new self-module guard is bound-worker-specific; it does not declare all
SDK/GDI/UI lifetime and shutdown cases complete.

Real UI/preview/progress, full original SDK/CRT/object/online/multi-image
behavior, native Windows x86/x64/DSM/unload/recovery, confirmed non-sensitive
physical scanning, WIA/kernel/print remaining modes and installation/
uninstallation/rollback and full driver acceptance remain open.
