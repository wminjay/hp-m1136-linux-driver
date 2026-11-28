"""Verify this base-layer increment without executing Windows or printing."""
from pathlib import Path
import ast,difflib,hashlib,json,re,zipfile
import pefile
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
DOCS={'GOAL.md','driver_reimplementation/README.md','driver_reimplementation/native/README.md','analysis/full-driver/REIMPLEMENTATION-MATRIX.md'}
NEW={*('driver_reimplementation/native/'+n for n in ('language_monitor_base.h','language_monitor_base.c','language_monitor_win32.h','language_monitor_win32.c')),'test_language_monitor.c','test_language_monitor.py','test_language_monitor_windows.c','tools/build_language_monitor_win32.py','tools/language_monitor_pi_validate.py','tools/language_monitor_pi_validate_remote.py'}
STAGE={'analysis/reimplementation/language-monitor-base/'+n for n in ('audit.py','delivery.py','verify_final.py','BUILD.md')}
def sha(b):return hashlib.sha256(b).hexdigest()
def read(p):return json.loads(p.read_text())
def main():
    previous=read(HERE/'previous-source-pins.json');assert len(previous)==223
    changed={n for n,h in previous.items() if sha((ROOT/n).read_bytes())!=h};assert changed==DOCS,changed
    diff=''.join(''.join(difflib.unified_diff((HERE/'before'/n).read_text().splitlines(keepends=True),(ROOT/n).read_text().splitlines(keepends=True),fromfile='before/'+n,tofile='current/'+n)) for n in sorted(DOCS));(HERE/'existing-source-changes.diff').write_text(diff)
    host=read(HERE/'host-final-result.json');assert host['wait']==0 and 'Ran 2 tests' in host['stderr'] and host['stderr'].rstrip().endswith('OK')
    original=read(HERE/'original-contract.json');assert original['original_executions']==0 and len(original['originals'])==2 and sum(len(r['functions']) for r in original['originals'])==27
    for r in original['originals']:
        data=(ROOT/r['path']).read_bytes();assert len(data)==r['bytes'] and sha(data)==r['sha256'];pe=pefile.PE(data=data)
        for name in ('public_table','legacy_table','overrides'):
            table=r[name];b=bytes.fromhex(table['bytes']);assert pe.get_data(int(table['rva'],16),len(b))==b
        assert len(r['public_table']['slots'])==14 and len(r['legacy_table']['slots'])==13
        for f in r['functions']:
            assert sha(pe.get_data(int(f['rva'],16),f['bytes']))==f['sha256']
            for line in (HERE/f['disassembly']).read_text().splitlines():
                address,raw,*_=line.split('\t');b=bytes.fromhex(raw);assert pe.get_data(int(address,16)-pe.OPTIONAL_HEADER.ImageBase,len(b))==b
    pi=read(HERE/'pi-summary.json');assert (pi['ssh_wait'],pi['commands'],pi['scenarios'],pi['source_files'])==(0,50,49,5)
    assert not any(pi[n] for n in ('usb_opened','services_modified','queue_modified','physical_printing','original_monitor_exports','PJL_status_overrides','driver_complete')) and pi['root_invocations']==pi['pe_executions']==0
    directory=ROOT/pi['evidence'];remote=read(directory/'ssh.stdout');receipt=read(directory/'ssh-result.json');assert len(remote['commands'])==50 and all(c['wait']==0 for c in remote['commands'])
    for n in ('ssh.stdout','ssh.stderr'):
        b=(directory/n).read_bytes();assert receipt[n]==dict(bytes=len(b),sha256=sha(b))
    for n,h in {**remote['source_pins'],**read(directory/'validation-input-pins.json')}.items():assert sha((ROOT/n).read_bytes())==h,n
    assert (directory/'remote.py').read_bytes().endswith((ROOT/'tools/language_monitor_pi_validate_remote.py').read_bytes())
    audit=read(HERE/'windows-audit.json');assert len(audit['artifacts'])==4
    for r in audit['artifacts']:
        data=(HERE/('windows-'+r['arch'])/r['name']).read_bytes();assert len(data)==r['bytes'] and sha(data)==r['sha256'];assert sum(map(len,r['imports'].values()))==(5 if r['name'].endswith('.dll') else 7)
        build=read(HERE/('windows-'+r['arch'])/'build-result.json');assert all(c['wait']==0 for c in build['commands'])
        for n,h in build['sources'].items():
            path=ROOT/n if n.startswith('test_') else ROOT/'driver_reimplementation/native'/n;assert sha(path.read_bytes())==h
    assert sum(r['unwind_entries'] for r in audit['artifacts'])==19
    callbacks=read(HERE/'client-callback-audit.json');blob=(ROOT/callbacks['path']).read_bytes();assert sha(blob)==callbacks['sha256'] and len(callbacks['callback_origins'])==5 and len(callbacks['coverage'])==6
    pe=pefile.PE(data=blob)
    for origins in callbacks['callback_origins'].values():
        for origin in origins:
            b=bytes.fromhex(origin['bytes']);assert pe.get_data(origin['rva'],len(b))==b
    package=read(HERE/'package-result.json');archive=ROOT/package['path'];assert sha(archive.read_bytes())==package['sha256'] and archive.stat().st_size==package['bytes']
    rebuilt=read(HERE/'source-only-rebuild/result.json');assert rebuilt['archive_sha256']==package['sha256'] and len(rebuilt['artifacts'])==4 and rebuilt['host_checks']==2
    assert all(c['wait']==0 for c in rebuilt['commands']) and all(r['byte_identical'] for r in rebuilt['artifacts'])
    stderr=(HERE/'source-only-rebuild/host.stderr').read_text();assert 'Ran 2 tests' in stderr and stderr.rstrip().endswith('OK')
    with zipfile.ZipFile(archive) as z:
        manifest=json.loads(z.read('manifest.json'));assert set(z.namelist())==set(manifest['files'])|{'manifest.json'} and len(z.namelist())==package['files']==22 and package['source_files']==10 and package['pe_files']==4
        assert not any(manifest[n] for n in ('original_monitor_exports','PJL_status_overrides','driver_complete','physical_printing'))
        for n,fact in manifest['files'].items():
            b=z.read(n);assert len(b)==fact['bytes'] and sha(b)==fact['sha256']
            if n.startswith('source/'):
                p=HERE/'BUILD.md' if n=='source/BUILD.md' else ROOT/'driver_reimplementation/licenses/JBIG-GPL-2.0.txt' if n=='source/GPL-2.0.txt' else ROOT/n[7:];assert p.read_bytes()==b,n
            elif n.startswith('windows/'):
                _,arch,name=n.split('/');assert (HERE/('windows-'+arch)/name).read_bytes()==b and (HERE/'source-only-rebuild'/arch/name).read_bytes()==b
            elif n.startswith('evidence/') and n.split('/')[-1] in ('host-final-result.json','pi-summary.json','windows-audit.json','original-contract.json'):assert (HERE/n.split('/')[-1]).read_bytes()==b
    assert len(NEW)==10 and not NEW&set(previous)
    names=set(previous)|NEW|STAGE;current={n:sha((ROOT/n).read_bytes()) for n in sorted(names)}
    for n in current:
        if n.endswith('.py'):ast.parse((ROOT/n).read_bytes())
    (HERE/'current-source-pins.json').write_text(json.dumps(current,indent=2)+'\n')
    report=HERE/'REPORT.md'
    for link in re.findall(r'\]\(([^)]+)\)',report.read_text()):
        if '://' not in link and link!='final-check.json':assert (HERE/link).exists(),link
    result=dict(result='language-monitor-base-increment-verified',previous_inputs=223,unchanged_previous_inputs=219,new_root_inputs=10,current_inputs_pinned=len(current),host_checks=2,synthetic_cases_per_configuration=49,configurations=['optimized','ASan-UBSan'],Pi_commands=50,Pi_source_files=5,original_code_blocks=27,original_prefix_slots=14,legacy_slots=13,windows_PE_files=4,x64_unwind_entries=19,x64_DLL_code_targets=13,x64_probe_callbacks=5,x64_probe_total_coverage=6,source_files=10,source_only_PE_rebuilds_byte_identical=4,archive_sha256=package['sha256'],report_sha256=sha(report.read_bytes()),base_port_job_layer=True,original_monitor_exports=False,PJL_status_overrides=False,worker_lifecycle=False,pe_executions=0,physical_printing=False,driver_complete=False)
    (HERE/'final-check.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))
if __name__=='__main__':main()
