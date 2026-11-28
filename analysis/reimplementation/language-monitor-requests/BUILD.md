# PJL and application-request monitor jobs

This increment routes the acquired `ZlmsPJLPass` and `ZlmsAppRequest`
case-sensitive document-name prefixes through the existing class-3 lifecycle.
Additional name text is accepted, as with the original bounded prefix comparison.
The ordinary DOC_INFO_2 mode-1 channel path still takes precedence.

These jobs skip port-registry enumeration, timeout probing and zero-byte reads.
They use the existing unnamed PJL JOB prefix, user-data writes, delegated reads,
EOJ and spooler controls. They are not a raw byte-only passthrough. No reader
thread is started for class 3. The factory's explicit once-per-admitted-state
count policy remains in effect; raw internal compatibility mode is unchanged.

The HTTP shared-memory route (`ZlmsHttpServer`), its peer executable, optional
UI/model hooks, legacy platform support and the complete-driver goal remain open.
An HTTP request still returns error 50 before starting the lower job.

Cross-build with `tools/build_language_monitor_factory_win32.py`, supplying
`--arch x86` or `--arch x64`, a new `--output` directory, and absolute paths for
`--clang`, `--dlltool` and `--linker`. A macOS Homebrew lld may additionally need
`--linker-library-path`. The exact arguments and tool locations used for this
package are retained in each architecture's evidence build JSON.

Exports and output filenames remain unchanged: the two original monitor entries,
the provisional six-DWORD snapshot, `m1136_language_monitor_factory_partial.dll`
and its table probe. The package contains corresponding source and GPL text.

Run the host regressions from the source root:

```
python3 -B -m unittest -v test_language_monitor_factory test_language_monitor_ipc test_language_monitor_cache test_language_monitor_workers test_language_monitor_reply test_language_monitor_system test_language_monitor_end test_language_monitor_stream test_language_monitor
```

The factory fixture now includes exact/suffixed requests, case/short-name
near-misses, channel-mode precedence, failed StartDoc recovery, empty jobs,
multiple requests and both directions of switching between requests and bidi jobs.
It checks user bytes, binary replies, error-995 read handling, control ordering,
counts, close and module release. Host sanitizer and Pi checks use synthetic
Win32/spooler APIs with real pthreads. They do not execute the PE files or establish
Windows/physical-printer compatibility. This is an unregistered partial build.
