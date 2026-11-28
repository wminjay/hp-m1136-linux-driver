# Independent EWS packets and status effects

This GPL-2.0-or-later source increment adds fixed consumable GET and control-panel cancel POST, bounded HTTP/XML decoding, synchronous native Linux EWS ownership, and explicit EWS service binding for the Windows status controller. It is a partial driver component. Queue-to-EWS discovery, a default Windows EWS device transport, original mvhlewsi/mvusbews public APIs and kernel implementation, installer, Windows runtime and physical cancellation acceptance remain open. No vendor DLL is shipped or called by this implementation.

Run all current status tests from `source/`:

```sh
python3 -B -m unittest -v test_status_message test_status_message_win32 test_status_runtime test_status_runtime_win32 test_status_controller test_status_controller_win32 test_status_gui_win32 test_status_application_win32 test_status_ews test_status_ews_linux
```

The20 optimized/ASan/UBSan methods execute316 named scenarios per mode:251 prior and65 new (EWS44, Linux ownership10, EWS-to-controller/settings11). Two request fixtures are derived from both original architectures' packet templates. The retained3121-byte response is from the earlier project capture; C decoding is compared with Python ElementTree at four feed sizes. This does not perform a new USB operation. OS and DU fixture boundaries are synthetic. No new multithreaded code is introduced.

`status_ews.h/.c` provides request generation, explicit HTTP completion, namespace-aware initial serial conversion and one synchronous request/read exchange. The serial GET is114 bytes. The cancel POST is483 bytes, with the original lowercase cancel body and exact content length. HTTP200 is required for query; cancel accepts200/202 as the original send-resource routine does. An HTTP acknowledgement does not prove a physical job stopped. There are no redirects, credential prompts, authentication retries, automatic endpoint selection or command replay.

HTTP storage is65536 bytes including headers; headers are limited to8192 bytes,64 fields,2048 bytes per line. Content-Length or chunked framing is required, duplicates/ambiguity are rejected, and encoded bodies are unsupported. Chunked decoding validates terminators and trailers. An empty read/timeout never invents response completion. Each exchange attempts its write once and at most256 reads of4096 bytes; aggregate wall time is not a hard bound and transport callbacks must return synchronously with no continuing buffer access.

The XML profile supports UTF-8, scoped default/prefixed namespaces, comments, PI, CDATA and predefined/numeric character references. It rejects DTD/external entities and unsupported encodings. Bounds are16 nesting levels,16 attributes per element,12 active namespace declarations,127 bytes per qualified name,159 decoded ASCII bytes per namespace URI and511 serial text bytes. It selects the first direct dd:SerialNumber child of a ccdyn:ConsumableInfo with the acquired namespace URIs. Arbitrary prefix spelling is accepted; rebinding is respected. Windows signed32-bit strtol behavior includes leading whitespace/sign, stopping at the first non-digit, zero for no digits and saturation on overflow. Unsupported XML profiles fail explicitly; this is not a general replacement for the original MSXML XPath engine.

The service callback `nsc_services.serial_query` now has a third `uint32_t *id` output. It is a revision of the provisional C service interface: rebuild callers; original C++ ABI compatibility is not claimed. A successful nonzero initial query updates CurrCart/history through the same path as a category2/subcode11 serial message. Zero/missing nodes leave history unchanged. A history write failure fails the controller operation.

For explicit Windows service binding, call `nsc_win32_initialize`, then `nsc_win32_ews` with a valid `nse_transport`, then `nsc_initialize` (which copies the configured service table). The transport's synchronous callbacks and context are borrowed through platform close. The caller must bind the correct target and retain the channel/code. Query and cancel run through this transport; an exchange/XML failure latches EWS failure and prevents automatic replay. Rebinding the same owner is rejected. The standalone app does not configure this channel yet, so its missing-effect indication remains truthful. Slow EWS/spooler work can block the current UI thread; a production worker/cancellation strategy remains open.

`status_ews_linux.h/.c` opens only the existing fixed M1136 DU_EWS profile, writes once, reads synchronously with5000ms per-call timeouts and closes/disposes its own session. Open/write/read/close/dispose results remain in caller-owned state. Failed open cleanup is not repeated; unknown or failed cleanup retains any remaining object. The caller must use the existing device/service coordinator and a freshly observed address before real I/O. This library does not establish maintenance ownership or freeze future fresh callers after unknown device outcomes; it is not a production command-line entry or permission mechanism.

On Linux with libusb headers, the real adapter can be compiled/linked without running it:

```sh
cc -std=c11 -O2 -shared -fPIC -Idriver_reimplementation/native -I/usr/include/libusb-1.0 driver_reimplementation/native/status_ews.c driver_reimplementation/native/status_ews_linux.c driver_reimplementation/native/device_usb_linux.c -Wl,-z,defs -lusb-1.0 -o libstatus_ews_linux.so
```

Use `tools/build_status_gui_win32.py` with absolute clang/llvm-dlltool/lld-link paths and a new `--output` directory, plus `--arch x86` or `--arch x64`. Optional `--linker-library-path` sets the host linker library path. Each architecture produces the status DLL (now38 provisional exports, including NSCWin32EWS), standalone app and existing isolated GUI/pipe probe. Minimum subsystem Windows6.0; no CRT startup or registration. The probe is unchanged and does not exercise EWS binding; no PE has been executed. Source-only rebuilding all six PEs proves source reproducibility, not Windows or physical acceptance.
