# Three-format scan enlargement and color operations

GPL-2.0-or-later; see COPYING. Requires Python 3, C11 cc with address/undefined
sanitizers and Pillow 12.0.0 for the independent bitmap decoders. Compile the
floating-point kernel with -ffp-contract=off. Color operations are integer-only.

```sh
python3 -B -m unittest -v test_twain_color test_twain_resample
```

These are synthetic fixtures; no original DLL, device, Windows installation
or user document is needed. The original reference harness is separate and
is not included in the source-only delivery.

For the original scan pixel path, use tw_scan_enlarge_output and
 tw_scan_enlarge_workspace to size destination/scratch, then tw_scan_enlarge
on the observed source page. Canonical RGB/Gray/BW rows become BGR24, use the
three-channel spline, then convert back. Gray uses (B+5G+2R+4)/8. BW uses the
fixed black/white palette and the acquired mode1 signed error-diffusion state.
Duplicated first output rows copy the converted row, without advancing dither
state again. BW tail bits and four-byte row padding are deterministically zero.

The separate row conversion helpers support exact in-place operation and
reject partial overlap. Dither input, output and state are disjoint. Use init
once, then row for consecutive BGR rows at the same width. State is opaque;
do not modify it between calls. It carries three signed channel error arrays.
A context supports at most 65535 rows. Invalid sizes, corrupt state, overlap
and insufficient buffers fail before mutation. All nonnull pointers must
refer to valid caller-owned storage; no arbitrary-pointer probing or SEH.
No helper allocates, opens a device, owns caller buffers or performs I/O.

The old tw_cubic_* functions retain their raw arithmetic behavior. In
particular a scalar channel is not a replacement for the original Gray scan
path. Shrinking uses another original algorithm and remains rejected here.
Palette color mode, arbitrary dithering modes/palettes, image edits and the
original SDK ABI are separate unfinished requirements.

Build a numeric DLL with fourteen independent C exports, never execute it:

```sh
python3 tools/build_twain_resample_win32.py --arch x86 --output /absolute/new-numeric-x86 --clang /absolute/clang --linker /absolute/lld-link
```

Repeat with x64 and a new path. macOS lld may require --linker-library-path.
x86 uses x87 without SSE/SSE2 and without _ftol/CRT imports; x64 uses the
standard architecture. CPU checks use x87 CW027f/default MXCSR and do not
prove Windows loading or all hardware/FPU modes. _fltused supplies only a
compiler marker. These exports are not the original LEADTOOLS API/ABI.

The physical capture frontend does not call this helper yet. Existing TWAIN
DPI negotiation remains 75..1200; 11-DPI request/budget/observed-geometry and
producer integration is the next requirement. No inferred image dimensions,
physical scanning, driver installation or Windows execution is performed by
this test command. The complete driver goal remains open.
