"""One fixed native consumables GET using the established sealed helpers.

Loaded by the isolated root bootstrap, never imported from a user path as root.
No printer job, scan image, cancel, reset, detach or automatic query retry.
"""
from contextlib import ExitStack
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import struct
import subprocess
import sys
from tools import print_first_page_window as window
from tools import print_first_page_live_status as live
from tools import print_first_page_issue as issue


def run(expected):
    def need(value, message):
        if not value:
            raise ValueError(message)
    need((os.uname().nodename, os.uname().machine, os.getuid(), os.geteuid(), struct.calcsize('P')) ==
         ('printpi', 'armv6l', 0, 0, 4), 'fixed isolated Pi root actor')
    need(sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode and os.getcwd() == '/', 'isolated root')
    path = Path(expected['directory'])
    need(path.parent == Path('/home/jamie/m1136-driver-builds') and
         re.fullmatch(r'nse-ews-live-[0-9]{8}-[0-9]{6}-[0-9a-f]{6}', path.name), 'fixed prepared path')
    s = path.lstat()
    need(stat.S_ISDIR(s.st_mode) and (s.st_uid, s.st_gid, stat.S_IMODE(s.st_mode)) == (1000, 1000, 0o700), 'private prepared directory')
    pins = dict(expected['source_pins'])
    pins['nse-ews-probe'] = expected['binary_sha256']
    def verify_files():
        for name, pin in pins.items():
            need('/' not in name and name not in ('.', '..'), 'flat prepared file')
            p = path/name
            f = p.lstat()
            need(stat.S_ISREG(f.st_mode) and f.st_nlink == 1 and
                 (f.st_uid, f.st_gid, stat.S_IMODE(f.st_mode)) ==
                 (1000, 1000, 0o500 if name == 'nse-ews-probe' else 0o400), 'prepared file metadata')
            need(hashlib.sha256(p.read_bytes()).hexdigest() == pin, 'prepared file digest')
    verify_files()
    root = path/'native-query-control'
    root.mkdir(mode=0o700, exist_ok=False)  # one consumed execution name
    result = dict(result='native-query-window-incomplete', child_spawned=False,
                  services_restored=False, printer_jobs=0, scan_images=0)
    with ExitStack() as stack:
        d = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
        stack.callback(os.close, d)
        meta = os.fstat(d)
        need((meta.st_uid, meta.st_gid, stat.S_IMODE(meta.st_mode)) == (0, 0, 0o700), 'root control metadata')
        logfd = os.open('events.jsonl', os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_CLOEXEC | os.O_NOFOLLOW, 0o600, dir_fd=d)
        stack.callback(os.close, logfd)
        os.fsync(d)
        sequence = 0
        def log(event, **fields):
            nonlocal sequence
            raw = (json.dumps(dict(sequence=sequence, event=event, **fields), sort_keys=True,
                              separators=(',', ':'), ensure_ascii=True) + '\n').encode()
            need(sequence < 96 and len(raw) <= 32768 and os.write(logfd, raw) == len(raw), 'root event write')
            os.fsync(logfd)
            sequence += 1
        original = None
        stopped = set()
        restored = set()
        child = None
        def states(restoring=False):
            rows = window.snapshot()
            for name, row in rows.items():
                before = original[name]
                need(all(row[k] == before[k] for k in ('LoadState', 'UnitFileState', 'Triggers', 'TriggeredBy')), 'unit configuration changed')
                if row['ActiveState'] == 'active':
                    need(name in restored if restoring else before['ActiveState'] == 'active' and name not in stopped, 'unexpected unit activation')
                    if not restoring:
                        need(row['InvocationID'] == before['InvocationID'], 'unit lifetime changed')
                else:
                    need(row['ActiveState'] == 'inactive', 'unit transition')
                    if not restoring:
                        stopped.add(name)
            return rows
        try:
            original = window.snapshot()
            status = live.survey()
            need(window.snapshot() == original and
                 status['queue_coverage'] == 'pinned-cups-2.4.2-valid-active-job-list', 'live idle bookends')
            address = int((Path('/sys/bus/usb/devices/1-1.3')/'devnum').read_text())
            need(address == expected['address'] and 1 <= address <= 127, 'fresh prepared device address')
            log('window-begin', units=original, queue=status['queue'], scanner=status['scanner'], address=address)
            for name in window.UNITS:
                if states()[name]['ActiveState'] == 'inactive':
                    continue
                log('stop-intent', unit=name)
                reply = window.control('stop', name)
                log('stop-return', unit=name, **reply)
                need(reply == dict(returncode=0, stdout_bytes=0, stderr_bytes=0) and
                     states()[name]['ActiveState'] == 'inactive', 'service stop')
            need(all(r['ActiveState'] == 'inactive' for r in states().values()), 'all units paused')
            log('paused-census', **issue.device_holders({'device': {'address': address}}))
            verify_files()
            out = os.open('child.stdout', os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_CLOEXEC | os.O_NOFOLLOW, 0o600, dir_fd=d)
            err = os.open('child.stderr', os.O_RDWR | os.O_CREAT | os.O_EXCL | os.O_CLOEXEC | os.O_NOFOLLOW, 0o600, dir_fd=d)
            stack.callback(os.close, out)
            stack.callback(os.close, err)
            os.fsync(d)
            log('child-spawn-intent', uid=1000, binary_sha256=expected['binary_sha256'], operation='fixed-consumables-GET')
            child = subprocess.Popen((str(path/'nse-ews-probe'), str(address), '--execute'),
                stdin=subprocess.DEVNULL, stdout=out, stderr=err, close_fds=True, cwd='/', env=window.ENV,
                user=1000, group=1000, extra_groups=os.getgrouplist('jamie', 1000))
            result['child_spawned'] = True
            code = window.wait_owned(child)
            os.fsync(out)
            os.fsync(err)
            stdout = os.pread(out, 262145, 0)
            stderr = os.pread(err, 4097, 0)
            log('child-wait-return', wait=code, stdout_bytes=len(stdout), stderr_bytes=len(stderr))
            result.update(child_wait=code, child_stdout_base64=base64.b64encode(stdout).decode(),
                          child_stderr_base64=base64.b64encode(stderr).decode())
            need(code in (0, 1) and len(stdout) <= 262144 and not stderr, 'bounded normal probe return')
            row = json.loads(stdout)
            need(row['operation'] == 1 and row['attempted'] == 1 and
                 not row['device_retained'] and row['dispose_called'] == 1 and row['dispose_result'] == 0,
                 'native object disposed')
            if row['open_ok']:
                need(row['close_called'] == 1 and row['close_result'] == 0 and
                     all(row['closed'][k] == 1 for k in ('release_attempted', 'release_returned', 'close_returned', 'exit_returned')) and
                     row['closed']['release_rc'] == 0, 'known native release and close')
            else:
                need(row['open_result'] != 0 and row['opened']['close_returned'] == 1 and
                     row['opened']['exit_returned'] == 1, 'failed open closed its native context')
            verify_files()
            need(all(r['ActiveState'] == 'inactive' for r in states().values()), 'services stayed paused')
            log('known-native-cleanup', run_ok=row['run_ok'], http_status=row['http_status'],
                stdout_sha256=hashlib.sha256(stdout).hexdigest())
            log('cleanup-census', **issue.device_holders({'device': {'address': address}}))
            for name in window.START_ORDER:
                if original[name]['ActiveState'] != 'active':
                    continue
                states(restoring=True)
                log('start-intent', unit=name)
                restored.add(name)
                if name == 'cups.service' and original['cups.socket']['ActiveState'] == 'active':
                    restored.add('cups.socket')
                reply = window.control('start', name)
                log('start-return', unit=name, **reply)
                need(reply == dict(returncode=0, stdout_bytes=0, stderr_bytes=0) and
                     states(restoring=True)[name]['ActiveState'] == 'active', 'service restore')
            final = states(restoring=True)
            need(all(final[n]['ActiveState'] == original[n]['ActiveState'] for n in window.UNITS), 'original active set restored')
            result.update(result='native-query-window-finished', services_restored=True,
                          native_query_ok=bool(row['run_ok']), original_units=original, final_units=final)
            log('window-finished', units=final, native_query_ok=bool(row['run_ok']))
        except BaseException as exc:
            if child is not None and child.returncode is None:
                window.wait_owned(child)
            result.update(error=type(exc).__name__, reason=str(exc)[:256])
            log('window-stopped', error=result['error'], reason=result['reason'])
            try:
                result['units'] = window.snapshot()
            except BaseException as status_error:
                result['unit_status_error'] = type(status_error).__name__
        size = os.fstat(logfd).st_size
        need(size <= 262144, 'bounded owned journal')
        events = os.pread(logfd, size, 0)
        need(len(events) == size, 'owned journal read')
        result['events_base64'] = base64.b64encode(events).decode()
    return result
