# Independent scan contrast and remap component

GPL-2.0-or-later; see COPYING. Requires C11, Python 3 and Pillow for the
independent rendered bitmap regression. No original SDK DLL is required.

```sh
python3 -B -m unittest -v test_scan_contrast
```

Four methods cover an optimized and ASan/UBSan C fixture, independent analytic
curve/signed references, and fourteen rendered RGB/palette BMP roundtrips.
The C fixture has nine groups, including invalid-domain/capacity/overlap,
unchanged output on error, all 2001 contrast values in the 8-bit domain,
selected values in every power-of-two domain, signed conversion, 8/16-bit
in-place rows and reserved-byte palette behavior.

sc_contrast_table accepts -1000..1000 and a power-of-two entry count from 2
to 65536. Capacity is uint32_t entries. Contrast zero produces an identity
LUT. Other values preserve the acquired SDK's nonlinear, asymmetric segment
mapping and Win32 MulDiv half-up rounding. Counts below 256 preserve the
original scaling degeneration (positive maps to the last value, negative to
zero). The curve's integer transitions were derived at 100 decimal digits
from the original binary64 constants; the nearest integer margin over all
1000 nonzero magnitudes is >0.0000788. Runtime uses no log/pow or floating point.

sc_signed_lut converts both LUT indices and output levels by half the domain
into the corresponding two's-complement storage. A second application restores
the table. It validates that each incoming DWORD is in the domain.

sc_remap8 uses 256 LUT entries. sc_remap16 processes unpacked uint16_t sample
levels with the specified domain, including unpacked 12-bit data. It does not
implement the SDK's packed/left-aligned bitmap storage or channel masks.
Row helpers accept a positive scalar sample count; output capacity is bytes.
The caller handles row pitch, channels, palettes, bitmap metadata and ownership.
All samples/LUT values are validated before mutation. Exact in-place is supported;
other source/output overlap and LUT aliasing are rejected. Nonnull pointers
must refer to valid caller-owned aligned storage, with no arbitrary-pointer probing.

sc_remap_palette4 processes 1..256 BGR+reserved entries with an unsigned 256-entry
LUT. Channel 0 maps B/G/R, 1 red, 2 green, 3 blue. Unselected components and
reserved bytes remain unchanged. Exact in-place or separate output is supported.
This can represent changed tones in a two-entry BW palette without guessing
that its bits remain strict black/white. No bitmap metadata or UI is mutated.

Build independent numeric DLLs, without executing/installing them:

```sh
python3 tools/build_scan_contrast_win32.py --arch x86 --output /absolute/new-contrast-x86 --clang /absolute/clang --linker /absolute/lld-link
```

Repeat with x64 and a new path. macOS lld may need --linker-library-path.
There are five private C exports, no imports/initialization, no original SDK
bitmap ABI. x86 uses no SSE/SSE2; x64 has native unwind information.

The original TWAIN handlers reject ICAP_CONTRAST. This component does not
add a capability or attach a partial edit to capture. Original UI edits apply
contrast after scaling and in edit-list order; that UI/capture integration,
whole SDK bitmap/regions/callbacks/errors/CRT behavior, Windows native loading
and physical scanner acceptance remain required. The entire driver is incomplete.
