# SPDX-License-Identifier: GPL-2.0-or-later
"""Launch one sealed reconnect GET6 probe as printpi's ordinary account."""
import fcntl
import grp
import os
from pathlib import Path
import pwd
import re
import selectors
import stat
import subprocess
import tempfile
import time

from tools import print_first_page_window as window
from tools import scan_strip_package as package
from tools.scan_capture_package import sha256_pin
from tools.scan_strip_launcher import _write


RUNTIME = Path('/run')
TIMEOUT = 45
OUTPUT_LIMIT = 1024
PROBE_SOURCES = ('tools/scan_reconnect_probe.py', 'tools/scan_strip_reconnect_probe.py')
PACKAGE_SOURCES = tuple(name for name in package.SOURCES if name.startswith('driver_reimplementation/')) + (
    'tools/scan_capture_once.py', 'tools/scan_capture_package.py', 'tools/scan_capture_verify.py',
    'tools/scan_configure_verify.py', 'tools/scan_sane_1200.py',
)
FAILURES = {b'setup\n', b'lease\n', b'identity\n', b'claim\n', b'write\n', b'read\n', b'reply\n', b'close\n'}
CHILD = '''
import sys
sys.path.insert(0, sys.argv[1])
from tools import scan_strip_reconnect_probe
raise SystemExit(scan_strip_reconnect_probe.main(sys.argv[2:]))
'''


def _child_arguments(verdict, lease_fd):
    package.need(type(lease_fd) is int and lease_fd >= 3 and
                 fcntl.fcntl(lease_fd, fcntl.F_GETFL) & os.O_ACCMODE == os.O_RDONLY,
                 'Inherited strip recovery lease must be read-only')
    address, phase = verdict['new_address'], verdict['retained_phase']
    boot = verdict['connection']['boot_id']
    node, port, lease = (verdict[key] for key in ('node_identity', 'port_identity', 'lease_identity'))
    package.need(verdict.get('restoration_authorized') is False and
                 type(address) is int and 1 <= address <= 127 and phase in ('scan-settings', 'scan-query', 'scan') and
                 type(boot) is str and re.fullmatch('[0-9a-f]{32}', boot) and
                 all(type(parts) in (tuple, list) and len(parts) == length and
                     all(type(item) is int and item >= 0 for item in parts)
                     for parts, length in ((node, 3), (port, 2), (lease, 2))),
                 'Exact reviewed strip reconnect verdict required')
    info = os.fstat(lease_fd)
    package.need(stat.S_ISREG(info.st_mode) and (info.st_dev, info.st_ino) == tuple(lease),
                 'Inherited lease differs from strip reconnect verdict')
    return ('--address', str(address), '--phase', phase, '--boot-id', boot, '--node-identity', *map(str, node),
            '--port-identity', *map(str, port), '--lease-fd', str(lease_fd))


def _capture(child):
    deadline = time.monotonic() + TIMEOUT
    streams = {'stdout': bytearray(), 'stderr': bytearray()}
    timed_out = exceeded = False
    try:
        with selectors.DefaultSelector() as reads:
            reads.register(child.stdout, selectors.EVENT_READ, 'stdout')
            reads.register(child.stderr, selectors.EVENT_READ, 'stderr')
            while reads.get_map():
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise subprocess.TimeoutExpired(child.args, TIMEOUT)
                for key, _ in reads.select(remaining):
                    target = streams[key.data]
                    data = os.read(key.fd, OUTPUT_LIMIT + 1 - len(target))
                    if not data:
                        reads.unregister(key.fileobj)
                        continue
                    target.extend(data)
                    if len(target) > OUTPUT_LIMIT:
                        exceeded = True
                        break
                if exceeded:
                    break
        if not exceeded:
            child.wait(timeout=max(0, deadline - time.monotonic()))
    except subprocess.TimeoutExpired:
        timed_out = True
    finally:
        if child.returncode is None:
            try:
                child.kill()
            finally:
                window.wait_owned(child)
    stdout, stderr = bytes(streams['stdout']), bytes(streams['stderr'])
    stage = stdout.decode('ascii').strip() if child.returncode == 2 and not stderr and stdout in FAILURES else None
    return dict(returncode=child.returncode, stdout_bytes=len(stdout), stderr_bytes=len(stderr),
                timed_out=timed_out, output_limit_exceeded=exceeded,
                ok=child.returncode == 0 and not (timed_out or exceeded or stdout or stderr), stage=stage)


def probe(files, verdict, lease_fd, *, expected_library_sha256, probe_sources):
    """Run the ordinary child from verified bytes and return its owned wait facts.

    The caller supplies the two independently sealed probe modules. It must
    retain the original lease and independently decide whether recovery can
    proceed. Timeout and overflow counts describe only the bounded bytes read.
    """
    meta = RUNTIME.lstat()
    package.need((os.getuid(), os.geteuid(), os.getgid(), os.getegid()) == (0, 0, 0, 0) and
                 stat.S_ISDIR(meta.st_mode) and (meta.st_uid, meta.st_gid) == (0, 0) and not meta.st_mode & 0o022,
                 'Root-controlled strip recovery runtime directory')
    package.need(set(files) == set(package.FILES) and set(probe_sources) == set(PROBE_SOURCES),
                 'Independently verified strip recovery input inventories')
    library = files[package.LIBRARY]
    package.need(sha256_pin(expected_library_sha256) and type(library) is bytes and
                 1024 <= len(library) <= package.MAX_FILE_BYTES and
                 package.digest(library) == expected_library_sha256, 'Reviewed native strip recovery library bytes')
    sources = {**{name: files[name] for name in PACKAGE_SOURCES}, **probe_sources}
    package.need(all(type(raw) is bytes and 0 < len(raw) <= package.MAX_FILE_BYTES for raw in sources.values()),
                 'Bounded strip recovery source bytes')
    arguments = _child_arguments(verdict, lease_fd)
    account = pwd.getpwnam('jamie')
    uid, gid = package.PACKAGE_IDS
    package.need((account.pw_uid, account.pw_gid) == (uid, gid), 'Fixed ordinary strip recovery account')
    groups = tuple(grp.getgrnam(name).gr_gid for name in ('lp', 'scanner'))

    with tempfile.TemporaryDirectory(prefix='m1136-strip-reconnect-', dir=RUNTIME) as temporary:
        root = Path(temporary)
        for name in ('tools', 'driver_reimplementation'):
            directory = root / name
            directory.mkdir(mode=0o755)
            directory.chmod(0o755)
        for name, raw in sources.items():
            _write(root / name, raw, 0o444)
        _write(root / 'tools/__init__.py', b'', 0o444)
        path = root / package.LIBRARY
        _write(path, library, 0o555)
        root.chmod(0o755)
        current = RUNTIME.lstat()
        package.need(os.path.samestat(meta, current) and (meta.st_mode, meta.st_uid, meta.st_gid) ==
                     (current.st_mode, current.st_uid, current.st_gid), 'Strip recovery runtime directory changed')
        command = ('/usr/bin/python3.11', '-I', '-S', '-B', '-c', CHILD, str(root), *arguments,
                   '--library', str(path), '--library-sha256', expected_library_sha256)
        with subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              cwd='/', env=window.ENV, close_fds=True, user=uid, group=gid, extra_groups=groups,
                              pass_fds=(lease_fd,)) as child:
            result = _capture(child)
    return dict(result, library_sha256=expected_library_sha256)
