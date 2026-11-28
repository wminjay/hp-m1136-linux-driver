# Partial native status controller and application

This GPL-2.0-or-later package adds a controller, cartridge history/settings service, independent English text windows and a standalone Windows entry point to the existing protocol/receiver owner. It is not a complete driver or an exact original UI replacement. Original graphics, localization, all original button actions, default EWS serial-query/cancel effects, monitor launcher, original C++ ABI and installer remain open. Windows executions and visual inspections are zero. Vendor executables, graphics and resource DLLs are not shipped.

From `source/`, run:

```sh
python3 -B -m unittest -v test_status_message test_status_message_win32 test_status_runtime test_status_runtime_win32 test_status_controller test_status_controller_win32 test_status_gui_win32 test_status_application_win32
```

The 16 optimized/ASan/UBSan methods cover 143 preceding message/client/runtime scenarios plus 108 new controller/service/window/application scenarios. New OS and application-runtime boundaries are synthetic. Prior pipe/receiver fixtures use real pthreads; their two ThreadSanitizer methods remain regression checks. Pi checks execute native ARMv6/32-bit C for the four new groups using synthetic OS/runtime calls, not actual Windows windows, printer metadata or hardware.

Cross-build each architecture into a new directory with absolute clang, llvm-dlltool and lld-link paths:

```sh
python3 -B tools/build_status_gui_win32.py --arch x64 --output /absolute/new-directory --clang /absolute/clang --dlltool /absolute/llvm-dlltool --linker /absolute/lld-link
```

Use `--arch x86` for 32-bit. `--linker-library-path` supplies host DYLD_LIBRARY_PATH if needed. Each build produces `m1136_status_gui_partial.dll`, `m1136-status.exe` and `test-status-gui.exe`. The DLL has 37 provisional C exports; they are not original C++ exports. Public x86 functions use stdcall, services use C callbacks. The subsystem minimum is Windows6.0, with no CRT startup/TLS or registration. x64 unwind and stack-preserving leaf paths are checked statically. The SDK layout compile checks 26 offsets plus four sizes: WNDCLASSW, Windows MSG, PRINTER_DEFAULTSW and the v4 history record. Windows MSG is 28/48 bytes; the SDK's lPrivate field is guarded by _MAC and is not in the Windows layout.

For a future isolated Windows run, place the matching probe/DLL beside each other. `test-status-gui.exe` loads that DLL by an absolute path, runs the existing self-owned pipe test and creates native controller windows with synthetic printer/history services. It opens Settings, applies to synthetic services, dismisses the alert, confirms destruction and unregisters the class. It does not query/write a real spooler or registry, print, access USB or load original vendor code. Exit0 and `status GUI and pipe Windows probe passed` would mean that probe passed. It has not been executed in Windows. Failure keeps uncertain objects/code resident to the isolated process boundary.

The standalone application is for a future test environment with an existing local protocol peer:

```text
m1136-status.exe inputPipe=local-input-leaf outputPipe=local-output-leaf printerid=123
```

It uses the explicitly corrected raw argument splitter; the original anomalous mode and typed token API remain available in the DLL. Pipe leaves stay local. The receiver owns transport I/O, while the UI consumes/releases copied leases and pumps native messages using MsgWaitForMultipleObjectsEx and IsDialogMessage. A maximum16-frame batch allows UI messages between batches. EndDoc closes automatic alerts; persistent alerts remain for dismissal. EOF is not fabricated into an EndDoc: existing alerts stay until dismissal, or the host exits if none exist. Unknown I/O/join results retain the same receiver objects; no output replay or forced thread termination occurs. On unrecoverable failure all code/objects remain resident until the standalone process exits.

Controller services are serialized and non-reentrant on the UI thread. AlertMask bits1/2/4 retain the acquired filtering rules, including the exact toner-out and signed status threshold checks. Duplicate suppression is by dialog type. The five cartridge records use CartDataVer4 and an exact280-byte little-endian payload; record size56 and offsets are fixed across architectures. Cooldowns are14days for types4/30 and20years for type31; flags suppress repeated cartridge notices. Missing/wrong-version history resets according to the acquired layout, while validated type/size avoids partial data use.

The default Windows service reads/writes AlertMask and Status through WINSPOOL and uses the original HKCU `Software\Hewlett-Packard\HPLJ1210 SM` CurrCart/CartDataVer/CartData values for compatibility. Writes request PRINTER_ACCESS_ADMINISTER; normal OS access checks apply, with no elevation. Writes are sequential rather than atomic: successful earlier settings/history values are not rolled back if a later write fails. Failure is reported instead of showing a false saved result. Spooler operations remain synchronous; responsiveness for slow/remote queues is unverified. Initial EWS serial query and device cancel are absent default hooks, recorded in controller missing_effects; do not infer those actions succeeded.

Controller names/media are copied, and each window view stays resident through WM_NCDESTROY. Failed destruction quarantines that view; subsequent cleanup does not repeat DestroyWindow against the uncertain handle. Do not unload the DLL or release state before controller/UI/backend cleanup succeeds. Failed ClosePrinter/RegCloseKey retains and blocks the owner. This module has no production installer or monitor-launch integration, and its independent text appearance is not a claim of original graphics, keyboard/accessibility equivalence or visual acceptance.
