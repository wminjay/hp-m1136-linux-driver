#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Replay the retained RGB1200 fault prefix with a synthetic clock and no USB."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import stat
from tempfile import TemporaryDirectory

from driver_reimplementation.scanner_capture_profile import RGB_1200
from driver_reimplementation.scanner_capture_run import run
from driver_reimplementation.scanner_settings import ScanRect
from driver_reimplementation.scanner_transport import ReadResult
from driver_reimplementation.scanner_transport_simulation import ManualClock, ScriptedBackend
from driver_reimplementation.scanner_wire import Frame
from tools.scan_capture_package import read
from tools.scan_capture_verify import Artifacts


OWNERSHIP = 'lock-acknowledged-release-unconfirmed'


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read_small(path, limit):
    with path.open('rb') as stream:
        data = stream.read(limit + 1)
    require(len(data) <= limit, f'Unexpected size: {path.name}')
    return data


def replay(archive, receipt_path, receipt_pin):
    receipt = read_small(receipt_path, 65536)
    require(sha(receipt) == receipt_pin, 'Original child receipt SHA-256 mismatch')
    external = json.loads(receipt)
    plan = external['plan']
    require((plan['profile'], plan['mode'], plan['resolution_dpi'], tuple(plan['rect'])) ==
            (RGB_1200.capture, RGB_1200.mode, 1200, RGB_1200.rect), 'Expected the fixed RGB1200 plan')
    require(external['result'] == 'scan-not-completed' and external['scan_may_have_started'] is True and
            external['local_closed'] is True and external['protocol_ownership'] == OWNERSHIP and
            external['transport_backend_error'] == 'native:6;libusb:-7;release:0', 'Expected the original timeout')
    fd = os.open(archive, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        info = os.fstat(fd)
        require((info.st_uid, info.st_gid, stat.S_IMODE(info.st_mode)) == (1000, 1000, 0o700),
                'Expected a private Pi capture archive')
        manifest = read(fd, 'manifest.json', 128 * 1024, 0o600, owner=1000, group=1000)
        require(sha(manifest) == external['manifest_sha256'], 'Original manifest differs from the child receipt')
        inventory = json.loads(manifest)
        entries = inventory['files']
        require(inventory['schema'] == 'm1136-scan-artifacts-v1' and len(entries) <= 128 and
                not entries.keys() & {'image.ppm', 'image.pgm'}, 'Unexpected fault artifact inventory')
        files = Artifacts(fd, entries, (1000, 1000), 128 * 1024, 128 * 1024)

        def artifact(name, limit):
            return files.read_small(name, limit, f'Unexpected size: {name}')

        original = json.loads(artifact('result.json', 65536))
        require(all(external.get(key) == value for key, value in original.items()), 'Child and archive results differ')
        names = sorted(name for name in entries if name.startswith('frame-'))
        frames = [artifact(name, 132) for name in names]
        operations = [Frame.from_wire(data).header.operation for data in frames]
        require(operations == [0, 7, 2, 9, 10, 11], 'Unexpected fault prefix')
        prefix = b''.join(frames)
        events = [json.loads(line) for line in artifact('events.jsonl', 32768).splitlines()]
        require([row['sequence'] for row in events] == list(range(len(events))), 'Unexpected event sequence')
        capture = [row for row in events if row['event'] == 'native-return' and row['context'] == 'capture']
        require([row['index'] for row in capture] == list(range(14)), 'Unexpected capture call sequence')
        reads = [row for row in capture if row['operation'] == 'read']
        timeout = reads.pop()
        facts = timeout['native']
        require((timeout['result'], timeout['data_file'], facts['native_rc'], facts['count_known'], facts['raw_count']) ==
                (6, None, -7, 1, 0), 'Expected the historical zero-byte timeout')
        require(all(row['result'] == 0 for row in reads) and
                b''.join(artifact(row['data_file'], 132) for row in reads) == prefix,
                'Decoded frames differ from retained native reads')
        close = capture[-1]
        require(close['operation'] == 'close' and close['result'] == 0 and
                all(close['native'][key] == 1 for key in ('release_returned', 'close_returned', 'exit_returned')) and
                close['native']['release_rc'] == 0, 'Expected the historical local close')
        template = artifact('reviewed-template.bin', 100)
        settings = artifact('query-reply.bin', 132)
        query_command = artifact('query-command.bin', 32)
        sent = b''.join(artifact(f'command-{index:06d}.bin', 132) for index in range(3))
        files.check_inventory()
    finally:
        os.close(fd)

    clock = ManualClock()
    query = ScriptedBackend(clock, incoming=settings)

    class FaultPrefix(ScriptedBackend):
        def read(self, handle, size, timeout):
            if self.offset != len(prefix):
                return super().read(handle, size, timeout)
            self._record(('read', size, timeout))
            clock.value += timeout
            return ReadResult(b'', error='modeled first-image timeout')

    backend = FaultPrefix(clock, incoming=prefix)
    with TemporaryDirectory(prefix='m1136-rgb1200-replay-') as work:
        output = Path(work) / 'capture'
        # This is only the core state machine: no real qualification, device,
        # production lease, or service is consulted or changed by the model.
        result = run(output, template, ScanRect(*plan['rect']), lambda: query, clock=clock,
                     mode=plan['mode'], dpi=plan['resolution_dpi'], profile=plan['profile'],
                     capture_backend_factory=lambda: backend, authorize_start=lambda: None)
        require(b''.join(row[1] for row in backend.events if row[0] == 'write') == sent, 'Replay commands differ')
        require(b''.join(row[1] for row in query.events if row[0] == 'write') == query_command,
                'Replay settings request differs')
        require(backend.offset == len(prefix), 'Replay did not consume the retained prefix')
        waits = [row[2] for row in backend.events if row[0] == 'read']
        require(waits[:-1] == [30_000] * 7 and waits[-1] == 90_000, 'First-image deadline policy mismatch')
        require(result['result'] == 'scan-not-completed' and result['transport_first_image_wait'] is True and
                result['transport_deadline_ms'] == result['transport_fault_at_ms'] and result['safe_to_retry'] is False and
                result['protocol_ownership'] == OWNERSHIP and result['local_closed'] is True and
                result['query_local_closed'] is True and not (output / 'image.ppm').exists(), 'Unexpected model outcome')
    return dict(scope='verified historical failure prefix, modeled timing only; no USB',
                manifest_sha256=external['manifest_sha256'], historical_native_timeout=True,
                observed_operations=operations, replay_read_timeouts_ms=waits, model_ownership=result['protocol_ownership'],
                model_local_closed=result['local_closed'], model_image_published=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    parser.add_argument('child_stdout', type=Path)
    parser.add_argument('--child-sha256', required=True)
    args = parser.parse_args()
    try:
        print(json.dumps(replay(args.archive, args.child_stdout, args.child_sha256), sort_keys=True))
    except (KeyError, OSError, ValueError, RuntimeError) as error:
        parser.exit(2, f'Replay rejected: {error}\n')


if __name__ == '__main__':
    main()
