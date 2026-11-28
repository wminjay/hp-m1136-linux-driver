# Independent binary64 power and explicit Gray8 gamma (partial driver)

The C kernel adapts Netlib fdlibm with its Sun Microsystems permission notice.
The wrapper implements the recovered value selection for signed zeros,
infinities and NaNs, including the old path's asymmetric `|x| == 1` infinite
exponents. Numeric range metadata is returned separately from result bits.
It is not x87 hardware status, errno, `_CIpow` ST0 ABI or CRT exception delivery.

The implementation requires IEEE binary64, round-to-nearest, gradual underflow
and FP contraction disabled. The finite kernel uses independent polynomial
arithmetic and exponent scaling, with no host pow/log/exp/sqrt or HP runtime
dependency. Its sqrt shortcut is removed. Floating environment preservation,
unmasked exceptions, excess x87 precision and the original SSE dispatch are
unfinished. Do not call this a complete P03 replacement.

Gamma is in thousandths: 2200 means exponent `1000 / 2200`. The in-place
transform is `(entries-1) * pow(value/(entries-1), exponent) + 0.5`, truncated
and clamped. Zero, 1000 and values above 10000 retain the original no-op rule.
Active transforms validate every sample before mutating output. The bounded
2..65536-entry interface rejects original invalid-input cases rather than
reproducing division by zero or out-of-bounds memory access.

## Native library and Python use

On Linux/macOS with a C11 compiler:

```
cc -std=c11 -O2 -Wall -Wextra -Werror -ffp-contract=off -shared -fPIC driver_reimplementation/native/print_math.c driver_reimplementation/native/print_math_power.c -o libm1136_print_math.so
```

Use an absolute path to the trusted matching-architecture library you built:

```python
from driver_reimplementation.print_math import NativePrintMath
from driver_reimplementation.print_render import RenderPlan

math_core = NativePrintMath('/absolute/path/libm1136_print_math.so')
curve = math_core.gamma8(2200)  # immutable 256-byte mapping
plan = RenderPlan(0, False, 0, 0, 'threshold', 128, 0, 0,
                  intensity_table=curve)
```

Pass this plan to the existing explicit `render` interface with a GrayRaster,
MonoPage, stripe height and codec. The mapping precedes threshold/Bayer
quantization and source geometry. It remains in the frozen plan. Source pixels
and row padding are preserved in the source object. With no intensity table,
the existing default output remains unchanged. No optical gamma calibration or
physical-printer output has been verified for this new option.

Run the self-contained source bundle tests with Python 3, cc and the named
sanitizers:

```
python3 -m unittest -v test_print_math test_print_math_render test_print_render.SourceTests test_print_render.RenderTests
```

This is 29 unittest methods. The two native variants each check 7,220 power
vectors plus C boundary/curve assertions. The seven integration methods really
load the built library and exercise immutable curves through raster and job
generation. Full legacy `test_print_render.ReferenceTests` additionally requires
the separately pinned public reference executables; these are not in this
source-only package.

## Windows build

Use absolute clang, llvm-dlltool and lld-link paths, an absent output directory
with an existing parent, and repeat with x86/x64:

```
python3 tools/build_print_math_win32.py --output /absolute/build/math-x64 --arch x64 --clang /absolute/clang --dlltool /absolute/llvm-dlltool --linker /absolute/lld-link
```

On macOS the linker may need `--linker-library-path`. The pure numerical DLL has
no imports. Its private `npm_power`/`npm_gamma` API uses the 16-byte result layout
in the supplied header. The x86 candidate uses SSE2 and is not the original x87
fallback on pre-SSE2 CPUs. Subsystem 6.0 is not XP acceptance. The probe loads
this DLL and checks math only; it does not open a printer or device. No Windows
execution, registration, signing or installation is claimed.

## Licensing and evidence scope

Project wrappers, bindings and renderer carry GPL-2.0-or-later notices and the
GPL text under `driver_reimplementation/licenses/JBIG-GPL-2.0.txt`. The numerical
kernel retains the original 2004 Sun notice, also supplied as FDLIBM-SUN.txt.
This is an explicit open-source adaptation, not an all-new or clean-room claim.

The separate research report records a 256/512-bit high-precision comparison,
CPU-only acquired-code experiments, actual ARMv6 .so execution, and exact PE
rebuilds. The CPU emulator's FYL2X and F2XM1 use host double operations; therefore
its finite results cannot prove physical x87 equivalence. No acquired binary,
decompiler output, user document, credential, VM medium or binary artifact is
redistributed in this source-only bundle. Full Windows, rendering, scanning,
SDK/UI/install and whole-driver acceptance remain unfinished.
