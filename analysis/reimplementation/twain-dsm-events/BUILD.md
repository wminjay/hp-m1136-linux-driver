# TWAIN DSM notification and event routing

GPL-2.0-or-later; see COPYING. C11/Python3; Pillow for the inherited image
tests. The source ZIP requires no acquired HP or SDK binaries to rebuild.

```sh
python3 -B -m unittest -v test_twain_events test_capture_win32 test_twain_memory
```

The complete source package runs63 isolated methods. New tests cover23 C
notification/event/ownership/reentry groups under O2 and ASan/UBSan and24
complete event buffers. Bound capture runs450 synthetic Win32 API cases per
build. No scanner, Windows, real GDI or user document is accessed by them.

Both production DS frontends register the new private tw_event_backend. An
open application identity is copied at OPENDS. The native adapter loads
TWAIN_32.DLL, resolves DSM_Entry, calls it with source/application identities,
DG_CONTROL/DAT_NULL/MSG_XFERREADY or MSG_CLOSEDSREQ, then frees the module
once. Loading/symbol lookup/DSM failures do not reset TWAIN conditions and do
not trigger retries. DSM success means its TWRC is0. The source/application
metadata passed to DSM are stable stack copies during synchronous reentry.

MSG_PROCESSEVENT is routed before DG/DAT/state dispatch and condition reset,
after the existing foreign-owner guard. Message0x108a sets state6, calls DSM
and returns NOTDSEVENT without changing TWMessage. Settings events are tried
before progress events; consumed events set TWMessage0/DSEVENT. Other events
preserve TWMessage/NOTDSEVENT. Real focus/navigation/dialog processors are
not implemented by this adapter. NULL event data is safely rejected rather
than reproducing invalid original dereferences.

MSG_XFERREADY changes state before DSM even if delivery fails. Successful
MSG_CLOSEDSREQ records a private close-request flag only in the same still-
open session. DSM and event callbacks may reenter serialized source entry on
the same thread. A callback that closes/reopens a source cannot accidentally
mark the replacement session for close. Acquisition, release and storage
callbacks retain their no-reentry rule. Uncertain ownership prevents private
notifications; this safety rule is not claimed as original undefined behavior.

Successful no-UI acquisition in these frontends now enters state6. They post
0x108a to the application's parent window for its normal PROCESSEVENT loop;
they no longer synthesize XFERREADY in TW_EVENT from private0x8136. Portable
providers without the DSM adapter retain their legacy is_event test hook.
DisableDS accepts the acquired states5..7, releases a settled page once and
returns to4; a failed release keeps quarantine and is never retried.

The provider is still synchronous, and ShowUI remains unimplemented. This
stage does not reproduce the acquired EnableDS worker start, settings UI,
progress/message pumping, full acquire error/close notifications or asynchronous
cancel. The ready path is connected after a settled successful acquisition.
Public TWAIN structures, tw_page and the private48-byte scan request stay.

External development evidence executes620 acquired x86 event/notification
cases and80 acquired x64 notification cases with explicit MFC/dialog/OS/DSM
fixtures. The new unbound x86/x64 PE instructions execute72 public calls
under CPU emulation, checking full-width pointers, copied identities,
stdcall/Windows-x64 argument layout, volatile clobbers, saved registers,
shadow space/alignment and guarded stacks. CPU emulation is not native
Windows execution, DSM interoperability or acceptance of the acquired SDK/UI.

The current bound C driver also emits204 full transfer streams/408 frames,
with204 independently decoded Native/FILE images. Its pixel/cache bytes stay
identical to the preceding MEMORY stage; new DSM callbacks run in those cases.

Build the connected Windows candidate in a fresh directory with explicit tools:

```sh
python3 tools/build_capture_win32.py --arch x86 --output /absolute/new-capture-x86 --clang /absolute/clang --dlltool /absolute/llvm-dlltool --linker /absolute/lld-link
```

Repeat x64; macOS lld may require --linker-library-path. The unbound builder
is tools/build_twain_win32.py. Four DS candidates change, twelve client/math
PEs retain prior bytes, and only DS_Entry is exported from each DS. This is
a cross-build, without native Windows loading, installation or execution.

Real UI/preview, asynchronous scan/cancel and worker ownership, complete
SDK/CRT/objects, DSM/Windows x86/x64, a confirmed non-sensitive physical scan,
WIA/kernel/print recovery and remaining modes, installation/uninstallation/
rollback and complete driver acceptance remain open.
