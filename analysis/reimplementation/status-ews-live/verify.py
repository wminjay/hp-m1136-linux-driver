"""Verify existing native EWS wire/cleanup evidence; never issue another query."""
from pathlib import Path
import base64
import hashlib
import json
import sys
import struct
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
from driver_reimplementation.management_protocol import http_reply
HERE = Path(__file__).resolve().parent


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def main():
    for directory in ('preparation', 'execution', 'collection'):
        work = HERE/directory
        receipt = read(work/'ssh-result.json')
        assert receipt['ssh_wait'] == 0
        for name in ('ssh.stdout', 'ssh.stderr'):
            raw = (work/name).read_bytes()
            assert receipt[name] == dict(bytes=len(raw), sha256=sha(raw))
        assert not (work/'ssh.stderr').read_bytes()
        assert sha((work/'remote.py').read_bytes()) == read(work/'ssh-intent.json')['payload_sha256']
    prepared = read(HERE/'preparation/ssh.stdout')
    assert prepared['result'] == 'native-EWS-live-probe-prepared'
    assert all(c['wait'] == 0 for c in prepared['commands'])
    assert len(prepared['commands']) == 5 and prepared['binary_bytes'] == 31508
    collected = read(HERE/'collection/ssh.stdout')
    assert collected['result'] == 'read-only-owned-build-collection'
    assert collected['root_invocations'] == 0 and not collected['usb_opened'] and not collected['services_modified']
    for name, encoded in collected['files'].items():
        assert base64.b64decode(encoded, validate=True) == (HERE/'binary-evidence'/name).read_bytes()
    binary = (HERE/'binary-evidence/nse-ews-probe').read_bytes()
    assert len(binary) == 31508 and sha(binary) == prepared['binary_sha256']
    assert binary[:7] == b'\x7fELF\x01\x01\x01' and struct.unpack_from('<H', binary, 18)[0] == 40
    header = struct.unpack_from('<16sHHIIIIIHHHHHH', binary)
    sections = [struct.unpack_from('<10I', binary, header[6]+i*header[11]) for i in range(header[12])]
    dynamic = next(s for s in sections if s[1] == 6)
    strings = sections[dynamic[6]]
    dynstr = binary[strings[4]:strings[4]+strings[5]]
    tags = [struct.unpack_from('<II', binary, offset) for offset in range(dynamic[4], dynamic[4]+dynamic[5], dynamic[9])]
    needed = [dynstr[value:dynstr.index(0, value)].decode('ascii') for tag, value in tags if tag == 1]
    assert set(needed) == {'libusb-1.0.so.0', 'libc.so.6'}
    assert any(tag == 30 and value & 8 for tag, value in tags)  # BIND_NOW
    segments = [struct.unpack_from('<8I', binary, header[5]+i*header[9]) for i in range(header[10])]
    assert any(p[0] == 0x6474e552 for p in segments)  # GNU_RELRO
    stacks = [p for p in segments if p[0] == 0x6474e551]
    assert len(stacks) == 1 and not stacks[0][6] & 1
    for name, pin in prepared['source_pins'].items():
        current = HERE/'probe.c' if name == 'probe.c' else ROOT/'driver_reimplementation/native'/name
        assert sha(current.read_bytes()) == pin == sha((HERE/'preparation/sources'/name).read_bytes())
    outer = read(HERE/'execution/ssh.stdout')
    assert outer['root_wait'] == 0 and not outer['root_stderr']
    result = json.loads(outer['root_stdout'])
    assert result['result'] == 'native-query-window-finished' and result['child_wait'] == 0
    assert result['native_query_ok'] and result['services_restored'] and result['child_spawned']
    artifacts = HERE/'artifacts'
    for key, name in (('child_stdout_base64', 'child.stdout'), ('child_stderr_base64', 'child.stderr'), ('events_base64', 'events.jsonl')):
        assert base64.b64decode(result[key], validate=True) == (artifacts/name).read_bytes()
    row = read(artifacts/'child.stdout')
    assert not (artifacts/'child.stderr').read_bytes()
    assert row['operation'] == row['attempted'] == row['run_ok'] == row['open_ok'] == row['exchange_ok'] == 1
    assert row['close_called'] == row['dispose_called'] == 1 and not row['device_retained']
    assert row['open_result'] == row['close_result'] == row['dispose_result'] == row['exchange_error'] == 0
    assert row['request_bytes'] == row['written_bytes'] == row['written']['raw_count'] == 114
    assert row['read_calls'] == 1 and row['read_bytes'] == row['read']['raw_count'] == 3121
    assert row['written']['count_known'] == row['read']['count_known'] == 1
    assert all(row['closed'][k] == 1 for k in ('release_attempted', 'release_returned', 'close_returned', 'exit_returned'))
    assert row['closed']['release_rc'] == row['closed']['result'] == 0
    request = bytes.fromhex(row['request_hex'])
    raw = bytes.fromhex(row['raw_http_hex'])
    assert request == (artifacts/'request.bin').read_bytes() == (ROOT/'analysis/focused/fixtures/status-ews-serial-request.bin').read_bytes()
    assert raw == (artifacts/'response-http.bin').read_bytes() and len(raw) == 3121
    assert raw not in binary
    response = http_reply(raw)
    assert response['status'] == row['http_status'] == 200 and row['response_done'] == 1
    body = response['body']
    tree = ET.fromstring(body)
    cc = 'http://www.hp.com/schemas/imaging/con/ledm/consumableconfigdyn/2007/11/19'
    dd = 'http://www.hp.com/schemas/imaging/con/dictionaries/1.0/'
    assert tree.tag == '{'+cc+'}ConsumableConfigDyn'
    serial = tree.find('{'+cc+'}ConsumableInfo/{'+dd+'}SerialNumber')
    assert serial is not None and serial.text is not None
    value = int(serial.text.strip(), 10)
    expected = min(max(value, -2147483648), 2147483647) & 0xffffffff
    assert row['serial_parsed'] == row['serial_present'] == 1 and row['serial'] == expected
    (artifacts/'response-body.xml').write_bytes(body)
    events = [json.loads(line) for line in (artifacts/'events.jsonl').read_bytes().splitlines()]
    assert [e['sequence'] for e in events] == list(range(len(events)))
    assert len([e for e in events if e['event'] == 'child-spawn-intent']) == 1
    assert events[-1]['event'] == 'window-finished'
    stops = [e for e in events if e['event'] == 'stop-return']
    starts = [e for e in events if e['event'] == 'start-return']
    # Stopping cups.socket also stops its dependent service/path. Four active
    # units need only two explicit stop commands in this observed window.
    assert {e['unit'] for e in stops} == {'cups.socket', 'airsaned.service'}
    assert len(starts) == 4 and len({e['unit'] for e in starts}) == 4
    assert all(e['returncode'] == e['stdout_bytes'] == e['stderr_bytes'] == 0 for e in (*stops, *starts))
    original, final = result['original_units'], result['final_units']
    assert len(original) == len(final) == 4 and set(original) == set(final)
    for name in original:
        assert original[name]['ActiveState'] == final[name]['ActiveState'] == 'active'
        assert all(original[name][key] == final[name][key] for key in ('LoadState', 'UnitFileState', 'Triggers', 'TriggeredBy'))
    pins = {p.name:dict(bytes=p.stat().st_size, sha256=sha(p.read_bytes())) for p in sorted(artifacts.iterdir())}
    for p in artifacts.iterdir():
        p.chmod(0o600)
    (HERE/'artifact-pins.json').write_text(json.dumps(pins, indent=2)+'\n')
    checked = dict(result='PASS-native-EWS-normal-fixed-GET-and-known-cleanup', binary_sha256=prepared['binary_sha256'],
        request_bytes=114, request_sha256=sha(request), raw_bytes=len(raw), raw_sha256=sha(raw),
        body_bytes=len(body), body_sha256=sha(body), http_status=200,
        independent_Python_HTTP_XML_match=True, serial=expected, native_write_calls=1,
        native_read_calls=1, root_wait=0, native_child_wait=0, root_events=len(events),
        stop_commands=len(stops), start_commands=len(starts), original_units_restored=4,
        aggregate_ssh_seconds=read(HERE/'execution/ssh-result.json')['seconds'],
        collected_ELF_bits=32, collected_ELF_machine='ARM', direct_needed=needed,
        full_response_not_embedded_in_probe=True,
        matches_previous_consumables_fixture=raw == (ROOT/'analysis/focused/fixtures/captured-consumables-http.bin').read_bytes(),
        physical_error_cancel_coverage=False, print_jobs_sent=0, scan_images=0,
        Windows_EWS_kernel_loads=0, driver_complete=False)
    (HERE/'independent-verification.json').write_text(json.dumps(checked, indent=2)+'\n')
    print(json.dumps(checked))


if __name__ == '__main__':
    main()
