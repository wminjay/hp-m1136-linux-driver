# Cached TW_PALETTE8 query increment

GPL-2.0-or-later; see COPYING. C11 and Python 3 are required. Pillow is needed
for inherited image decoder regressions. No original SDK binary is required
by the source package or its tests.

```sh
python3 -B -m unittest -v test_twain_palette8 test_twain_palette test_capture_win32
```

New fixture: 15 synthetic ownership/selection/state cases, optimized and
ASan/UBSan. The inherited bound fixture still has 240 synthetic cases. The
source package's complete current subset is checked with 43 test methods.
Nothing here starts a scanner or installs/loads a Windows driver.

The header adds packed TW_ELEMENT8 (4 bytes) and TW_PALETTE8 (1028 bytes).
Existing packed structures, tw_page, tw_backend and the 48-byte private scan
request are unchanged. Private tw_source appends four persistent public caches,
a raw output selector and an owned 8bpp preview palette snapshot. Rebuild all
users of this private source structure together.

DG_IMAGE / DAT_PALETTE8 / MSG_GET first checks the independent preview snapshot.
Allocated==1 and bits==8 converts 256 BGR colors into the preview cache while
preserving all Index bytes. This conversion occurs before sequence validation.
Otherwise selector1002 uses default,1004 system, and every other value web.
Only states4/5/6 copy 1028 bytes into the application's valid buffer. State7
returns sequence error. Other messages return failure with condition0, matching
the acquired DS_Entry. A foreign owner fails without modifying condition/cache.
GET never accesses acquisition pixels, a lease, USB, files or a service.

Caches start at zero, matching the original process before its first EnableDS.
They persist across transfer, release, disable, close and reopen. Private
metadata adapters copy complete producer palettes into default/system/web slots
or an independent preview snapshot. They preserve cache Index bytes and never
borrow caller pointers. They reject source-object aliasing, incomplete input,
acquisition reentry or unresolved ownership before mutation; the internal raw
selector entry requires configurable idle state4/5. These APIs do not export
new DLL functions or add TWAIN capabilities.

SDK InitializePalette is NOT connected: the original calls it during EnableDS,
using a100x100 RGB24 temporary and ColorRes8 flags0x40/1/8 for web/fixed/identity.
Actual adaptive color generation, system GDI reservation and the real preview
UI producer remain open. The current default frontends therefore keep zero
caches until a producer supplies them. Passing the query tests does not establish
original post-EnableDS palette contents, TWPT_PALETTE quantization, full MEMORY
consumer behavior, UI, SDK ABI or full DAT_PALETTE8 acceptance. The held BW/Gray
display palette belongs to a different lifetime and is deliberately not used
as this public preview/cache source.

The acquired-reference runner is development evidence outside this source
package. It executes original x86 DS_Entry/GET/conversion but replaces MFC
ambient state, diagnostics and complete preview GetColors metadata. It does not
execute InitializePalette, SDK allocation/color conversion, GDI or Windows.
Invalid/null destination faults are not reproduced: NULL GET in an allowed
state returns BADVALUE; non-null pointers must denote valid disjoint buffers.
The global PROCESSEVENT routing outside palette messages is not covered.

Cross-build partial frontends without executing or installing:

```sh
python3 tools/build_twain_win32.py --arch x86 --client --output /absolute/new-unbound-x86 --clang /absolute/clang --dlltool /absolute/llvm-dlltool --linker /absolute/lld-link
python3 tools/build_capture_win32.py --arch x64 --output /absolute/new-capture-x64 --clang /absolute/clang --dlltool /absolute/llvm-dlltool --linker /absolute/lld-link
```

Repeat for the other architecture. macOS lld may need --linker-library-path.
x86 keeps SSE/SSE2 disabled; x64 has unwind metadata. The full driver objective,
real Windows/DSM execution, UI, independent physical scan and installation/
uninstallation, print, USB/kernel and remaining SDK behavior are unfinished.
