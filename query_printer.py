#!/usr/bin/env python3
"""One-shot, query-only M1136 diagnostic. Dry-run unless --execute is given.

Uses the UEL framing already used by installed HPLIP's StatusType8.
No SET/DEFAULT/RESET commands, USB resets, jobs or firmware operations.
Temporarily pauses an idle CUPS queue, always attempts to restore it.
"""
from __future__ import annotations
import argparse
import datetime
import json
import os
import signal
import subprocess
import time

from device_protocol import parse_pjl_messages

QUEUE = 'HP_M1136'
URI = 'hp:/usb/HP_LaserJet_Professional_M1136_MFP?serial=000000000QHDAGR6PR1a'
VARIABLES = ('POWERSAVETIME', 'INACTIVEOFFTIME')
STATUS_QUERIES = ('STATUS', 'PAGECOUNT')
UEL = b'\x1b%-12345X'


def query_packet(variable: str) -> bytes:
    if variable in VARIABLES:
        command_body = f'@PJL INQUIRE {variable}\r\n'
    elif variable in STATUS_QUERIES:
        command_body = f'@PJL INFO {variable}\r\n'
    else:
        raise ValueError('Only the four audited read queries are allowed')
    return UEL + command_body.encode('ascii') + UEL


def match_reply(variable: str, received: bytes) -> dict | None:
    """Only match complete, explicitly identified replies; ignore partial tails."""
    if variable not in VARIABLES + STATUS_QUERIES:
        raise ValueError('Unknown query')
    end = received.rfind(b'\x0c') + 1
    if end == 0:
        return None
    for message in reversed(parse_pjl_messages(received[:end])):
        if variable in VARIABLES and message['kind'] == 'setting' and message['name'] == variable:
            return {'value': message['value']}
        if variable == 'PAGECOUNT' and message['kind'] == 'pagecount':
            return {'value': message['value']}
        if variable == 'STATUS' and message['kind'] == 'status' and message['header'] == '@PJL INFO STATUS':
            return {'status_code': message['code'], 'online': message['online'],
                    'display': message['display'], 'fields': message['fields']}
    return None


def command(*args: str) -> str:
    return subprocess.check_output(args, text=True, timeout=10,
                                   env={**os.environ, 'LC_ALL': 'C'}).strip()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--execute', action='store_true')
    ap.add_argument('--group', choices=('power', 'status'), default='power',
                    help='power: existing two settings; status: INFO STATUS and PAGECOUNT only')
    args = ap.parse_args()
    queries = VARIABLES if args.group == 'power' else STATUS_QUERIES
    if not args.execute:
        print(json.dumps({'mode': 'dry-run', 'group': args.group, 'packets': {
            v: repr(query_packet(v)) for v in queries}}, indent=2))
        return 0
    if os.geteuid() != 0:
        raise SystemExit('Run this one-shot diagnostic via sudo on the Pi.')
    import hpmudext as h
    if command('/usr/bin/lpstat', '-W', 'not-completed', '-o', QUEUE):
        raise SystemExit('Refusing: unfinished jobs exist.')
    state = command('/usr/bin/lpstat', '-p', QUEUE)
    if ' is idle.' not in state or 'enabled since' not in state:
        raise SystemExit('Refusing: printer queue is not idle and enabled: '+state)
    if URI not in command('/usr/bin/lpstat', '-v', QUEUE):
        raise SystemExit('Refusing: unexpected queue device URI.')

    report = {'started': datetime.datetime.now().astimezone().isoformat(),
              'queue': QUEUE, 'before': state, 'query_only': True, 'group': args.group,
              'results': {}, 'errors': []}
    dd = channel = None
    paused = False
    def stop(signum, frame):
        raise TimeoutError(f'Diagnostic interrupted: signal {signum}')
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    signal.signal(signal.SIGALRM, stop)
    signal.alarm(40)
    try:
        # Mark restoration necessary before the state-changing command.
        paused = True
        command('/usr/sbin/cupsdisable', '-r', 'Brief read-only device query', QUEUE)
        if command('/usr/bin/lpstat', '-W', 'not-completed', '-o', QUEUE):
            raise RuntimeError('A job arrived during the idle check; aborting query and restoring queue')
        rc, opened = h.open_device(URI, h.HPMUD_RAW_MODE)
        if rc != h.HPMUD_R_OK:
            raise RuntimeError(f'open_device returned {rc}')
        dd = opened
        rc, identity = h.get_device_id(dd)
        identity_text = identity.decode('ascii', errors='replace') if isinstance(identity, bytes) else identity
        if rc != h.HPMUD_R_OK or 'MDL:HP LaserJet Professional M1136 MFP;' not in identity_text:
            raise RuntimeError('Device identity check failed')
        report['identity'] = identity_text
        rc, opened = h.open_channel(dd, h.HPMUD_S_PRINT_CHANNEL)
        if rc != h.HPMUD_R_OK:
            raise RuntimeError(f'open_channel returned {rc}')
        channel = opened
        for variable in queries:
            packet = query_packet(variable)
            result = {'request_hex': packet.hex(), 'request_repr': repr(packet), 'reads': []}
            report['results'][variable] = result
            rc, count = h.write_channel(dd, channel, packet)
            result['write_rc'] = rc
            result['bytes_written'] = count
            if rc != h.HPMUD_R_OK or count != len(packet):
                raise RuntimeError(f'Incomplete query write for {variable}: {rc}/{count}')
            received = bytearray()
            observation = None
            started = time.monotonic()
            for _ in range(5):
                rc, data = h.read_channel(dd, channel, 4096, 2)
                if not isinstance(data, bytes):
                    raise TypeError('Unexpected hpmud read type')
                result['reads'].append({'rc': rc, 'bytes': len(data)})
                received.extend(data)
                if len(received) > 16384:
                    raise RuntimeError('Response exceeds diagnostic size limit')
                result['response_hex'] = bytes(received).hex()
                result['response_repr'] = repr(bytes(received))
                observation = match_reply(variable, bytes(received))
                if rc not in (h.HPMUD_R_OK, h.HPMUD_R_IO_TIMEOUT):
                    raise RuntimeError(f'Query read error for {variable}: {rc}')
                if observation is not None:
                    result.update(observation)
                    break
                if rc == h.HPMUD_R_IO_TIMEOUT:
                    break
            result['elapsed_seconds'] = round(time.monotonic()-started, 3)
            result['response_hex'] = bytes(received).hex()
            result['response_repr'] = repr(bytes(received))
            if observation is None:
                result['status'] = 'no-confirmed-value'
            else:
                result['status'] = 'value-received'
    except Exception as exc:
        report['errors'].append(f'{type(exc).__name__}: {exc}')
    finally:
        signal.alarm(0)
        if channel is not None:
            try:
                report['close_channel_rc'] = h.close_channel(dd, channel)
            except Exception as exc:
                report['errors'].append(f'close_channel: {exc}')
        if dd is not None:
            try:
                report['close_device_rc'] = h.close_device(dd)
            except Exception as exc:
                report['errors'].append(f'close_device: {exc}')
        if paused:
            try:
                command('/usr/sbin/cupsenable', QUEUE)
                report['after'] = command('/usr/bin/lpstat', '-p', QUEUE)
            except Exception as exc:
                report['errors'].append(f'QUEUE RESTORE FAILED: {exc}')
        report['finished'] = datetime.datetime.now().astimezone().isoformat()
        print(json.dumps(report, ensure_ascii=False, indent=2), flush=True)
    success = not report['errors'] and all(
        report['results'].get(v, {}).get('status') == 'value-received' for v in queries)
    return 0 if success else 1


if __name__ == '__main__':
    raise SystemExit(main())
