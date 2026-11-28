# Partial TWAIN capability negotiation

GPL-2.0-or-later; see COPYING. This source increment does not complete the HP
driver. Host tests require Python 3, C11 cc with address/undefined sanitizers,
and Pillow 12.0.0 for existing independent image decoding checks.

```sh
python3 -B -m unittest -v test_twain_cap_negotiation test_twain_cap_units test_twain_brightness test_twain_bw test_capture_win32 test_twain_core test_twain_scan_settings test_twain_native test_twain_file test_twain_units test_twain_settings_reference test_twain_dib_reference test_twain_bmp_reference
```

All fixtures are synthetic. No original binary, real scanner, user document,
Windows installation or driver registration is needed for this test command.

Configured providers use INT16 ENUMERATION containers for compression, pixel
type, transfer mechanism, BMP format and bit depth; resolutions use FIX32 enums.
GET, GETCURRENT and GETDEFAULT retain the current index alongside a distinct
DefaultIndex. Requested ONEVALUE does not override these families. Unit container
selection keeps its explicit-container/process-name policy from the prior stage.
RESET changes only its own slot before allocating the return container. X/Y
resolution SET synchronizes both axes, but RESET changes only its named axis.
PixelType SET/RESET does not update bit depth. BitDepth SET 1 forces BW; SET 8
leaves pixel type; SET 24 forces RGB while retaining the prior bit-depth slot.
The acquired FIX32 enum SET decoder's two-byte CurrentIndex stride is retained.

Physical width/height are cached at initialization and unit SET/RESET, including
failed unit SET in state 4. DPI changes do not refresh the cache. CAP_XFERCOUNT
starts/defaults/resets to -1, accepts -1/0/1, and ignores other values and failed
ONEVALUE decoding with success; RESET returns UINT16, GETs return INT16. Flatbed
capture still produces one observed page. MSG_QUERYSUPPORT returns failure with
condition zero and no allocation, as in the acquired source. The fixed, opt-out
snapshot prototype retains its separate prior query contract.

Cross-build four DS files and two diagnostic EXEs without executing them:

```sh
python3 tools/build_twain_win32.py --arch x86 --client --output /absolute/new-unbound-x86 --clang /absolute/clang --dlltool /absolute/llvm-dlltool --linker /absolute/lld-link
python3 tools/build_capture_win32.py --arch x86 --output /absolute/new-capture-x86 --clang /absolute/clang --dlltool /absolute/llvm-dlltool --linker /absolute/lld-link
```

Repeat with x64 and new output paths. On macOS, lld may require an explicit
--linker-library-path. The diagnostic EXE expects the same-directory unbound
m1136_twain_partial.ds; it is not a physical capture test.

The provider still exposes only BW/Gray/RGB (no original palette mode), seven
75..1200 DPI selections (no original 2400..19200 interpolation) and its current
capability subset. An asymmetric X/Y reset state is observable, but acquisition
preflight rejects that state before USB until the full image geometry pipeline
is implemented. No inferred dimensions or retagged page DPI hide that gap.
Original malformed-index accesses and null reads in PixelFlavor/PlanarChunky
setters are not reproduced; those setters retain the prior logical zero-value
handling. Allocation failures return safe errors and do not leak buffers; the
original's ignored constructor-failure behavior is not claimed compatible.
Full capabilities, image edits, DSM/UI, Windows and physical scans, complete
SDK/WIA/install/legacy-platform compatibility and the entire driver remain open.
