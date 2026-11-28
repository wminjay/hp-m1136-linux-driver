# Post-scale contrast and source-owned display palettes

GPL-2.0-or-later; see COPYING. C11, Python 3 and Pillow are required for the
independent decoder regression. No original SDK DLL is needed to run tests.

```sh
python3 -B -m unittest -v test_twain_palette test_capture_win32
```

The palette fixture has 12 ownership/transfer cases, optimized and ASan/UBSan
builds, and 48 independently decoded DIB/BMP images. The bound fixture has
240 synthetic cases: 141 prior cases and 99 new contrast combinations. Each
successful contrast case acquires/transfers/releases two pages. New cases
cover BW/Gray/RGB, NATIVE/FILE/MEMORY, physical150 and integer enlargement
factors2/4/8/16, positive1000/negative683 contrast, and selected brightness.
No test accesses a real device or Windows installation.

Public packed TWAIN structures, tw_page and tw_backend remain unchanged.
Private tw_source gains normalized contrast, an acquisition flag and a copied
BGR+reserved palette. Private tw_scan_request appends contrast at offset44,
growing44->48 bytes; all current providers must rebuild against the header.

The private twain_capture_set_contrast/tw_source_set_scan_contrast edit entry
requires an initialized/open configurable source, idle state4/5, no acquiring,
held or uncertain page, and -1000..1000. It does not export a new DLL function
or TWAIN capability. Real UI/edit-list wiring is unfinished. The source resets
this value on open, snapshots it before USB, applies brightness/threshold,
then enlargement, then contrast. Device release/close precede all image edits.
The existing three allocations/owner and unknown-ownership quarantine remain.

RGB24 maps packed components in place. BW/Gray map a canonical display palette,
leaving index bytes intact. The acquire callback may attach metadata only to
its exact output page while acquiring. The source copies it, so temporary
provider buffers can expire. The borrowed getter works only while that exact
page is held and ownership is known. A successful release clears the metadata;
failed release retains it but disables borrowing and reuse.

Optional palette DIB/BMP APIs copy colors into DIB headers or expand indices
through them to BMP24. They reject wrong-domain palettes and scratch/output
aliasing before writes. Legacy encoder APIs pass NULL for canonical behavior.
The explicit palette file writer uses the same module file/row resources and
quarantine as the legacy backend. File callbacks borrow metadata synchronously;
application-owned native DIBs survive ENDXFER/source close.

MEMORY exposes the original index bytes for indexed modes. This private source
metadata API is not DAT_PALETTE8: original public palette GET selects preview
or default/system/web palettes, which is a separate unfinished requirement.
The complete TWAIN memory/preview/consumer behavior is not yet accepted.
TWPT_PALETTE quantization, complete UI/ordered edits, SDK bitmap/regions/status
callbacks/errors/CRT, Windows native loading and physical scanning remain open.

Cross-build current partial frontends without executing/installing them:

```sh
python3 tools/build_capture_win32.py --arch x86 --output /absolute/new-capture-x86 --clang /absolute/clang --dlltool /absolute/llvm-dlltool --linker /absolute/lld-link
```

Repeat with x64/new directory. macOS lld may need --linker-library-path.
Floating enlargement still requires -ffp-contract=off. Both x86 capture and
unbound/client builds disable SSE/SSE2; numeric DLLs preserve their prior code.
Static architecture checks and synthetic tests do not establish Windows/SDK
ABI acceptance. Existing physical/output row and memory budgets still apply.
The complete driver goal remains open.
