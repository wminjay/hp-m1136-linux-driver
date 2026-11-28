# Language monitor base layer, unregistered partial module

This implements the acquired HPM1210LM common base port/job layer. It does not
implement its PJL, status, IPC, registry or worker-thread overrides, and does
not export InitializePrintMonitor or InitializeMonitorEx. The provisional
`M1136LM*` APIs must not be registered as a Windows print monitor. No Windows
PE, spooler job or physical printing has been executed in this validation.

With Python 3 and a C11 compiler on macOS/Linux:

```sh
python3 -m unittest -v test_language_monitor
```

Two configurations, optimized and ASan/UBSan, each run 49 independent cases
against synthetic lower ports and spooler/Win32 APIs. These tests include real
adapter code; all operating-system and port functions are replaced with fakes.

To cross-build to a fresh output directory, supply absolute LLVM paths:

```sh
python3 tools/build_language_monitor_win32.py --arch x64 --output /absolute/new/output \
  --clang /absolute/clang --dlltool /absolute/llvm-dlltool --linker /absolute/lld-link
```

Use `--arch x86` for the 32-bit build. On macOS, pass any private linker library
directories using `--linker-library-path`. The DLL has only KERNEL32 imports;
the default NT/Unicode backend resolves OpenPrinterW, ClosePrinter and SetJobW
from the already-loaded SPOOLSS module, falling back to WINSPOOL.DRV.

The caller owns a fresh zeroed lm_state and must serialize calls. Keep the
state, backend/context, lower callback table's module and this DLL alive after
a blocked result. There is no automatic retry, recovery or module-unload guard
yet. The eventual full monitor must own this lifecycle. Failed writes have
unknown byte counts and block later port actions. A missing/failed owned-handle
cleanup also blocks. Closing a live printer job fails BUSY without declaring
it sent to the printer.

For LM_NT, the lower table uses the acquired 14-slot MONITOR prefix, with
AddPortEx at index9 and GetPrinterDataFromPort at index12; timeouts are ignored
as in the acquired NT normalization. Otherwise lm_base_open accepts a 13-slot
lm_monitor_legacy, with its data callback at index11. Current Windows headers
append Xcv members beyond this package's prefix. Testing the legacy flag model
does not claim operation on Windows 9x.

Base EndDoc retains the acquired rule of ignoring lower EndDoc/SetJob failures
and submitting SetJob command7 when not suppressed. This is not a claim of
physical completion. The missing upper status layer is required before a full
language-monitor integration can be considered complete. The new base adds
explicit type/handle-state, overcount and cleanup protections; it does not
recreate leaked job handles or forced thread termination.

For a future isolated Windows ABI check, place the matching DLL beside
test-language-monitor.exe and run the EXE. Its lower port is synthetic, and it
does not call StartDoc on a live printer, SetJob or OpenPrinter. This EXE has
only been cross-built and statically checked here.

License: GPL-2.0-or-later; see GPL-2.0.txt.
