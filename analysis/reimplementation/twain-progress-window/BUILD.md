# Native progress dialog and CAP_INDICATORS

GPL-2.0-or-later; see COPYING. C11/Python3; pthreads for synthetic concurrency,
Pillow for inherited image decoding. No HP/SDK binaries are needed to rebuild.

```sh
python3 -B -m unittest -v test_twain_progress test_capture_win32 test_twain_async
```

The full source package runs 67 isolated methods. New progress tests run 35
scenarios per build (O2 and ASan/UBSan), bound capture runs 454 synthetic API
scenarios, and async tests retain 32 actual-thread scenarios per build. These
tests do not open a scanner, user document or actual Windows window.

The bound source now creates a real modeless Win32 progress dialog for no-UI
EnableDS. Its independently constructed dialog template retains the original
1019 geometry, control IDs, font and progress colors. CAP_INDICATORS defaults
to one, controls visibility, and is advertised in all relevant cap arrays.
GET/GETCURRENT return BOOL/current, GETDEFAULT returns one, RESET stores one
before allocating its result. SET uses only ONEVALUE, ignores ItemType,
normalizes all 32 item bits, and preserves the original success/no-change on
decode failure. Other malformed cases retain existing pointer/owner bounds.

WM_USER+10 (0x40a) uses low16=current/high16=total; zero total means a direct
position. Caption IDs Busy/Processing/Canceling and activation requests match
the observed original handler. Native physical acquisition posts phase start
and completion only, without inventing intermediate scanner percentages.
MEMORY transfer reports actual rows. Large counters scale exactly without a
64-bit division helper in the freestanding x86 PE.

Cancel click requests cooperative cancellation and updates the caption; Escape
and WM_CLOSE request cancellation and hide the dialog. The event adapter routes
modeless keyboard messages and preserves the original parent-timer consumption.
Window creation/destruction and MEMORY observer calls reject Source reentry
while preserving the outer condition, owner, state and page. The MEMORY
callbacks drain at most 64 messages for this dialog per call, leaving
application/thread queues to the DSM. The original drained all thread messages;
this bounded ownership difference and complete MFC reentry remain open.

A separate counted self-module reference protects the window procedure until
WM_NCDESTROY is observed and DestroyWindow has returned successfully. It does
not share the worker/page reference. Core close/disable first settle worker and
page resources, then close windows, then change source state/owner. Unknown
destruction or reference cleanup retains the window guard and quarantines the
source. Normal synchronous callers retain their own module while calling APIs.
Clean optional-dialog creation failure permits acquisition without the view,
as in the original optional progress path. Unknown creation output prevents
starting a scanner. No hard thread termination or guessed cleanup is added.

Current x86/x64 PE CPU fixtures execute 112 entry/callback calls, including four
workers and 28 dialog callbacks. They run actual current WM_INITDIALOG,
WM_NCDESTROY and progress callback instructions through synthetic imports,
checking full-width pointers, identities, typed parameters, stack/shadow guards
and preserved registers. Ten nested application CloseDS calls during window
creation are rejected; six probes run with only the window reference alive.
Original x86 progress arithmetic and indicator code
are compared separately, with MFC/OS/allocator fixtures.

Cross-build in fresh directories with explicit tools:

```sh
python3 tools/build_capture_win32.py --arch x86 --output /absolute/new-capture-x86 --clang /absolute/clang --dlltool /absolute/llvm-dlltool --linker /absolute/lld-link
```

Repeat x64; macOS lld may require --linker-library-path. Capture now imports
COMCTL32 InitCommonControlsEx and USER32 dialog/message functions. All sources
still export DS_Entry alone. Four DS files change; twelve numeric/client PEs
retain prior bytes. Sixteen current PEs rebuild identically from this archive.

The main ShowUI settings dialog, preview, original tabs/edit controls, window
centering, remaining localization, full SDK/CRT/object and online/multi-image
behavior remain unfinished. Original-native Windows x86/x64/DSM, real window
visual/focus/accessibility/unload/recovery acceptance, confirmed non-sensitive
physical scanning, WIA/kernel/print remaining modes and installation/
uninstallation/rollback and the full driver goal remain open.
