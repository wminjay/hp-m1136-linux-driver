# Bound settings and independent preview ownership

GPL-2.0-or-later; see COPYING. C11/Python3, pthreads, and Pillow for decoding.
The archive contains independent sources and needs no HP/SDK binary to rebuild.

```sh
python3 -B -m unittest -v test_twain_settings_ui test_twain_async test_capture_win32
```

The complete package runs73 isolated methods. The settings lifecycle has27
synthetic scenarios per O2/ASan/UBSan build; async has39 actual-pthread scenarios,
including7 settings flows. Bound capture has480 scenarios, including26 native
settings API models. Four synthetic preview DIBs are independently decoded as
BMP/PNG. None of these tests opens a physical scanner or actual Windows window.

ShowUI now creates an independent modeless settings window in state5. It uses
the original1001 size457x369, preview pane1019, New Scan1018, Accept1003 and
Cancel2 IDs. A compact independent parameter area provides four pixel types,
eleven DPI choices, brightness/contrast and three palette choices. Original
six tab pages, ROI selection, all image edits, menus/bitmaps/localization,
placement/resizing/accessibility and exact visual behavior remain incomplete.

An original-style400ms timer starts a full-flatbed150dpi preview when Ctrl is
not pressed and the bound capture owner is idle. Preview snapshots selected
settings, restores ROI and the original equal-X/Y DPI restore quirk, and does
not notify XFERREADY. On completion, the GUI adapter retains an independent
original and encoded display DIB, then releases the acquisition page and its
worker module reference. Color, gray, BW and palette processing uses the shared
fit/shrink/enlarge components. Accept clears preview images and starts a final
selected-region/DPI job; existing MEMORY/NATIVE/FILE transfer and ENDXFER apply.

Native window procedures queue generation-bound actions to the application
parent; the application must route messages through DAT_EVENT/MSG_PROCESSEVENT.
This lets DSM calls and resource retirement run within normal DS entry module
ownership. The original button/worker dispatch used different direct/MFC calls.
Source reentry is rejected during native callbacks, open/complete and resource
cleanup. Native pending-command admission prevents repeated button messages
from creating duplicate physical jobs; Cancel can supersede a queued preview.

The main window has its own counted FROM_ADDRESS module reference, distinct
from progress and worker/page guards. Close settles worker/page, closes
progress, observes main WM_NCDESTROY and DestroyWindow success, releases its
images and then retires its module reference. Failed release, wrong GUI thread
or unknown window ownership retains guards and quarantines the source. Normal
synchronous callers must continue to hold their module while invoking APIs.

Cross-build in a new directory with explicit tools:

```sh
python3 tools/build_capture_win32.py --arch x86 --output /absolute/new-capture-x86 --clang /absolute/clang --dlltool /absolute/llvm-dlltool --linker /absolute/lld-link
```

Repeat x64; macOS lld may require --linker-library-path. USER32/GDI32 imports
cover standard controls, timer, independent DIB rendering and destruction.
DS_Entry remains the sole export. A private linker map supports callback CPU
checks; no new public SDK ABI is claimed. The18 current PEs rebuild identically
from this archive; four DS files change and14 numeric/client files retain bytes.

Native Windows/DSM/GDI visual, focus, unload and recovery acceptance is still
required. Real scanning awaits an explicitly non-sensitive test sheet; no START
is issued by the synthetic tests. Full SDK/WIA/kernel/printing remaining modes,
old platform and install/uninstall/rollback acceptance and the full driver
objective remain open.
