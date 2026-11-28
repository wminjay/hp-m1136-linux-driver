"""Verify current files and saved receipts only; no Pi or VM operation."""
from pathlib import Path
import base64,hashlib,json,struct,zipfile
ROOT=Path(__file__).resolve().parents[3];HERE=Path(__file__).resolve().parent
def read(p):return json.loads(p.read_bytes())
def sha(raw):return hashlib.sha256(raw).hexdigest()
def pin(raw):return dict(bytes=len(raw),sha256=sha(raw))
def check(path,expected):assert pin(path.read_bytes())=={k:expected[k] for k in ('bytes','sha256')},str(path)
def elf_needed(raw):
    assert raw[:7]==b'\x7fELF\x01\x01\x01' and struct.unpack_from('<H',raw,18)[0]==40
    h=struct.unpack_from('<16sHHIIIIIHHHHHH',raw)
    sections=[struct.unpack_from('<10I',raw,h[6]+i*h[11]) for i in range(h[12])]
    dynamic=next(s for s in sections if s[1]==6);strings=sections[dynamic[6]];text=raw[strings[4]:strings[4]+strings[5]];needed=[]
    for at in range(dynamic[4],dynamic[4]+dynamic[5],dynamic[9]):
        tag,value=struct.unpack_from('<II',raw,at)
        if tag==1:needed.append(text[value:text.index(0,value)].decode())
    assert set(needed)<={'libc.so.6','libpthread.so.0','libgcc_s.so.1','libm.so.6','libatomic.so.1'}
    return needed
def main():
    previous=read(HERE/'previous-source-pins.json');baseline=read(HERE/'baseline.json')
    assert len(previous)==baseline['previous_inputs']==487
    changes=sorted(n for n,h in previous.items() if sha((ROOT/n).read_bytes())!=h)
    assert set(changes)==set(baseline['planned_changes']),changes
    for name in changes:assert sha((HERE/'before'/name).read_bytes())==previous[name]
    host=read(HERE/'host-final.json');assert host['wait']==0 and host['scenarios']==212 and host['launch_cases']==49 and host['factory_cases']==54
    assert b'Ran 5 tests' in (HERE/'host-final.stderr').read_bytes() and b'\nOK\n' in (HERE/'host-final.stderr').read_bytes()
    assert not host['Windows_API_execution']
    for directory in ('pi-model-v2','pi-model-v2-collection'):
        work=HERE/directory;receipt=read(work/'ssh-result.json');assert receipt['ssh_wait']==0
        for name in ('ssh.stdout','ssh.stderr'):check(work/name,receipt[name])
        assert not (work/'ssh.stderr').read_bytes()
        assert sha((work/'remote.py').read_bytes())==read(work/'ssh-intent.json')['payload_sha256']
    pi=read(HERE/'pi-model-v2/ssh.stdout');assert pi['result']=='PASS-ARMv6-32bit-API-replacement-models'
    assert pi['uid']==1000 and pi['pointer_bytes']==4 and len(pi['commands'])==215 and len(pi['artifacts'])==4
    assert not any(pi[n] for n in ('root_invocations','USB_opened','services_modified','Windows_API_execution','driver_complete'))
    cases=0
    for row in pi['commands']:
        assert row['wait']==0
        for name in ('stdout','stderr'):
            raw=base64.b64decode(row[name]['base64'],validate=True);assert pin(raw)=={k:row[name][k] for k in ('bytes','sha256')}
            if name=='stderr':assert not raw
        if row['label'].startswith(('launch-O0-','launch-O2-','factory-O0-','factory-O2-')):cases+=1
    assert cases==206
    source_pins=read(HERE/'pi-model-v2/source-pins.json')
    assert {Path(n).name:h for n,h in source_pins.items()}==pi['source_pins']
    for name,h in source_pins.items():assert sha((ROOT/name).read_bytes())==h==sha((HERE/'pi-model-v2/sources'/Path(name).name).read_bytes())
    collection=read(HERE/'pi-model-v2-collection/ssh.stdout')
    assert collection['result']=='read-only-four-owned-ELF-collection' and not collection['model_executions']
    assert set(collection['files'])==set(pi['artifacts'])
    artifacts=HERE/'pi-ELF-evidence';artifacts.mkdir(mode=0o700,exist_ok=True);needed={}
    for name,row in collection['files'].items():
        raw=base64.b64decode(row['base64'],validate=True);assert pin(raw)==pi['artifacts'][name];needed[name]=elf_needed(raw)
        destination=artifacts/name
        if destination.exists():assert destination.read_bytes()==raw
        else:destination.write_bytes(raw)
        destination.chmod(0o600)
    audits=read(HERE/'pe-audits.json');candidates=read(HERE/'candidate-pins.json');assert len(audits)==4
    for row in read(HERE/'build-release-results.json'):
        assert row['wait']==0 and not row['stderr'];label=row['label'];work=HERE/'builds-release'/label;built=read(work/'build-result.json')
        assert all(c['wait']==0 for c in built['commands']) and not built['driver_complete']
        for name,h in built['sources'].items():
            current=ROOT/name if (ROOT/name).exists() else ROOT/'driver_reimplementation/native'/name
            assert sha(current.read_bytes())==h==sha((work/name).read_bytes())
        if label.startswith('factory-'):assert built['automatic_status_launcher'] and not built['launcher_output_pipe'] and not built['launcher_changes_caller_identity']
        assert audits[label]['result']=='PASS-PE-structure-only'
        for name,p in built['artifacts'].items():
            check(work/name,p);check(HERE/'candidates'/built['arch']/name,p);assert candidates[built['arch']][name]==p
            check(work/name,audits[label]['artifacts'][name])
    source=read(HERE/'source-rebuild-result.json');assert source['result']=='PASS-source-only-ten-PE-rebuild' and source['files']==68
    check(ROOT/source['path'],source['archive']);assert len(source['build_groups'])==4
    with zipfile.ZipFile(ROOT/source['path']) as z:
        pins=read_zip=json.loads(z.read('SOURCE-PINS.json'));assert len(z.namelist())==68
        assert not any(n.lower().endswith(('.dll','.exe','.sys','.lib','.iso')) for n in z.namelist())
        for name,expected in pins.items():
            raw=z.read(name);assert pin(raw)==expected and raw==(HERE/'source-only-rebuild'/name).read_bytes()
            if name not in ('README.md','BUILD.md'):assert raw==(ROOT/name).read_bytes()
    for row in source['build_groups']:
        assert row['wait']==0 and row['source_pins_match'] and row['PE_byte_identical']
        for name,p in row['artifacts'].items():
            check(HERE/'source-rebuild-builds'/row['label']/name,p)
            assert (HERE/'source-rebuild-builds'/row['label']/name).read_bytes()==(HERE/'builds-release'/row['label']/name).read_bytes()
    media=read(HERE/'probe-media-v4-image.json');assert media['wait']==0 and media['cases']==37 and media['files']==122 and not media['mounted_in_VM'] and media['executed_cases']==0
    check(ROOT/media['path'],media);media_inputs=read(HERE/'probe-media-v4-inputs.json');assert len(media_inputs)==122
    for name,p in media_inputs.items():check(ROOT/'toolchain/windows-driver-lab/probe-media-v4'/name,p)
    old_media=read(ROOT/'analysis/reimplementation/language-monitor-context/probe-media-v3-image.json');check(ROOT/old_media['path'],old_media)
    for name,p in read(ROOT/'analysis/reimplementation/language-monitor-context/probe-media-v3-inputs.json').items():check(ROOT/'toolchain/windows-driver-lab/probe-media-v3'/name,p)
    vm=read(HERE/'windows-state-observation.json');assert vm['wait']==0 and vm['stdout']=='paused\n' and not vm['mutations']
    report=(HERE/'REPORT.md').read_text();assert source['archive']['sha256'] in report and media['sha256'] in report
    current={n:sha((ROOT/n).read_bytes()) for n in sorted(set(previous)|set(baseline['new_sources']))}
    assert len(current)==492 and not set(baseline['new_sources'])&set(previous)
    (HERE/'current-source-pins.json').write_text(json.dumps(current,indent=2)+'\n')
    evidence={str(p.relative_to(HERE)):pin(p.read_bytes()) for p in sorted(HERE.rglob('*')) if p.is_file() and p.name not in ('evidence-pins.json','final-check.json')}
    (HERE/'evidence-pins.json').write_text(json.dumps(evidence,indent=2)+'\n')
    result=dict(result='PASS-launch-models-build-and-evidence-NOT-full-driver-acceptance',previous_inputs=487,unchanged_inputs=487-len(changes),modified_inputs=changes,new_sources=baseline['new_sources'],current_inputs=492,host_scenarios=212,Pi_scenarios=206,Pi_commands=215,Pi_bits=32,Pi_machine='ARM',collected_model_ELFs=4,ELF_needed=needed,Windows_build_groups=4,Windows_PE_files=10,source_only_rebuilt_PE_files=10,source_archive=source['archive'],queued_Windows_entries=37,queued_media_files=122,Windows_executions=0,USB_operations_this_stage=0,service_changes_this_stage=0,automatic_status_launcher_model=True,automatic_status_launcher_Windows_execution=False,original_Cpp_ABI=False,driver_complete=False)
    (HERE/'final-check.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
if __name__=='__main__':main()
