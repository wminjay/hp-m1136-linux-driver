# TWAIN MEMORY transfer correction

GPL-2.0-or-later; see COPYING. C11/Python3 and Pillow for independent decoding.
No acquired HP or SDK binary is included in, or needed to build, the source ZIP.

```sh
python3 -B -m unittest -v test_twain_memory test_twain_core test_twain_native test_twain_palette test_twain_indexed test_capture_win32
```

The complete source package runs60 isolated methods. The new MEMORY test has
18 C groups under O2 and ASan/UBSan, plus56 independent image decodes across
four pixel types, seven widths and pointer/handle references. Bound capture
tests run450 synthetic Win32 API cases per build. These tests use generated
pixels and fake APIs; they never read a scanner, GDI, Windows or user document.

MEMORY output rows align to four bytes. Gray8, RGB24 and palette index8 copy
logical pixels only and preserve caller-owned padding. BW1 copies the full
aligned packed row, including producer padding. Source snapshots may have a
larger private stride; that stride no longer leaks into public output.
BytesWritten includes the aligned output rows. RGB source pages are canonical
RGB, corresponding to the acquired routine's BGR-to-RGB copy. Index8 retains
indices and does not expand its palette. Native DIB and FILE behavior retain
their separate formats and zero-padding rules.

Valid pointer (bit8) or HGLOBAL (bit16) buffers are accepted; owner bits do not
select a path. HGLOBAL locks/unlocks once per call through the existing backend.
Allocation/free stay with the application. A failed lock returns LOWMEMORY,
retains the page and leaves the row cursor unchanged. Missing/both reference
bits, invalid capacities and overlap with the held raster are rejected.
Malformed original paths with unbalanced unlock or invalid dereferences are
not reproduced. A valid MEMORY request does not require XferMech2, matching
the acquired handler's absence of that guard. Data/capacity validation occurs
before its state6/7 check; public TWAIN structures and the request48 ABI stay.

tw_source_enable_memory_control is a private, optional, fresh-state3 adapter
registration. The serialized cancelled observer runs before each row; progress
runs after copying it. Partial counts survive cancellation. Cancel releases
the held page once; failed release quarantines ownership and is never retried.
A cancel raised by the final progress report does not replace XFERDONE.
Observers must return normally, preserve source/page storage and avoid public
entry reentrancy. No UI, message pump, asynchronous scan or hard cancel is
implemented by this registration. Normal completion keeps the immutable
private page until ENDXFER/reset/close, retaining the existing ownership model.

External development evidence executes the acquired x86 MEMORY row routine,
row perspective selection, RGB swap and progress helper for192 streams and215
calls. Bitmap, SDK LBuffer/GetRow, bounded memcpy, cleanup, HGLOBAL and message
pump imports have explicit fixtures. Wrapper state7 is modeled; the complete
DS wrapper, edits, SDK C++ objects and OS are not executed or accepted.
The bound C driver emits204 complete transfer streams/408 frames, including
51 HGLOBAL index8 streams. Independent Native/FILE decoding covers204 images.

Build each Windows candidate in a fresh directory with explicit tool paths:

```sh
python3 tools/build_capture_win32.py --arch x86 --output /absolute/new-capture-x86 --clang /absolute/clang --dlltool /absolute/llvm-dlltool --linker /absolute/lld-link
```

Repeat x64; macOS lld may need --linker-library-path. The unbound builder is
tools/build_twain_win32.py. Both DS variants export only DS_Entry. The four DS
files change; twelve numeric/client PEs retain their prior bytes. These are
cross-build checks, without native Windows execution, loading or installation.

Real UI/preview, full SDK/CRT/object contracts, DSM/Windows x86/x64, a confirmed
non-sensitive physical scan, WIA/kernel/print recovery and remaining modes,
installation/uninstallation/rollback and complete driver acceptance remain open.
