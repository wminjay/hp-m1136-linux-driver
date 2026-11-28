# Partial TWAIN units source

This is the independent partial TWAIN core and two Windows frontends, not a
complete replacement for the HP package. No original binaries or images are
required for the included host tests. Sources are GPL-2.0-or-later; see COPYING.

From the extracted source root, run with Python 3 and a C11 compiler `cc`:

```sh
python3 -B -m unittest -v test_twain_units test_twain_core test_twain_scan_settings test_twain_native test_twain_file test_twain_settings_reference
```

These tests compile optimized and address/undefined sanitizer executables.
They use synthetic pixels and fake file APIs, without USB, Windows, DSM
registration or scanner documents. `test_twain_settings_reference` also builds
a local ctypes bridge. A compiler/runtime supporting the sanitizers is needed.

Windows cross-build, using explicit absolute LLVM clang/dlltool/lld-link paths:

```sh
python3 tools/build_twain_win32.py --arch x86 --client --output /absolute/new-unbound-x86 --clang /absolute/clang --dlltool /absolute/llvm-dlltool --linker /absolute/lld-link
python3 tools/build_capture_win32.py --arch x86 --output /absolute/new-capture-x86 --clang /absolute/clang --dlltool /absolute/llvm-dlltool --linker /absolute/lld-link
```

Repeat with `--arch x64` and fresh output directories. macOS LLVM installations
may need `--linker-library-path` for lld's dynamic dependencies. Each output
directory must not exist. This produces four DS files and two diagnostic EXEs;
it does not execute, install or register any of them. The diagnostic EXE is for
the same-directory unbound `m1136_twain_partial.ds` only. Its ENABLEDS call
expects NODS and does not access a scanner. Do not substitute the capture DS.

Both frontends now use configurable RGB/150dpi defaults, NATIVE transfer 0,
and the six original unit values. Physical dimensions use the expected six
scales; acquired ImageLayout has separate legacy quirks:

| Unit | GET per inch | SET mils per unit |
|---|---:|---:|
| inches 0 | 1 | 1000 |
| cm 1 | 2.54 | 1000/2.54 |
| picas 2 | 72 | 1000/72 |
| points 3 | current DPI | 100/current DPI |
| twips 4 / pixels 5 | exact zero FIX | all zero, rectangle rejected |

GETDEFAULT/RESET ImageLayout still returns DPI-scaled full bounds regardless
of units; RESET does not store a new ROI. Invalid SET leaves stored ROI alone.
Private source state changes do not change packed public TWAIN structures.

The original request-container app heuristic, every capability/error/state
path, TWAIN UI/DSM, BW1, shared-model ADF support, real Windows/FPU execution,
scanner images, installer and full-driver acceptance remain unfinished.
