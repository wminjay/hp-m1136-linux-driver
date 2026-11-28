# Palette initialization and system reservation increment

GPL-2.0-or-later; see COPYING. C11 and Python 3 required; Pillow is needed
for inherited decoder tests. No original SDK binary is shipped or required.

```sh
python3 -B -m unittest -v test_twain_palette_init test_twain_palette8 test_capture_win32
```

New fixture: 15 groups, O2 and ASan/UBSan. It covers initialization, retained
Index bytes, original fixed-tail behavior, initialization before invalid-state
EnableDS, foreign-owner rejection, acquisition failure, system-reader failure,
GDI reservation limits, partial reads and ReleaseDC quarantine. The inherited
bound fixture still covers 240 synthetic cases; the isolated package suite has
45 test methods. All GDI/device calls in these tests are synthetic.

On every owner DG_CONTROL/DAT_USERINTERFACE/MSG_ENABLEDS attempt the shared
core initializes web/fixed/identity caches before checking the TWAIN state.
This happens even if UI data, the state or a later acquisition fails, as in the
original. Foreign owners are rejected before this initialization. Caches start
zero before the first attempt; persistent preview metadata and selector are
not reset. A reader failure records a private error and keeps the system cache,
while web/default update and the enable procedure continues.

Fixed BGR is a 4x8x8 cube with levels rounded to nearest (blue varies fastest).
Web uses the 6x6x6 cube followed by 40 black entries. Both have 256 colors/RGB
palette type, preserving every preexisting Index byte. System reservation uses
first floor(n/2) and last ceil(n/2) colors, n in0..256. The original temporary
black24 image has one distinct color, so its identity conversion palette shrinks
to min(n+1,256). GetColors copies only that many entries into a buffer previously
filled with fixed colors; the remaining fixed tail survives. This observed
prefix/tail effect is retained. The direct implementation needs no temporary
bitmap or allocation. It models the original normal zero-mapped 100x100 image;
full SDK bitmap allocation/fallback/error/region/dither behavior remains open.

Private source registration may supply a synchronous system-color reader on
fresh state3, once. Without it the non-palette-display behavior applies. Both
Windows frontends register the new GDI reader. It gets the screen DC, checks
RASTERCAPS/RC_PALETTE, clamps NUMRESERVED to256 and reads the system palette's
first/last reservations using SIZEPALETTE. PALETTEENTRY RGB is converted to BGR;
flags are cleared. It calls ReleaseDC once on the acquiring thread, including
known read failures. If ReleaseDC fails, the reader retains/quarantines that DC
and makes no blind release retry or new GetDC call. Incomplete API reads or
invalid device-cap sizes fail before publication. Original uninitialized-buffer
leaks from ignored short reads are not reproduced; Windows GDI failure behavior
is still unaccepted. No scanner, file, service or VM operation occurs here.

Existing packed TWAIN structures, tw_page/tw_backend and the private48-byte
scan request remain unchanged. Private tw_source grows with the owned system
snapshot/reader and diagnostic field; rebuild all its users together. The
new adapter does not export new DLL entry points or add capabilities. Only
DS_Entry remains exported. The Windows ABI client now checks web colors after
failed unbound enable and the original unsupported palette-message CC0.
The client is cross-built only, pending native Windows execution.

```sh
python3 tools/build_twain_win32.py --arch x86 --client --output /absolute/new-unbound-x86 --clang /absolute/clang --dlltool /absolute/llvm-dlltool --linker /absolute/lld-link
python3 tools/build_capture_win32.py --arch x64 --output /absolute/new-capture-x64 --clang /absolute/clang --dlltool /absolute/llvm-dlltool --linker /absolute/lld-link
```

Repeat for the other architecture. macOS lld may need --linker-library-path.
The frontends now import GetDC/ReleaseDC from USER32 and GetDeviceCaps/
GetSystemPaletteEntries from GDI32. x86 retains -mno-sse/-mno-sse2, x64 unwind
metadata remains enabled. Build success is not Windows runtime acceptance.

The acquired-reference runner is separate development evidence. It executes
original DS InitializePalette/conversion, kernel palette construction, exact
black24 distinct-color counting, OS-reservation loops and partial GetBitmapColors.
C++ object storage/Create/copy/destruction, black mapped row storage, allocator/
TLS, no region/status callbacks, and GDI are explicit fixtures; ColorRes only
bridges palette construction, not pixel quantization/dithering or full SDK ABI.
259 inputs include every reserved count0..256 plus no-DC/nonpalette scenarios.

Real preview/UI production and ordered edits, TWPT_PALETTE quantization,
complete palette transfer consumers, SDK allocation/fallback/bitmap/ABI/CRT,
Windows native DSM/loading/GDI/physical scan and full installation/uninstallation,
print/USB/kernel and remaining driver scope remain unfinished. This is an
increment toward the entire driver objective, not full driver acceptance.
