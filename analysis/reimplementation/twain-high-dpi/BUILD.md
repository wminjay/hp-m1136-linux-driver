# Bounded high-DPI TWAIN source

GPL-2.0-or-later; see COPYING. C11 compiler and Python 3 required. The decoder
regressions use Pillow 12.0.0. No original driver DLL is needed for these tests.

```sh
python3 -B -m unittest -v test_capture_win32 test_twain_scan_settings test_twain_cap_negotiation
```

The bound fixture covers 30 previous cases, 108 combinations of BW/Gray/RGB,
2400/4800/9600/19200 DPI, NATIVE/FILE/MEMORY and default/positive/negative
brightness, plus three resource failures. Each successful high-DPI case opens,
transfers and releases two pages. Its source image is an observed 3x2 synthetic
image, independent of the requested ROI. Pixel hashes come from reviewed
acquired SDK resize instructions with explicit edit fixtures. Original full
ApplyScanEdits is not executed by this fixture.

The private scan request appends output_dpi and keeps dpi as the physical
request (maximum 1200). All providers must rebuild against the same header.
Public packed TWAIN structures and DS_Entry ABI are unchanged. A provider
using configurable settings must implement the selected output itself;
the unbound provider still returns NODS.

The producer acquires Gray8 for BW and thresholds before enlargement; Gray/RGB
brightness is applied before enlargement. Enlargement uses the three-channel
BGR conversion/spline/conversion pipeline. Device release and handle close
precede reuse of source storage for output and frame storage for scratch.
The existing three-buffer owner frees all allocations, including swapped
source/output pointers. Failed output-size checks return LOWMEMORY after
known device release and free those buffers. Unknown device ownership remains
quarantined by the existing policy.

Preflight budgets are estimates. Final image geometry comes from actual
observed width/rows and the output/physical DPI ratio, then is validated again.
Current limits remain: <=16KiB output row, <=65535 output dimensions,
<=64MiB output storage, <=10000 physical rows and existing physical row limits.
Many full-bed high-DPI jobs exceed these limits. Equal X/Y DPI is required.
Negotiation of a DPI does not guarantee every area/format can be captured.

Cross-build a bound PE without executing/installing it:

```sh
python3 tools/build_capture_win32.py --arch x86 --output /absolute/new-capture-x86 --clang /absolute/clang --dlltool /absolute/llvm-dlltool --linker /absolute/lld-link
```

Use a new output folder for x64. On macOS lld may require
--linker-library-path. Build numeric DLLs with build_twain_resample_win32.py;
build the unbound DS/client with build_twain_win32.py and --client.
Compile floating-point code with -ffp-contract=off. The x86 capture build
uses x87 (-mno-sse -mno-sse2) and no math CRT imports. These are independent
partial components, not the original SDK ABI or an installable full driver.
Windows loading, DSM/UI/installation and physical scanner image acceptance
remain unverified. Tests use synthetic data and APIs only.
