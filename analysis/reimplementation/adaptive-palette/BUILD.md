# Exact and adaptive palette component

GPL-2.0-or-later; see COPYING. C11 and Python3, plus Pillow for image decoder
tests. No acquired SDK binaries are included or needed for this source package.

```sh
python3 -B -m unittest -v test_scan_adaptive test_scan_indexed
```

The new three methods compile18 C test groups with O2 and ASan/UBSan, then
construct/quantize10 synthetic images and independently decode their PNGs.
The full delivered package runs51 methods including inherited capture tests.
Tests do not open USB, GDI, services, user documents, a VM or a Windows OS.

New scan_adaptive has two private C exports: qa_palette_workspace and
qa_palette_build. These are independent helpers, not original SDK ABI.
Input is top-down BGR24 with explicit dimensions/stride/input capacity,
maximum1..256, fast0/1 and an optional tw_palette_system snapshot. The snapshot
contains a reserved count0..256 and256 BGR+reserved entries; count is capped
to maximum and the palette flags are rebuilt as zero, following the acquired
identity path. Null means no reserved colors. No host display is read here.

For small exact color sets the constructor preserves8-bit components and
sorts by R/G/B. Overflow uses a weighted RGB555 histogram, global count
halving at32768, dominant-color peeling (standard64/fast2 threshold), integer
means/variances, original box/axis tie priorities, unstable partitioning,
representative expansion and palette/order sorting. Variance arithmetic wraps
at32 bits. Empty histogram buckets remain zero; populated buckets become
one-based sorted cluster slots for ix_dither_init_match.

Identity merging retains first floor(reserved/2) system colors and last
ceil(reserved/2) system colors at the original maximum-relative positions.
An exact small palette can shrink before that tail, preserving the acquired
tail truncation. The free interval must start at index0 for the original
lookup or skip-dithering shortcut: reserved0/1 allows these shortcuts;
reserved2+ disables lookup and retains dithering even for exact color sets.
No free colors returns system colors without source analysis.

Result is132108 bytes: tw_palette (count32 and256 BGR+reserved entries),
has_match, dither_required and32768 uint32 entries. Use the optional match
table only when has_match is set. When dither_required is zero use raw
nearest-color lookup without the mode1 feedback. Other generated slots are
zero. Caller-owned workspace is2099204 bytes aligned to4 bytes. Width/height
are1..65535; last logical row must fit the input and64MiB. Inputs/output/work
ranges must satisfy the header's disjointness rules. Output publishes only
on success; a valid computation may change workspace before returning error.
No heap, FP, mutable globals, retained pointers or I/O.

Build the new import-free DLL without loading/installing it:

```sh
python3 tools/build_adaptive_win32.py --arch x86 --output /absolute/new-adaptive-x86 --clang /absolute/clang --linker /absolute/lld-link
```

Repeat with x64 and a new output directory. macOS lld may require
--linker-library-path. x86 disables SSE/SSE2; x64 retains unwind metadata.
Existing12 PEs remain byte-identical; this package rebuilds14 current PEs.
CPU emulation checks registers, stack, pointers, buffers and full outputs;
it does not replace native Windows execution.

Development evidence outside the package runs the acquired normal palette
constructor, exact color counting, histogram/rescaling, box logic, sorting
and lookup generation for112 cases over12 synthetic profiles. GDI,
allocator/TLS and bitmap row/storage operations are fixtures. Full SDK
ColorResBitmap, C++/SDK object ABI, actual GDI and Windows are not accepted.

Inherited scan_indexed supplies fixed/web/nearest and mode1 row quantization,
with owned palette/cache/error state and an optional copied lookup. Short
canonical palettes retain acquired prefix behavior; generic flags/buckets,
endpoint/tie rules and cross-row errors are covered by its own tests.

This constructor is a dependency for indexed acquisition and resizing. It
does not connect them, update public TWAIN palette caches after conversion,
advertise pixel3 or add driver UI. Original conversion precedes brightness,
scaling and ordered edits; future integration must preserve that ordering.
Indexed resize/edit/transfer/UI, full SDK/ABI/CRT/Windows/physical scan and
the entire print/USB/kernel/install/uninstall/rollback scope remain unfinished.
