# Independent cubic enlargement kernels

GPL-2.0-or-later; see COPYING. Requires Python 3, C11 cc, address/undefined
sanitizers and Pillow 12.0.0 for bitmap decoding checks. Disable floating point
contraction with -ffp-contract=off for this kernel.

```sh
python3 -B -m unittest -v test_twain_resample
```

Tests use synthetic byte arrays. No device, original DLL, Windows installation
or user document is needed. tw_cubic_workspace sizes caller-owned scratch;
row8 and vertical8 expose the acquired arithmetic; enlarge8 returns packed
top-down channels without changing the source or metadata. The input, output,
scratch and descriptor must occupy disjoint valid buffers. Malformed arguments
are rejected before output/scratch writes. Read-only vertical boundary rows
may alias. Buffers remain caller-owned. No allocation or I/O occurs.

Enlargement preserves the original horizontal recurrence's zero-RHS reset,
flat backward traversal, fractional binary32 stores, boundary replication,
vertical coefficient constants and clipping. It is deliberately not replaced
by a generic library's similarly named bicubic interpolator. The 1-channel
kernel is a scalar arithmetic interface, not an implementation of the complete
original Gray8 processing path: the original converts Gray/BW to RGB channels
and back, and BW additionally uses palette/dithering. Those stages are open.
Shrinking dispatches to a different original algorithm and is rejected here.

Build an independent numeric DLL with four C exports (not the original SDK ABI):

```sh
python3 tools/build_twain_resample_win32.py --arch x86 --output /absolute/new-numeric-x86 --clang /absolute/clang --linker /absolute/lld-link
```

Repeat with x64 and a fresh path. macOS lld may need --linker-library-path.
The DLL has no imports or entry-point initialization. x86 uses x87 without
SSE/SSE2 and implements bounded integer extraction without _ftol; _fltused supplies the
compiler's marker without pulling in a CRT. Generated PE code has only CPU
emulator checks with x87 CW027f / default MXCSR, not Windows runtime, physical
x87 or all historical CPU/FPU-mode acceptance.

This component is not yet called by the physical capture frontend. Existing
TWAIN 75..1200 DPI negotiation and producer behavior stay at their prior source
baseline. Completing original Gray/BW conversion, resampling/dither, output
budget/metadata planning and 11-DPI capture integration is required next.
This package does not complete the SDK, TWAIN source, Windows driver or full
project objective. Existing source files and fixtures are included for rebuild
continuity; read the current project goal/matrix for full outstanding scope.
