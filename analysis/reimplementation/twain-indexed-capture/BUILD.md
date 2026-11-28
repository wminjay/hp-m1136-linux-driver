# Palette8 capture and transfer integration

GPL-2.0-or-later; see COPYING. C11/Python3 and Pillow for independent image
decoding tests. No acquired HP/SDK binary is shipped or required to rebuild.

```sh
python3 -B -m unittest -v test_twain_indexed test_capture_win32
```

The full source package runs57 methods. New tests include8 indexed ownership,
cache and transfer groups with O2/ASan/UBSan and56 independently decoded
variable-palette DIB/BMP images. The bound C tests run396 synthetic Win32 API
cases per build:240 inherited plus153 indexed configuration/transfer cases
and3 indexed failures. Positive indexed cases acquire/release twice.

These tests never access a scanner, real GDI, Windows OS, services or user
documents. CLI --dump-indexed emits a test-only binary transfer stream for
independent decoding; it is implemented in test_capture_win32.c, not the DS.

Configurable sources now expose the acquired four pixel values0/1/2/3.
Setting3 changes the pixel slot only; BITDEPTH remains separate, as acquired.
The bound provider requests physical RGB for3, closes/releases USB, changes
canonical RGB to BGR in place and runs the existing si_convert. Output index8
stays in the pixel buffer. Work uses the frame buffer; enlarged output uses
the released raw-source buffer and swaps pointers. Three existing heap
allocations remain under the same page owner. The transient system palette
and display palette are bounded stack values, not extra raster allocations.

Identity selector1004 reads a fresh system-color snapshot at conversion time,
separately from EnableDS initialization. Other selectors do not read it during
conversion. Selector1002 is fixed256;1004 identity/adaptive; other values web.
The internal twain_capture_set_palette_selector entry is for future UI and is
not a DLL export or TWAIN capability. There is still no real preview/UI.

Processing order is conversion, conversion-cache publication, palette
brightness, palette-aware enlargement and palette contrast. Type3 brightness
uses the original SDK offset for all transfer mechanisms; it changes used
colors, not indices. Contrast follows scaling and also changes colors.
Type3 resources budget physical RGB and packed output indices independently;
the same64MiB/dimension/16KiB transfer-row limits still apply. Actual observed
dimensions are revalidated after acquisition. Errors free settled buffers;
unresolved USB/heap ownership retains the existing quarantine/no-retry rules.

The owned page palette requires count1..256 and zero unused256 slots. The
public DAT_PALETTE8 cache is independent and persists across release/close.
Conversion updates SYSTEM for1004, DEFAULT otherwise, before image edits;
GET's fallback remains WEB. Index bytes in cache entries are preserved.
The original short GetColors conversion buffer has an uninitialized stack
tail: this implementation defines unused cache colors as zero and does not
claim that undefined tail is byte-equivalent. Malformed container indices
retain existing strict bounds. Preview cache production is still unwired.

Memory transfer returns packed index8 and IMAGEINFO reports type3/one8-bit
sample. Native transfer owns a separate bottom-up8bpp DIB, actual biClrUsed
and palette count, reserved bytes0 and padded rows. It survives page release.
File transfer retains the original24bpp BMP expansion. Palette snapshots are
copied; failed release hides the borrowed getter and never retries cleanup.

Build the connected partial DS with explicit tools/new directory:

```sh
python3 tools/build_capture_win32.py --arch x86 --output /absolute/new-capture-x86 --clang /absolute/clang --dlltool /absolute/llvm-dlltool --linker /absolute/lld-link
```

Repeat x64; macOS lld may need --linker-library-path. Both DS variants export
only DS_Entry and retain explicit Kernel32/User32/GDI32/SetupAPI imports.
x86 disables SSE/SSE2; x64 retains unwind records. All16 current PEs rebuild;
the four DS binaries change, the twelve client/math PEs stay byte-identical.
No DS is installed, loaded or executed in native Windows by these checks.

External development evidence composes original constructors/quantizers,
acquired brightness/contrast tables and original indexed resizer for51 image
configurations. All153 current bound transfer commands produce full byte
streams, each containing two pages and both visible/published caches; native
and file images are independently decoded. Separate original checks execute
147 valid capability cases with no palette projection and64 original DIB
constructions. Allocator/TLS/OS/row/GDI/CRT imports have explicit fixtures;
whole ColorResBitmap/ApplyScanEdits/C++/OS behavior remains unaccepted.

Real acquisition of a known non-sensitive sheet, physical GDI, native Windows
x86/x64, UI, full SDK/CRT/object contracts, WIA/kernel/print modes and recovery,
installation/uninstallation/rollback and complete driver acceptance remain open.
