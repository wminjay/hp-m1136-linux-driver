"""Verify existing local receipts/bytes only; do not contact Pi or operate a VM."""
from pathlib import Path
import base64
import hashlib
import json
import struct
import zipfile

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent


def read(path):
    return json.loads(path.read_bytes())


def sha(data):
    return hashlib.sha256(data).hexdigest()


def check(path, pin):
    data = path.read_bytes()
    assert len(data) == pin['bytes'] and sha(data) == pin['sha256'], str(path)


def elf_needed(raw):
    assert raw[:7] == b'\x7fELF\x01\x01\x01' and struct.unpack_from('<H',raw,18)[0] == 40
    header = struct.unpack_from('<16sHHIIIIIHHHHHH',raw)
    sections = [struct.unpack_from('<10I',raw,header[6]+i*header[11]) for i in range(header[12])]
    dynamic = next(s for s in sections if s[1] == 6)
    strings = sections[dynamic[6]]
    text = raw[strings[4]:strings[4]+strings[5]]
    needed = []
    for at in range(dynamic[4],dynamic[4]+dynamic[5],dynamic[9]):
        tag,value = struct.unpack_from('<II',raw,at)
        if tag == 1:
            needed.append(text[value:text.index(0,value)].decode())
    assert set(needed) <= {'libc.so.6','libpthread.so.0','libgcc_s.so.1','libm.so.6','libatomic.so.1'}
    return needed


def main():
    previous = read(HERE/'previous-source-pins.json')
    baseline = read(HERE/'baseline.json')
    assert len(previous) == baseline['previous_inputs'] == 484
    changes = sorted(n for n,h in previous.items() if sha((ROOT/n).read_bytes()) != h)
    assert set(changes) == set(baseline['planned_changes']), changes
    for name in changes:
        assert sha((HERE/'before'/name).read_bytes()) == previous[name]
    host = read(HERE/'host-final.json')
    assert host['wait'] == 0 and (host['context_scenarios'],host['ipc_scenarios'],host['factory_scenarios']) == (53,72,92)
    assert b'Ran 7 tests' in (HERE/'host-final.stderr').read_bytes() and b'\nOK\n' in (HERE/'host-final.stderr').read_bytes()
    for name,pin in host['source_pins'].items():
        assert sha((ROOT/name).read_bytes()) == pin
    assert read(HERE/'before-regression/result.json')['notify_wait'] != 0
    assert all(row['wait'] != 0 for row in read(HERE/'stop-before-regression/result.json')['commands'])

    for directory in ('pi-model-v3','pi-model-v3-collection'):
        work = HERE/directory
        receipt = read(work/'ssh-result.json')
        assert receipt['ssh_wait'] == 0
        for name in ('ssh.stdout','ssh.stderr'):
            check(work/name,receipt[name])
        assert not (work/'ssh.stderr').read_bytes()
        assert sha((work/'remote.py').read_bytes()) == read(work/'ssh-intent.json')['payload_sha256']
    pi = read(HERE/'pi-model-v3/ssh.stdout')
    assert pi['result'] == 'PASS-ARMv6-32bit-API-replacement-models'
    assert pi['uid'] == 1000 and pi['pointer_bytes'] == 4
    assert not pi['root_invocations'] and not pi['USB_opened'] and not pi['services_modified']
    assert len(pi['commands']) == 225 and len(pi['artifacts']) == 6
    cases = 0
    for row in pi['commands']:
        assert row['wait'] == 0
        for name in ('stdout','stderr'):
            data = base64.b64decode(row[name]['base64'],validate=True)
            assert row[name]['bytes'] == len(data) and row[name]['sha256'] == sha(data)
            if name == 'stderr':
                assert not data
        if row['label'].startswith(('context-O0-','context-O2-','ipc-O0-','ipc-O2-','factory-O0-','factory-O2-')):
            cases += 1
    assert cases == 212
    source_pins = read(HERE/'pi-model-v3/source-pins.json')
    assert {Path(name).name:pin for name,pin in source_pins.items()} == pi['source_pins']
    for name,pin in source_pins.items():
        assert sha((ROOT/name).read_bytes()) == pin
        assert sha((HERE/'pi-model-v3/sources'/Path(name).name).read_bytes()) == pin
    collection = read(HERE/'pi-model-v3-collection/ssh.stdout')
    assert collection['result'] == 'read-only-six-owned-ELF-collection'
    assert collection['model_executions'] == collection['root_invocations'] == 0
    assert set(collection['files']) == set(pi['artifacts'])
    artifacts = HERE/'pi-ELF-evidence'
    artifacts.mkdir(mode=0o700,exist_ok=True)
    needed = {}
    for name,row in collection['files'].items():
        data = base64.b64decode(row['base64'],validate=True)
        assert pi['artifacts'][name] == dict(bytes=len(data),sha256=sha(data))
        needed[name] = elf_needed(data)
        (artifacts/name).write_bytes(data)
        (artifacts/name).chmod(0o600)  # data inspection only; never execute on Mac

    for row in read(HERE/'build-final-results.json'):
        assert row['wait'] == 0
        for stream in ('stdout','stderr'):
            assert sha((HERE/'builds-final'/(row['label']+'.'+stream)).read_bytes()) == row[stream+'_sha256']
        manifest = read(HERE/'builds-final'/row['label']/'build-result.json')
        assert manifest['status_context_replay'] and manifest['IPC_layout_ABI'] == 2
        assert all(command['wait'] == 0 for command in manifest['commands'])
    pe_audits = read(HERE/'pe-audits.json')
    assert len(pe_audits) == 4 and all(row['result'] == 'PASS-PE-structure-and-private-ABI-version-only' for row in pe_audits.values())
    source = read(HERE/'source-rebuild-result.json')
    assert source['result'] == 'PASS-source-only-eight-PE-rebuild' and source['files'] == 49
    check(ROOT/source['path'],source['archive'])
    with zipfile.ZipFile(ROOT/source['path']) as bundle:
        pins = json.loads(bundle.read('SOURCE-PINS.json'))
        assert len(bundle.namelist()) == 49 and len(pins) == 48
        for name,pin in pins.items():
            data = bundle.read(name)
            assert pin == dict(bytes=len(data),sha256=sha(data))
            assert data == (HERE/'source-only-rebuild'/name).read_bytes()
            if name not in ('README.md','BUILD.md'):
                assert data == (ROOT/name).read_bytes()
        actual_inputs = set(pins)-{'README.md','BUILD.md'}
    for row in source['build_groups']:
        assert row['wait'] == 0 and row['PE_byte_identical']
        for name,pin in row['artifacts'].items():
            a = HERE/'builds-final'/row['label']/name
            b = HERE/'source-rebuild-builds'/row['label']/name
            check(a,pin)
            assert a.read_bytes() == b.read_bytes()
            check(a,pe_audits[row['label']]['artifacts'][name])

    image = read(HERE/'probe-media-v3-image.json')
    check(ROOT/image['path'],image)
    assert not image['mounted_in_VM'] and image['executed_cases'] == 0
    media = ROOT/'toolchain/windows-driver-lab/probe-media-v3'
    media_pins = read(HERE/'probe-media-v3-inputs.json')
    assert len(media_pins) == 120
    for name,pin in media_pins.items():
        check(media/name,pin)
    manifest = read(media/'tests-manifest.json')
    assert manifest == read(HERE/'windows-probe-manifest.json') and len(manifest['cases']) == 37
    for case in manifest['cases']:
        for pin in case['files']:
            check(media/'tests'/case['label']/pin['name'],pin)
    vm = read(HERE/'windows-state-observation.json')
    assert vm['wait'] == 0 and vm['stdout'].strip() == 'paused' and not vm['mutations']
    all_inputs = set(previous)|actual_inputs|set(baseline['new_sources'])
    current = {name:sha((ROOT/name).read_bytes()) for name in sorted(all_inputs)}
    (HERE/'current-source-pins.json').write_text(json.dumps(current,indent=2)+'\n')
    result = dict(result='PASS-context-models-build-and-evidence-NOT-full-driver-acceptance',
        previous_inputs=484,unchanged_inputs=484-len(changes),modified_inputs=changes,
        new_sources=baseline['new_sources'],newly_indexed_existing_inputs=sorted(actual_inputs-set(previous)-set(baseline['new_sources'])),
        current_inputs=len(current),host_scenarios=217,Pi_scenarios=212,Pi_commands=225,
        Pi_bits=32,Pi_machine='ARM',collected_model_ELFs=6,ELF_needed=needed,
        Windows_build_groups=4,Windows_PE_files=8,source_only_rebuilt_PE_files=8,
        source_archive=source['archive'],queued_Windows_entries=37,updated_queued_groups=4,
        Windows_executions=0,USB_operations_this_stage=0,service_changes_this_stage=0,
        automatic_status_launcher=False,original_Cpp_ABI=False,driver_complete=False)
    (HERE/'final-check.json').write_text(json.dumps(result,indent=2)+'\n')
    evidence = {str(p.relative_to(HERE)):dict(bytes=p.stat().st_size,sha256=sha(p.read_bytes()))
                for p in sorted(HERE.rglob('*')) if p.is_file()
                and '__pycache__' not in p.parts and p.name!='evidence-pins.json'}
    (HERE/'evidence-pins.json').write_text(json.dumps(evidence,indent=2)+'\n')
    print(json.dumps({key:value for key,value in result.items() if key!='ELF_needed'}))


if __name__=='__main__':
    main()
