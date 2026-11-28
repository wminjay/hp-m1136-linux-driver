# Independent partial TWAIN BW1 source

This package contains corresponding GPL-2.0-or-later source and synthetic
tests, not the complete HP driver. See COPYING. No vendor binary or Windows
SDK is included or required for host tests. Python 3 and a C11 `cc` compiler
with address/undefined sanitizers are required. Independent image decoding
uses Pillow 12.0.0 (`python3 -m pip install pillow==12.0.0`).

From the extracted source root:

```sh
python3 -B -m unittest -v test_twain_bw test_capture_win32 test_twain_core test_twain_scan_settings test_twain_native test_twain_file test_twain_units test_twain_settings_reference test_twain_dib_reference test_twain_bmp_reference
```

All tests use synthetic pixels and fake OS/device APIs. They do not scan,
touch user documents, register a DS, or require the original SDK.

To cross-build Windows x86 files using explicit absolute LLVM tool paths:

```sh
python3 tools/build_twain_win32.py --arch x86 --client --output /absolute/new-unbound-x86 --clang /absolute/clang --dlltool /absolute/llvm-dlltool --linker /absolute/lld-link
python3 tools/build_capture_win32.py --arch x86 --output /absolute/new-capture-x86 --clang /absolute/clang --dlltool /absolute/llvm-dlltool --linker /absolute/lld-link
```

Repeat with `--arch x64` and fresh directories. On macOS an optional
`--linker-library-path` supplies lld's dynamic library dependencies. This only
builds four DS files and two diagnostic EXEs; it does not execute or install
them. The EXE targets the same-directory **unbound** m1136_twain_partial.ds.
It expects NODS on ENABLEDS. Do not substitute the physical capture DS.

Both DS variants default to RGB150/NATIVE0. Configurable pixel types now
include BW0, Gray1 and RGB2. BW is acquired as Gray6 and converted at inclusive
threshold 127 before an immutable page is published. It uses MSB-first bits,
0 black/1 white, zero tail/padding and four-byte-aligned rows. The intermediate
Gray8 page still counts against the capture budget. NATIVE returns a 1-bit DIB;
MEMORY returns aligned packed rows; FILE expands to BMP24 as in the existing
original file path. Pure tw_bw_pack_gray supports threshold 0..255 and exact
in-place conversion, including narrow rows that expand during alignment.

The separate original bit-depth slot is preserved: SET depth 1 selects BW;
SET 8 changes the slot while retaining pixel type; SET 24 selects RGB while
retaining that slot. Selecting a pixel type sets its usual bit depth. ImageInfo
describes the actual snapshot format. Some remaining default/reset/container
capability behavior is still incomplete.

The six-unit ImageLayout quirks from the preceding stage remain. Default BW
brightness only is connected: full brightness/threshold UI and capability
handling, palette, complete image edits, all TWAIN containers/states, DSM/UI,
Windows execution, real scanner output, installers and the full driver remain
unfinished. Public candidate resolution values are not hardware validation.
