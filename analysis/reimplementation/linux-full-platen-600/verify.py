"""Run the opt-in Linux SANE path with disk-backed evidence and modeled USB."""
import argparse
from contextlib import ExitStack, contextmanager
import hashlib
import json
import os
from pathlib import Path
import resource
import signal
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
from types import SimpleNamespace
from unittest.mock import patch

from driver_reimplementation import scanner_capture_profile as profile, scanner_linux
from driver_reimplementation.scanner_capture import flatbed_settings
from driver_reimplementation.scanner_capture_files import encoded
from driver_reimplementation.scanner_settings import ScanRect
from driver_reimplementation.scanner_transport import ClaimResult, CloseResult, ReadResult, WriteResult
from driver_reimplementation.scanner_wire import ImageDataHeader
from test_scanner_capture import frame, settings
from tools import scan_capture_once, scan_capture_verify, scan_sane_worker


WIDTH, ROWS, STRIDE = 5100, 7014, 5120
FIXTURE_SETUP_TIMEOUT = 120
# The query, post-capture verification and C delivery have separate work.
FIXTURE_SCAN_TIMEOUT = profile.TOTAL_MS // 1000 + 300
ROOT = Path(__file__).resolve().parents[3]


def captured_frames(requested, mode):
    for operation in (0, 7, 2, 9, 10, 11):
        yield frame(operation, requested if operation == 9 else b'').to_wire()
    color = mode == 'RGB8'
    header = ImageDataHeader((10 if color else 6, 99, 77, 1, WIDTH, STRIDE)).to_wire()
    pending = bytearray()
    for row in range(ROWS):
        if color:
            for value in (row, 2 * row + 31, 3 * row + 47):
                pending.extend(bytes((value % 251,)) * WIDTH + b'X' * (STRIDE - WIDTH))
        else:
            pattern = bytes((row + 29 * column) % 251 for column in range(8))
            pending.extend((pattern * ((WIDTH + 7) // 8))[:WIDTH] + b'X' * (STRIDE - WIDTH))
        if len(pending) >= 327073:
            yield frame(5, header + pending[:327073]).to_wire()
            del pending[:327073]
    if pending:
        yield frame(5, header + pending).to_wire()
    for operation in (14, 13, 12, 1):
        yield frame(operation).to_wire()


class SimulatedNative:
    """Emit independently verifiable native facts without loading a device library."""
    def __init__(self, chunks, byte_limit, call_limit):
        self.chunks = iter(chunks)
        self.pending = b''
        self.history = []
        self.reserved = 0
        self.calls = 0
        self.byte_limit = byte_limit
        self.call_limit = call_limit
        self.possibly_inflight = False

    def record(self, operation, count=-1, data=b''):
        closed = int(operation == 'close')
        native = dict(result=0, native_rc=0, raw_count=count, count_known=int(operation in ('read', 'write')),
                      claim_attempted=1, claimed=1, release_attempted=closed, release_returned=closed, release_rc=0,
                      close_returned=closed, exit_returned=closed)
        self.history.append(SimpleNamespace(operation=operation, result=0, native=native, data=data))
        self.calls += 1

    def reserve(self, count):
        if self.reserved + count > self.byte_limit or self.calls >= self.call_limit:
            raise RuntimeError('Synthetic native limit exceeded')
        self.reserved += count

    def claim(self, _):
        self.record('open')
        return ClaimResult(self, True)

    def read(self, handle, maximum, _):
        if handle is not self:
            raise RuntimeError('Unexpected synthetic handle')
        capacity = min((maximum + 511) // 512 * 512, scanner_linux.USBFS_READ_BLOCK)
        self.reserve(capacity)
        if not self.pending:
            self.pending = next(self.chunks)
        length = min(capacity, maximum)
        data, self.pending = self.pending[:length], self.pending[length:]
        self.record('read', len(data), data)
        return ReadResult(data)

    def write(self, handle, data, _):
        if handle is not self:
            raise RuntimeError('Unexpected synthetic handle')
        self.reserve(len(data))
        self.record('write', len(data))
        return WriteResult(len(data))

    def close(self, handle, _):
        if handle is not self:
            raise RuntimeError('Unexpected synthetic handle')
        self.record('close')
        return CloseResult(True)

    def discard_history(self, count):
        del self.history[:count]


def run_worker(stage):
    template = settings()
    mode = sys.argv[1]
    profile_name = profile.NAME if mode == 'RGB8' else profile.GRAY_NAME
    if sys.argv[1:] != [mode, '600', '0', '0', '1169', '850', '--profile', profile_name]:
        raise RuntimeError('Unexpected full-platen worker arguments')
    requested = flatbed_settings(template, ScanRect(*profile.RECT), mode, dpi=600, profile=profile_name)
    calls = []
    lease_events = []
    query = SimulatedNative((frame(6, template.to_wire()).to_wire(),), scanner_linux.MAX_BYTES, scanner_linux.MAX_CALLS)
    capture = SimulatedNative(captured_frames(requested.to_wire(), mode), profile.NATIVE_BYTES, profile.NATIVE_CALLS)

    def native_factory(_library, address, **kwargs):
        if address != 7 or kwargs != ({'byte_budget':profile.NATIVE_BYTES,'call_budget':profile.NATIVE_CALLS} if calls else {}):
            raise RuntimeError('Unexpected native budget or address')
        calls.append(kwargs)
        return query if len(calls) == 1 else capture

    @contextmanager
    def synthetic_lease(_path):
        yield SimpleNamespace(begin=lease_events.append, settle=lambda:lease_events.append('settled'))

    def verify_capture(output, *args, **kwargs):
        started = time.monotonic()
        result = scan_capture_once.execute_capture(output, *args, **kwargs)
        captured = time.monotonic()
        manifest = json.loads((output / 'manifest.json').read_bytes())
        inventory = manifest['files']
        facts = dict(booked_bytes=capture.reserved, native_calls=capture.calls,
                     artifact_bytes=sum(item['bytes'] for item in inventory.values()),
                     capture_seconds=round(captured - started, 3))
        outcome = dict(
            result=result['result'], error=result.get('error'),
            reason=result.get('session_reason', result.get('reason')),
            transport_reason=result.get('transport_reason'), state=result.get('state'),
            transport_deadline_ms=result.get('transport_deadline_ms'),
            transport_fault_at_ms=result.get('transport_fault_at_ms'),
            manifest_sha256=result['manifest_sha256'], files=len(inventory), lease_events=lease_events,
            scan_may_have_started=result['scan_may_have_started'], protocol_complete=result['protocol_complete'],
            protocol_ownership=result['protocol_ownership'], local_closed=result['local_closed'],
            native_pending=result['native_pending'],
            partial_pixel_bytes=inventory.get('pixels.partial', {}).get('bytes', 0))
        (stage / 'capture-summary.json').write_text(json.dumps(facts | outcome))
        if result['result'] != 'scan-complete-and-closed':
            return result

        checked = scan_capture_verify.verify(output, encoded(result), b'', 0, result['plan'],
                                              expected_ids=(os.geteuid(), os.getegid()))
        verified = time.monotonic()
        if (checked['classification'] != 'known-scan-normal' or capture.pending or
                lease_events != ['scan-query', 'scan', 'settled'] or len(calls) != 2 or
                capture.reserved <= (scanner_linux.MAX_BYTES if mode == 'RGB8' else 16 * profile.MIB) or
                result['plan']['profile'] != profile_name or
                capture.calls != result['native_context_records']['capture']):
            raise RuntimeError('Incomplete synthetic scan receipt')
        (stage / 'receipt.json').write_text(json.dumps(dict(
            checked, **facts, peak_rss_KiB=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
            verification_seconds=round(verified - captured, 3))))
        return result

    with ExitStack() as stack:
        for owner, name, value in (
            (scan_sane_worker, 'CONFIG', stage), (scan_sane_worker, 'STATE', stage),
            (scan_sane_worker, 'MAINTENANCE_UID', os.geteuid()),
            (scan_sane_worker, 'configured_pin', lambda _:hashlib.sha256(template.to_wire()).hexdigest()),
            (scan_sane_worker, 'device_address', lambda:7), (scan_sane_worker, 'execute_capture', verify_capture),
            (scan_capture_once, 'require_paused', lambda _:None), (scan_capture_once, 'usb_lease', synthetic_lease),
            (scanner_linux, 'Library', lambda *_:None), (scanner_linux, 'LinuxBackend', native_factory),
        ):
            stack.enter_context(patch.object(owner, name, value))
        if (stage / 'no-space').is_file():
            stack.enter_context(patch.object(profile.os, 'fstatvfs', return_value=SimpleNamespace(
                f_bavail=1, f_frsize=4096, f_favail=profile.FREE_INODES)))
        status = scan_sane_worker.main([*sys.argv[1:], '--library', str(stage / 'sane-template.bin'),
                                        '--library-sha256', '0'*64, '--device-lock', str(stage / 'unused-lease')])
        if (stage / 'no-space').exists() and (status != scan_sane_worker.IO_ERROR or calls or lease_events):
            raise RuntimeError('Disk admission did not fail before native acquisition')
        return status


def run_probe(stage, binary, scenario):
    command = [stage / binary, scenario]
    started = time.monotonic()
    try:
        with subprocess.Popen(command, start_new_session=True) as process:
            try:
                status = process.wait(timeout=FIXTURE_SCAN_TIMEOUT)
            except BaseException:
                # Both subprocesses are fixture-only and share a process group.
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                process.wait()
                raise
            if status:
                raise subprocess.CalledProcessError(status, command)
        receipt = json.loads((stage / 'receipt.json').read_text())
        print(json.dumps(receipt), flush=True)
        return receipt
    except BaseException as exc:
        summary = stage / 'capture-summary.json'
        try:
            facts = json.loads(summary.read_text())
        except (OSError, ValueError):
            facts = {'capture_directories': sum(1 for _ in stage.glob('capture-*')),
                     'capture_summary': 'unavailable'}
        facts.update(probe_error=type(exc).__name__, probe_seconds=round(time.monotonic() - started, 3))
        if isinstance(exc, subprocess.CalledProcessError):
            facts['probe_exit_status'] = exc.returncode
        print(json.dumps(facts), file=sys.stderr, flush=True)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--sane-include', type=Path, required=True)
    args = parser.parse_args()
    with TemporaryDirectory(prefix='m1136-full-platen-') as directory:
        stage = Path(directory)
        (stage / 'sane-template.bin').write_bytes(settings().to_wire())
        worker = stage / 'worker'
        worker.write_text(f"""#!/usr/bin/python3
import runpy, sys
from pathlib import Path
sys.path.insert(0, {str(ROOT)!r})
raise SystemExit(runpy.run_path({__file__!r})['run_worker'](Path({directory!r})))
""")
        worker.chmod(0o500)
        source = Path(__file__).with_name('probe.c')
        for name in ('default', 'candidate', 'gray-candidate'):
            binary = stage / name
            command = ['cc', '-std=c11', '-Wall', '-Wextra', '-Werror', '-O2',
                       '-I', args.sane_include, '-I', ROOT/'driver_reimplementation/native',
                       f'-DM1136_SANE_WORKER="{worker}"']
            if name == 'candidate':
                command.append('-DM1136_SANE_FULL_PLATEN_600=1')
            if name == 'gray-candidate':
                command.append('-DM1136_SANE_FULL_PLATEN_600_GRAY=1')
            subprocess.run([*command, source, ROOT/'driver_reimplementation/native/scan_contrast.c', '-o', binary],
                           check=True, timeout=FIXTURE_SETUP_TIMEOUT)
        for name, argument in (('default', 'limited'), ('default', 'gray'), ('default', 'lineart'),
                               ('candidate', 'gray'), ('candidate', 'lineart'), ('candidate', 'crop'),
                               ('gray-candidate', 'limited'), ('gray-candidate', 'gray-rounded-right'),
                               ('gray-candidate', 'lineart-clipped-origin')):
            subprocess.run([stage/name, argument], check=True, timeout=FIXTURE_SETUP_TIMEOUT)
        for argument in ('clipped-right', 'clipped-origin', 'rounded-right', 'rounded-bottom'):
            subprocess.run([stage/'candidate', argument], check=True, timeout=FIXTURE_SETUP_TIMEOUT)
        (stage / 'no-space').touch()
        subprocess.run([stage/'candidate', 'no-space'], check=True, timeout=FIXTURE_SETUP_TIMEOUT)
        subprocess.run([stage/'gray-candidate', 'gray-no-space'], check=True, timeout=FIXTURE_SETUP_TIMEOUT)
        (stage / 'no-space').unlink()
        if list(stage.glob('capture-*')):
            raise RuntimeError('Rejected request started a synthetic capture')
        run_probe(stage, 'candidate', 'scan')
        gray = run_probe(stage, 'gray-candidate', 'scan-gray')
        lineart = run_probe(stage, 'gray-candidate', 'scan-lineart')
        if gray['pgm_sha256'] != lineart['pgm_sha256']:
            raise RuntimeError('Lineart altered the worker-side Gray8 capture')


if __name__ == '__main__':
    main()
