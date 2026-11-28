# HTTP shared mapping consumer and queue shutdown

The native monitor now handles the acquired `ZlmsHttpServer` document-name
prefix. It opens `zlmsflimflam`, checks magic/PID/document text and opens the
five peer events. This is the mapping consumer: it does not implement the
mapping-producing application, status-server executable, UI, SDK, installation
or the complete driver. Windows execution and physical HTTP/EWS use remain open.

The shared DWORD protocol remains identical across x86/x64: read block at 8,
write block at 0x224, each containing data offset, length, result, last error
and transferred count. Event names occupy 260-byte slots at 0x1c/0x120,
0x238/0x33c and 0x440; document text starts at 0x544. Data offsets are relative
to the mapped view, not native pointers. Each request is reset, performed once,
then acknowledged. A dedicated reader handles the first block while the calling
WritePort thread handles the second. Subsequent WritePort calls do not restart
the completed pump. Caller WritePort bytes are triggers; actual data comes from
the mapping. `confirmed_shared` records confirmed lower writes separately from
accepted trigger bytes and ordinary user/PJL bytes.

The factory retains normal port classification for HTTP, skips the default PJL
startup/reader and document notification, and uses direct lower reads plus the
existing 4 KiB write/cancellation helper. Error 995 reads become success with
zero bytes as in the original. EndDoc closes the shared owner after a confirmed
reader join, then preserves unnamed-job controls 6/7/9 and base completion.
DOC_INFO_2 mode-1 channels still take precedence and bypass this mapping route.

The following explicit differences are retained for review:

- The initial contiguous committed read/write mapped region bounds every
  request. Nonempty data cannot overlap the protocol/document area. Document
  conversion is bounded to 4096 ACP bytes and event names to 260 bytes.
- Mapping, peer process and all event handles must have matching owner SIDs.
  READ_CONTROL is requested to inspect their descriptors. No descriptor, token,
  privilege or foreign object's security is modified. Matching ownership does
  not establish that the supplied PID actually created the mapping.
- A local stop event and periodic observations join both loops cooperatively.
  Stop has priority over a simultaneous request. Failed/unknown requests are
  acknowledged as failures and block further I/O; there is no blind replay.
  Peer process exit without its normal stop handshake fails with 1067 and does
  not authorize spooler completion.
- HTTP uses a fresh unnamed job binding. It does not carry a previous PJL job's
  named flag into the shared completion path. Mixed-mode original Windows
  behavior remains unverified. The previously documented factory count policy
  still consumes once per admitted state; internal raw mode is unchanged.
- Uncertain API completion/cleanup retains the view, handles and code references.
  A timed-out join can observe that same handle again. A failed close/free is
  never retried as if it were known not to have taken effect.

The existing completion-queue shutdown now publishes its stop flag and wake
under the same critical section used by the queue's stop check/event reset.
The saved pre-fix code fails a controlled interleaving; the fixed code passes.

Build with `tools/build_language_monitor_factory_win32.py`, passing `--arch x86`
or `--arch x64`, a new `--output` directory, and absolute `--clang`, `--dlltool`
and `--linker` paths. Homebrew lld can additionally need
`--linker-library-path`. Exact used commands are in each build JSON. The added
imports are seven KERNEL32 APIs and ADVAPI32 GetSecurityInfo/EqualSid.

Exports, MONITOR/MONITOREX and the six-DWORD snapshot remain unchanged. Rebuild
all sources together because internal stream state has a new counter. Both
outputs retain the provisional names and are unregistered partial builds.

Run host regressions from the source root:

```
python3 -B -m unittest -v test_language_monitor_factory test_language_monitor_shared test_language_monitor_queue_stop test_language_monitor_ipc test_language_monitor_cache test_language_monitor_workers test_language_monitor_reply test_language_monitor_system test_language_monitor_end test_language_monitor_stream test_language_monitor
```

Host/Pi Win32, spooler, mapping and pipe APIs are synthetic with real pthreads.
Factory cache files are disabled with UTEnc=4; independent cache models remain
in host regression. PE probes have only been built. Original exports/static
checks and synthetic success are not Windows or physical-printer acceptance.
