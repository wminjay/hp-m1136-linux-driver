"""Verify stream increment inputs, evidence and reproducible partial artifacts."""
from pathlib import Path
import ast,difflib,hashlib,json,re,zipfile
import pefile
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
DOCS={'GOAL.md','driver_reimplementation/README.md','driver_reimplementation/native/README.md','analysis/full-driver/REIMPLEMENTATION-MATRIX.md'}
NEW={*('driver_reimplementation/native/'+n for n in ('language_monitor_stream.h','language_monitor_pjl.c','language_monitor_stream.c','language_monitor_stream_win32.h','language_monitor_stream_win32.c')),'test_language_monitor_stream.c','test_language_monitor_stream.py','test_language_monitor_stream_windows.c','tools/build_language_monitor_stream_win32.py','tools/language_monitor_stream_pi_validate.py','tools/language_monitor_stream_pi_validate_remote.py'}
STAGE={'analysis/reimplementation/language-monitor-stream/'+n for n in ('audit.py','delivery.py','verify_final.py','BUILD.md')}
def sha(b):return hashlib.sha256(b).hexdigest()
def read(p):return json.loads(p.read_text())
def main():
    previous=read(HERE/'previous-source-pins.json');assert len(previous)==237
    changed={n for n,h in previous.items() if sha((ROOT/n).read_bytes())!=h};assert changed==DOCS,changed
    diff=''.join(''.join(difflib.unified_diff((HERE/'before'/n).read_text().splitlines(keepends=True),(ROOT/n).read_text().splitlines(keepends=True),fromfile='before/'+n,tofile='current/'+n)) for n in sorted(DOCS));(HERE/'existing-source-changes.diff').write_text(diff)
    host=read(HERE/'host-final-result.json');assert host['wait']==0 and 'Ran 5 tests' in host['stderr'] and host['stderr'].rstrip().endswith('OK')
    original=read(HERE/'original-contract.json');assert original['original_executions']==0 and len(original['originals'])==2 and original['code_blocks']==18
    expected={'x86':'f6ada9fbe1a9b09c833dbc9e8fc26eaf5e468fca8c999126fc1c6581d694983f','x64':'45b4c7342154213e5b6664c6bdd9b98cdc8572e50c4bbf21d929decf88ba7287'}
    for r in original['originals']:
        data=(ROOT/r['path']).read_bytes();assert len(data)==r['bytes'] and sha(data)==r['sha256']==expected[r['arch']];pe=pefile.PE(data=data)
        for f in r['functions']:
            assert sha(pe.get_data(f['rva'],f['bytes']))==f['sha256']
            for line in (HERE/f['disassembly']).read_text().splitlines():
                address,raw,*_=line.split('\t');b=bytes.fromhex(raw);assert pe.get_data(int(address,16)-pe.OPTIONAL_HEADER.ImageBase,len(b))==b
        for s in r['strings']:
            b=bytes.fromhex(s['bytes']);assert pe.get_data(s['rva'],len(b))==b and data[s['file_offset']:s['file_offset']+len(b)]==b
        for s in r['constants']:
            b=bytes.fromhex(s['bytes']);assert pe.get_data(s['rva'],len(b))==b
    pi=read(HERE/'pi-summary.json');assert (pi['ssh_wait'],pi['commands'],pi['stream_scenarios'],pi['base_scenarios'],pi['PJL_vectors'],pi['source_files'])==(0,105,53,49,1600,11)
    assert not any(pi[n] for n in ('usb_opened','services_modified','queue_modified','physical_printing','original_monitor_exports','upper_factory','status_workers','driver_complete')) and pi['root_invocations']==pi['pe_executions']==0 and pi['PJL_startup']
    directory=ROOT/pi['evidence'];remote=read(directory/'ssh.stdout');receipt=read(directory/'ssh-result.json');assert len(remote['commands'])==105 and all(c['wait']==0 for c in remote['commands'])
    for n in ('ssh.stdout','ssh.stderr'):
        b=(directory/n).read_bytes();assert receipt[n]==dict(bytes=len(b),sha256=sha(b))
    pins=read(directory/'source-pins.json');assert pins==remote['source_pins']
    for n,h in pins.items():
        b=(directory/'sources'/n).read_bytes();assert sha(b)==h
        if n!='vectors.bin':assert (ROOT/n).read_bytes()==b
        else:assert h==pi['vector_sha256']=='26c8f9c6f5495d8705fac13b297ab02c54e54588c1161857a8383d593a69331c'
    for n,h in read(directory/'validation-input-pins.json').items():assert sha((ROOT/n).read_bytes())==h,n
    assert (directory/'remote.py').read_bytes().endswith((ROOT/'tools/language_monitor_stream_pi_validate_remote.py').read_bytes())
    audit=read(HERE/'windows-audit.json');assert len(audit['artifacts'])==4 and sum(r['unwind_entries'] for r in audit['artifacts'])==33
    for r in audit['artifacts']:
        data=(HERE/('windows-'+r['arch'])/r['name']).read_bytes();assert len(data)==r['bytes'] and sha(data)==r['sha256'];dll=r['name'].endswith('.dll')
        assert sum(map(len,r['imports'].values()))==(8 if dll else 7) and len(r['exports'])==(11 if dll else 0)
        if r['arch']=='x64':assert len(r['coverage'])==r['x64_initial_targets']==(24 if dll else 3)
        build=read(HERE/('windows-'+r['arch'])/'build-result.json');assert all(c['wait']==0 for c in build['commands'])
        for n,h in build['sources'].items():
            p=ROOT/n if n.startswith('test_') else ROOT/'driver_reimplementation/native'/n;assert sha(p.read_bytes())==h
    package=read(HERE/'package-result.json');archive=ROOT/package['path'];assert sha(archive.read_bytes())==package['sha256'] and archive.stat().st_size==package['bytes']==66302
    rebuilt=read(HERE/'source-only-rebuild/result.json');assert rebuilt['archive_sha256']==package['sha256'] and len(rebuilt['artifacts'])==4 and rebuilt['host_checks']==5
    assert all(c['wait']==0 for c in rebuilt['commands']) and all(r['byte_identical'] for r in rebuilt['artifacts'])
    stderr=(HERE/'source-only-rebuild/host.stderr').read_text();assert 'Ran 5 tests' in stderr and stderr.rstrip().endswith('OK')
    with zipfile.ZipFile(archive) as z:
        manifest=json.loads(z.read('manifest.json'));assert set(z.namelist())==set(manifest['files'])|{'manifest.json'} and len(z.namelist())==package['files']==29 and package['source_files']==17 and package['pe_files']==4
        assert not any(manifest[n] for n in ('original_monitor_exports','upper_factory','status_workers','driver_complete','physical_printing')) and manifest['PJL_startup']
        for n,fact in manifest['files'].items():
            b=z.read(n);assert len(b)==fact['bytes'] and sha(b)==fact['sha256']
            if n.startswith('source/'):
                p=HERE/'BUILD.md' if n=='source/BUILD.md' else ROOT/'driver_reimplementation/licenses/JBIG-GPL-2.0.txt' if n=='source/GPL-2.0.txt' else ROOT/n[7:];assert p.read_bytes()==b,n
            elif n.startswith('windows/'):
                _,arch,name=n.split('/');assert (HERE/('windows-'+arch)/name).read_bytes()==b and (HERE/'source-only-rebuild'/arch/name).read_bytes()==b
            elif n.startswith('evidence/') and n.split('/')[-1] in ('host-final-result.json','pi-summary.json','windows-audit.json','original-contract.json'):assert (HERE/n.split('/')[-1]).read_bytes()==b
    assert len(NEW)==11 and not NEW&set(previous);names=set(previous)|NEW|STAGE;current={n:sha((ROOT/n).read_bytes()) for n in sorted(names)};assert len(current)==252
    for n in current:
        if n.endswith('.py'):ast.parse((ROOT/n).read_bytes())
    (HERE/'current-source-pins.json').write_text(json.dumps(current,indent=2)+'\n');report=HERE/'REPORT.md'
    for link in re.findall(r'\]\(([^)]+)\)',report.read_text()):
        if '://' not in link and link!='final-check.json':assert (HERE/link).exists(),link
    result=dict(result='language-monitor-stream-increment-verified',previous_inputs=237,unchanged_previous_inputs=233,new_root_inputs=11,current_inputs_pinned=len(current),host_checks=5,new_scenarios_per_configuration=53,base_scenarios_per_configuration=49,independent_PJL_vectors=1600,Pi_commands=105,Pi_source_files=11,original_code_blocks=18,windows_PE_files=4,x64_unwind_entries=33,x64_DLL_code_targets=24,x64_client_targets=3,source_files=17,source_only_PE_rebuilds_byte_identical=4,archive_sha256=package['sha256'],report_sha256=sha(report.read_bytes()),PJL_startup=True,original_monitor_exports=False,status_workers=False,IPC=False,upper_EndDoc=False,pe_executions=0,physical_printing=False,driver_complete=False)
    (HERE/'final-check.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))
if __name__=='__main__':main()
