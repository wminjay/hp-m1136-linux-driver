# Indexed mode1 quantization component

GPL-2.0-or-later; see COPYING. C11 and Python3, plus Pillow for inherited/image
decoder tests. No original SDK binary is shipped or required by the package.

```sh
python3 -B -m unittest -v test_scan_indexed
```

22 C groups in O2/ASan/UBSan test endpoints/ties, seeded/coarse buckets, flags,
input lifetime, interleaved contexts, exact in-place conversion, capacities/
aliases/header/cache/error bounds, unaligned state, width65535, row-limit
preflight and optional match-table copying. 12 PNG images are independently
decoded. The complete package's 48 methods include inherited capture tests.
All inputs are synthetic; no scanner, GDI, service, VM or Windows OS is used.

New scan_indexed provides seven independent private C APIs: fixed palettes for
1..8 bits, a256-entry web palette, raw nearest color and size/init/init_match/
row helpers. Names and signatures are not original SDK exports. The optional
match argument is 32768 uint32 entries, zero/cold or1..256. It forces generic
lookup, including canonical palettes; it is copied, not borrowed or changed.
This supports the lookup table that a future adaptive constructor must produce.
The adaptive constructor itself is not implemented by this component.

Palette input is BGR+reserved, count1..256. Raw nearest uses squared RGB distance,
original black/white endpoint shortcuts, channel-order tie preference and early
exact-match behavior. It ignores reserved flags. Mode1 quantization uses the
original fixed/VGA/web prefix fast paths. Fixed/web selection truncates color
components into bins, not generic nearest color. Short canonical prefixes may
emit indices above count, as the acquired code does; all256 internal palette
slots exist and unused slots are zero. Normal256-entry output stays in-domain.

Generic mode excludes reserved&3 entries, preserves their original indices,
and preseeds each5-bit RGB bucket with the first eligible palette color in it.
Remaining buckets match at component multiples8. Thus raw nearest and indexed
lookup can differ. No eligible colors selects index0. Imported lookup entries
outside the eligible list, up to256, also use the zero-filled list's index0.
Values above256 are rejected before any state write. Canonical special cases
are bypassed when an external lookup table is supplied.

Rows are BGR24 -> packed8-bit indices, width1..65535, at most65535 ordered rows.
Three persistent RGB error arrays use acquired mode1 7/5/3 feedback and signed
truncation toward zero; edge cells persist. Size is67616+12*(width+2) bytes,
including a copied palette, eligibility mapping and32768 uint16 cache entries.
No heap, FP, I/O, mutable globals or hidden reset. Caller serializes and owns
opaque state; only helpers modify it. Exact in-place row conversion is supported,
other partial overlaps fail. Header/cache/error bounds are checked before writes.
This validation has a per-row cache scan for generic lookup; performance on full
real pages is not yet accepted.

Build the two new import-free helper DLLs without loading/installing them:

```sh
python3 tools/build_indexed_win32.py --arch x86 --output /absolute/new-indexed-x86 --clang /absolute/clang --linker /absolute/lld-link
```

Repeat with x64/new directory. macOS lld may need --linker-library-path.
x86 disables SSE/SSE2; x64 keeps unwind metadata. Seven ix_* exports use C ABI.
They are private helper ABI, not original L_* or C++ SDK ABI. Existing10 PE
artifacts remain byte-identical; the source package rebuilds12 current PEs.
CPU emulation checks registers/stack/output; it is not Windows OS acceptance.

Development evidence outside the package executes original StartDitheringExt,
MemoryCompare, cache seeding, FindPaletteIndex and DitherLine mode1 loops.
Allocator and byte copy/clear imports are fixtures. It checks constructors
against raw acquired tables,2500 nearest inputs and120 frames/1191 rows,
including all three error arrays, prefix palettes, flags and supplied tables.
Full ColorResBitmap, source pixel decoding, bitmap/regions/status/CRT/OS and
adaptive palette generation are not executed or accepted by those checks.

This component is a dependency for complete TWPT_PALETTE acquisition/resize.
It does not advertise pixel3, change existing production capture, update public
palette caches after quantization, or add driver UI. Original ConvertTo8bppColor
uses fixed/mode1 flags0x10001 for selector1002, identity0x10008 for1004, and
web0x10040 otherwise. Its cache-update fallback is default, unlike GET's web
fallback. Conversion precedes brightness/scaling/ordered edits; integration
must retain that ordering, including palette edits and resized-index handling.

Adaptive palette and lookup generation, indexed resizing/conversion/edit/transfer
wiring, real preview/UI, full SDK/ABI/CRT/Windows/physical scan and the entire
print/USB/kernel/install/uninstall/rollback driver scope remain unfinished.
