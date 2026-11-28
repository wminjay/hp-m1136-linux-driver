# Preview preparation and acquired shrink path

GPL-2.0-or-later; see COPYING. C11/Python3, Pillow for independent image decoding,
pthreads for inherited concurrency tests. The source archive contains no HP/SDK
binary and needs none to compile or run the standalone synthetic tests.

```sh
python3 -B -m unittest -v test_scan_preview test_scan_indexed_frame test_twain_resample
```

The preview tests run17 C groups at O2 and ASan/UBSan and decode48 synthetic PNGs.
The complete archive runs70 isolated test methods, including existing bound
capture, DSM, progress, async, transfers, capability and image component tests.

`tp_plan` fits source dimensions to a client rectangle, compares binary64 aspect
ratios, stores the scale and truncates the products. It can enlarge. Dimensions
truncated to zero are rejected. `tp_prepare` dispatches to acquired shrink,
cubic enlargement or original-size copy for BW1, Gray8, RGB24 and index8. Source
and palette remain immutable, and caller-owned output/work buffers are disjoint.
No scan acquisition, edits, DPI change, native rendering, heap or retained
pointers is introduced. BW output has zero tail/padding; other rows are packed.

The shrink path retains different Q10 rules for each axis: horizontal ratios
round to nearest, vertical ratios truncate. Both retain unsigned32 accumulation
wrapping, clamped source rows and persistent mode1 quantization. Linear gray256
palettes bypass index dithering. Short-palette quantizer index quirks remain;
later input still must satisfy the actual palette-count bounds.

Private numeric DLLs build with explicit absolute tool paths, in fresh output
directories:

```sh
python3 tools/build_preview_win32.py --arch x86 --output /absolute/new-preview-x86 --clang /absolute/clang --linker /absolute/lld-link
```

Repeat x64; macOS lld may require --linker-library-path. The x86 build avoids
SSE2/CRT dependencies, and both DLLs have no imports. Compile all numeric sources
with floating contraction disabled. Exports are independent helpers, not the
original SDK/C++ ABI. The archive also includes the inherited TWAIN/capture and
numeric build tools;18 PEs rebuild identically from it. The preceding16 PEs
retain their bytes; two new DLLs contain this preview component.

The main settings dialog, native preview renderer/selection/image ownership,
preview acquisition/Accept flow and editing controls remain unfinished. This
component is not yet linked into the bound source. Native Windows/DSM/window
acceptance, confirmed non-sensitive physical scans, SDK/WIA/kernel/printing
remaining modes and installation/uninstallation/rollback remain open.
