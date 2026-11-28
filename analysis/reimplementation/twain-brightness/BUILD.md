# Partial TWAIN brightness source

GPL-2.0-or-later corresponding source; see COPYING. This is a feature increment,
not the complete HP driver. Host tests require Python 3, a C11 `cc` compiler
with address/undefined sanitizers, and Pillow 12.0.0. No original binary,
Windows SDK, USB device or real scanner image is required.

```sh
python3 -B -m unittest -v test_twain_brightness test_twain_bw test_capture_win32 test_twain_core test_twain_scan_settings test_twain_native test_twain_file test_twain_units test_twain_settings_reference test_twain_dib_reference test_twain_bmp_reference
```

Brightness is -1000..1000. Original container behavior is preserved: ONEVALUE
SET ignores ItemType and interprets the full signed 32-bit item; ENUMERATION
supports signed interpretation of 8/16-bit elements. Returned ONEVALUE uses
UINT16 even for a sign-extended negative item. GETDEFAULT returns the current
brightness; RESET stores zero. Invalid values do not replace the stored setting.
SET/RESET are state 4 operations. Input handles remain owned by the caller.

The private capture request includes an immutable brightness and transfer
mechanism snapshot. Processing happens before the producer publishes a page:

| Format and transfer | Original pixel operation |
|---|---|
| BW, all three transfers | Inclusive threshold `255-round((b+1000)*255/2000)` |
| Gray MEMORY | Offset from interpolation -1000..1000 to -128..128; negative truncation, positive half-up |
| Gray NATIVE/FILE; RGB all transfers | Offset `trunc((255*b+500)/1000)`, clamped per component |

The SDK formula deliberately preserves its negative rounding bias: at -1000,
its offset is -254, while Gray MEMORY uses -128. Default zero leaves Gray/RGB
unchanged and gives BW threshold 127. Source row padding remains unchanged for
Gray/RGB; BW still initializes tail/padding and aligns rows to four bytes.

Cross-build with explicit absolute LLVM clang/dlltool/lld-link paths:

```sh
python3 tools/build_twain_win32.py --arch x86 --client --output /absolute/new-unbound-x86 --clang /absolute/clang --dlltool /absolute/llvm-dlltool --linker /absolute/lld-link
python3 tools/build_capture_win32.py --arch x86 --output /absolute/new-capture-x86 --clang /absolute/clang --dlltool /absolute/llvm-dlltool --linker /absolute/lld-link
```

Repeat with x64 and new output paths. macOS may need `--linker-library-path`
for lld dependencies. This builds four DS files and two diagnostic EXEs; it
does not execute/install/register them. The EXE targets the same-directory
unbound m1136_twain_partial.ds and expects NODS on ENABLEDS. Do not replace it
with the physical capture DS when running this diagnostic.

Default DS behavior remains RGB150/NATIVE0. Configurable sources advertise 16
capabilities, or 17 with FILE enabled; fixed snapshot providers retain their
previous 10. Palette, other edits, full containers/defaults/errors/states,
including remaining unit behavior, DSM/UI, Windows execution, physical images,
installer/SDK/legacy-platform work and the complete driver remain unaccepted.
