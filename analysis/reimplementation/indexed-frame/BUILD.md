# Indexed frame conversion and palette-aware enlargement

GPL-2.0-or-later; see COPYING. C11/Python3 and Pillow for image decoding tests.
This source package includes no acquired SDK binaries and needs none to build.

```sh
python3 -B -m unittest -v test_scan_indexed_frame
```

Three new methods run14 C groups with O2/ASan/UBSan and independently decode
16 PNGs from conversion and enlargement. The full package runs54 methods.
Inputs are synthetic; no USB/GDI/services/documents/VM or native Windows.

Four new private exports: si_convert_workspace, si_convert,
si_enlarge_workspace, si_enlarge. They are independent C helpers, not original
SDK export/C++ ABI. The public capture/TWAIN pixel3 path remains unwired.

si_convert takes top-down **BGR24**, width/height/stride/input capacity,
raw selector, optional system snapshot, caller output/palette/workspace.
This differs from canonical RGB24 tw_page data; callers must supply BGR.
Selector1002 uses fixed256,1004 uses identity/adaptive256, other values use
web256. Only1004 reads system; null has no OS reservations. Original exact
color, match-table and dither decisions are retained. Mode1 carries three
error arrays through rows; exact/no-dither uses raw nearest instead.
Output is packed index8 and the complete tw_palette snapshot. Workspace is
2231312 bytes,4-byte aligned. Exact input==output shrinking is allowed;
partial overlap is rejected. The palette publishes only on full success;
output/work may change on a valid computational error. No source mutation
except explicitly requested in-place output, no heap/I/O/retained pointer.

si_enlarge accepts an internal tw_page marked pixel_type3 plus palette
count1..256. All source indices must be<count. Width/height are1..65535;
source/output each fit64MiB. Packed or padded source rows are accepted;
output is packed index8. Buffers, palette and descriptors are disjoint.
Workspace is queried from source/destination width and is4-byte aligned.
Only enlargement/equal dimensions are implemented by this acquired path.

The source palette expands indices to BGR. Existing shared three-channel
spline kernels preserve the acquired rounding, recurrence and traversal.
Ascending linear gray256 bypasses palette dithering, including when flags
would block colors; this matches the original gray classification result1.
Other palettes use a fresh mode1 context with the same palette, without the
constructor's histogram match table. Duplicate initial rows copy already
quantized indices without advancing dither errors. Palette stays unchanged.
Short canonical palettes retain original unclamped quantizer output indices;
a subsequent source must satisfy this API's input-domain contract. Source
indices outside count are rejected before writes, rather than reading the
original resizer's uninitialized unused palette tail.

Compile spline code with -ffp-contract=off. Development checks use x87 CW027f
and default MXCSR on CPU emulation; other FP environments are unaccepted.

```sh
python3 tools/build_indexed_frame_win32.py --arch x86 --output /absolute/new-frame-x86 --clang /absolute/clang --linker /absolute/lld-link
```

Repeat x64/new directory; macOS lld may need --linker-library-path.
New DLLs import nothing. x86 disables SSE/SSE2; x64 retains unwind metadata.
Existing14 PE artifacts stay byte-identical; all16 current PEs rebuild from
the source archive. CPU emulation validates private ABI/FP/buffers/output,
not native Windows loading or SDK ABI.

External development evidence compares48 conversion frames composed from
the original constructor and original quantizer/nearest code, plus192 frames
executing the entire original indexed cubic resizer, actual palette expansion,
gray classification, spline and dithering. Compare full palette/index output
and final three error arrays. Allocator/TLS, GDI reservation and bitmap/palette
row storage are fixtures. Whole SDK ColorResBitmap is not executed.

These helpers remove two prerequisites for full indexed acquisition. They do
not perform physical RGB-to-BGR handoff, resource planning, brightness or
contrast sequencing, source-cache updates, memory/Native/file transfer, cap3
advertisement or UI. Those must be connected together before exposing type3.
Full SDK/CRT/object ABI, real Windows/scan, WIA/kernel/print and complete
installation/uninstallation/rollback and driver acceptance remain open.
