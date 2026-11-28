"""Check PJL replies and reader policy, current inputs and reproducible partial artifacts."""
from pathlib import Path
import ast,difflib,hashlib,json,re,zipfile
import pefile
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
DOCS={'GOAL.md','driver_reimplementation/README.md','driver_reimplementation/native/README.md','analysis/full-driver/REIMPLEMENTATION-MATRIX.md'}
CORE=set()
NEW={'driver_reimplementation/native/language_monitor_reply.h','driver_reimplementation/native/language_monitor_reply.c','driver_reimplementation/native/language_monitor_reader.c','test_language_monitor_reply.c','test_language_monitor_reply.py','test_language_monitor_reply_windows.c','tools/build_language_monitor_reply_win32.py','tools/language_monitor_reply_pi_validate.py','tools/language_monitor_reply_pi_validate_remote.py'}
STAGE={'analysis/reimplementation/language-monitor-replies/'+n for n in ('audit.py','delivery.py','verify_final.py','BUILD.md')}
def sha(b):return hashlib.sha256(b).hexdigest()
def read(p):return json.loads(p.read_text())
def main():
    previous=read(HERE/'previous-source-pins.json');assert len(previous)==276
    changed={n for n,h in previous.items() if sha((ROOT/n).read_bytes())!=h};assert changed==DOCS|CORE,changed
    diff=''.join(''.join(difflib.unified_diff((HERE/'before'/n).read_text().splitlines(keepends=True),(ROOT/n).read_text().splitlines(keepends=True),fromfile='before/'+n,tofile='current/'+n)) for n in sorted(changed));(HERE/'existing-source-changes.diff').write_text(diff)
    host=read(HERE/'host-final-result.json');assert host['wait']==0 and 'Ran 14 tests' in host['stderr'] and host['stderr'].rstrip().endswith('OK')
    original=read(HERE/'original-contract.json');assert original['original_executions']==0 and original['code_blocks']==19 and len(original['originals'])==2
    expected={'x86':'f6ada9fbe1a9b09c833dbc9e8fc26eaf5e468fca8c999126fc1c6581d694983f','x64':'45b4c7342154213e5b6664c6bdd9b98cdc8572e50c4bbf21d929decf88ba7287'}
    for r in original['originals']:
        data=(ROOT/r['path']).read_bytes();assert len(data)==r['bytes'] and sha(data)==r['sha256']==expected[r['arch']];pe=pefile.PE(data=data)
        for f in r['functions']:
            assert sha(pe.get_data(f['rva'],f['bytes']))==f['sha256']
            for line in (HERE/f['disassembly']).read_text().splitlines():
                address,raw,*_=line.split('\t');b=bytes.fromhex(raw);assert pe.get_data(int(address,16)-pe.OPTIONAL_HEADER.ImageBase,len(b))==b
        for s in r['strings']:
            b=bytes.fromhex(s['bytes']);assert pe.get_data(s['rva'],len(b))==b and data[s['file_offset']:s['file_offset']+len(b)]==b
        for fact in r['constants']:
            data=bytes.fromhex(fact['bytes']);assert pe.get_data(fact['rva'],len(data))==data
            if fact['name']=='supply_section':
                import struct
                pointers=struct.unpack('<QQ',data)
                assert [pe.get_string_at_rva(p-pe.OPTIONAL_HEADER.ImageBase).decode() for p in pointers]==fact['values']
    pi=read(HERE/'pi-summary.json');assert (pi['ssh_wait'],pi['commands'],pi['reply_scenarios'],pi['system_scenarios'],pi['end_scenarios'],pi['stream_scenarios'],pi['base_scenarios'],pi['PJL_vectors'],pi['EOJ_vectors'],pi['source_files'])==(0,348,79,89,70,53,49,1600,1600,21)
    for n in ('usb_opened','services_modified','queue_modified','physical_printing','original_monitor_exports','upper_factory','status_workers','default_lifecycle_services','native_reader','native_IPC_broker','driver_complete'):assert not pi[n],n
    assert pi['reply_dispatch'] and pi['portable_reader_loop'] and pi['reply_status_oracles']==196608 and pi['reply_duplex_oracles']==16105
    assert pi['root_invocations']==pi['pe_executions']==0 and pi['PJL_startup'] and pi['upper_EndDoc_core'] and pi['native_system_policy']
    directory=ROOT/pi['evidence'];remote=read(directory/'ssh.stdout');receipt=read(directory/'ssh-result.json');assert len(remote['commands'])==348 and all(c['wait']==0 for c in remote['commands'])
    for n in ('ssh.stdout','ssh.stderr'):
        b=(directory/n).read_bytes();assert receipt[n]==dict(bytes=len(b),sha256=sha(b))
    pins=read(directory/'source-pins.json');assert pins==remote['source_pins']
    vector_hashes={'vectors.bin':'26c8f9c6f5495d8705fac13b297ab02c54e54588c1161857a8383d593a69331c','end-vectors.bin':'985619e0bfb26a895a9f013573665e137a643504cd27f3637f7ec3ed24af95bc'}
    for n,h in pins.items():
        b=(directory/'sources'/n).read_bytes();assert sha(b)==h
        if n in vector_hashes:assert h==vector_hashes[n]
        else:assert (ROOT/n).read_bytes()==b
    for n,h in read(directory/'validation-input-pins.json').items():assert sha((ROOT/n).read_bytes())==h,n
    assert (directory/'remote.py').read_bytes().endswith((ROOT/'tools/language_monitor_reply_pi_validate_remote.py').read_bytes())
    failed=HERE/'pi-validation/20261126-224809-d92df7';assert read(failed/'ssh-result.json')['ssh_wait']==1
    retrieved=failed/'failure-retrieval';retrieval=read(retrieved/'ssh-result.json');assert retrieval['ssh_wait']==0
    for name in ('ssh.stdout','ssh.stderr'):
        data=(retrieved/name).read_bytes();assert retrieval[name]==dict(bytes=len(data),sha256=sha(data))
    failure_logs=read(retrieved/'ssh.stdout');failed_commands=json.loads(failure_logs['commands.json'])
    assert len(failed_commands)==268 and all(c['wait']==0 for c in failed_commands[:-1]) and failed_commands[-1]['label']=='compile-reply' and failed_commands[-1]['wait']==1
    assert 'misleading-indentation' in failure_logs['compile-reply.stderr']
    failed_pins=read(failed/'source-pins.json');assert set(failed_pins)==set(pins)
    assert {n for n in pins if pins[n]!=failed_pins[n]}=={'driver_reimplementation/native/language_monitor_reply.c'}
    old_reply=(failed/'sources/driver_reimplementation/native/language_monitor_reply.c').read_bytes()
    assert old_reply.replace(b'while(white(*s))s++;int negative',b'while(white(*s))s++;\n    int negative')==(ROOT/'driver_reimplementation/native/language_monitor_reply.c').read_bytes()
    for arch in ('x86','x64'):
        assert read(HERE/('windows-'+arch+'-before-gcc-format-fix')/'build-result.json')['artifacts']==read(HERE/('windows-'+arch)/'build-result.json')['artifacts']
    audit=read(HERE/'windows-audit.json');assert len(audit['artifacts'])==4 and sum(r['unwind_entries'] for r in audit['artifacts'])==78
    for r in audit['artifacts']:
        blob=(HERE/('windows-'+r['arch'])/r['name']).read_bytes();assert len(blob)==r['bytes'] and sha(blob)==r['sha256'];dll=r['name'].endswith('.dll')
        assert sum(map(len,r['imports'].values()))==(17 if dll else 7) and len(r['exports'])==(26 if dll else 0)
        if r['arch']=='x64':assert r['x64_initial_targets']==(57 if dll else 13) and len(r['coverage'])==(58 if dll else 13)
        build=read(HERE/('windows-'+r['arch'])/'build-result.json');assert all(c['wait']==0 for c in build['commands'])
        for n,h in build['sources'].items():
            p=ROOT/n if n.startswith('test_') else ROOT/'driver_reimplementation/native'/n;assert sha(p.read_bytes())==h
    package=read(HERE/'package-result.json');archive=ROOT/package['path'];assert sha(archive.read_bytes())==package['sha256'] and archive.stat().st_size==package['bytes']
    rebuilt=read(HERE/'source-only-rebuild/result.json');assert rebuilt['archive_sha256']==package['sha256'] and len(rebuilt['artifacts'])==4 and rebuilt['host_checks']==14
    assert all(c['wait']==0 for c in rebuilt['commands']) and all(r['byte_identical'] for r in rebuilt['artifacts'])
    stderr=(HERE/'source-only-rebuild/host.stderr').read_text();assert 'Ran 14 tests' in stderr and stderr.rstrip().endswith('OK')
    with zipfile.ZipFile(archive) as z:
        manifest=json.loads(z.read('manifest.json'));assert set(z.namelist())==set(manifest['files'])|{'manifest.json'} and len(z.namelist())==package['files']==42 and package['source_files']==30 and package['pe_files']==4
        assert not any(manifest[n] for n in ('original_monitor_exports','upper_factory','status_workers','default_lifecycle_services','native_reader','native_IPC_broker','driver_complete','physical_printing')) and manifest['PJL_startup'] and manifest['upper_EndDoc_core'] and manifest['native_system_policy']
        for n,fact in manifest['files'].items():
            b=z.read(n);assert len(b)==fact['bytes'] and sha(b)==fact['sha256']
            if n.startswith('source/'):
                p=HERE/'BUILD.md' if n=='source/BUILD.md' else ROOT/'driver_reimplementation/licenses/JBIG-GPL-2.0.txt' if n=='source/GPL-2.0.txt' else ROOT/n[7:];assert p.read_bytes()==b,n
            elif n.startswith('windows/'):
                _,arch,name=n.split('/');assert (HERE/('windows-'+arch)/name).read_bytes()==b and (HERE/'source-only-rebuild'/arch/name).read_bytes()==b
            elif n.startswith('evidence/') and n.split('/')[-1] in ('host-final-result.json','pi-summary.json','windows-audit.json','original-contract.json'):assert (HERE/n.split('/')[-1]).read_bytes()==b
    assert len(NEW)==9 and not NEW&set(previous);names=set(previous)|NEW|STAGE;current={n:sha((ROOT/n).read_bytes()) for n in sorted(names)};assert len(current)==289
    for n in current:
        if n.endswith('.py'):ast.parse((ROOT/n).read_bytes())
    (HERE/'current-source-pins.json').write_text(json.dumps(current,indent=2)+'\n');report=HERE/'REPORT.md'
    for link in re.findall(r'\]\(([^)]+)\)',report.read_text()):
        if '://' not in link and link!='final-check.json':assert (HERE/link).exists(),link
    result=dict(result='language-monitor-reply-reader-increment-verified',previous_inputs=276,unchanged_previous_inputs=272,modified_existing_core_files=0,new_root_inputs=9,initial_Pi_compile_failure_retained=True,format_fix_PE_bytes_unchanged=True,current_inputs_pinned=len(current),host_checks=14,new_scenarios_per_configuration=79,system_regression_scenarios=89,EndDoc_regression_scenarios=70,stream_regression_scenarios=53,base_regression_scenarios=49,host_status_oracles=208896,host_duplex_oracles=16116,Pi_status_oracles=196608,Pi_duplex_oracles=16105,independent_EOJ_vectors=1600,independent_startup_vectors=1600,Pi_commands=348,Pi_source_files=21,original_code_blocks=19,windows_PE_files=4,x64_unwind_entries=78,x64_DLL_initial_targets=57,x64_DLL_target_coverage=58,x64_client_targets=13,source_files=30,source_only_PE_rebuilds_byte_identical=4,archive_sha256=package['sha256'],report_sha256=sha(report.read_bytes()),native_system_policy=True,reply_dispatch=True,portable_reader_loop=True,native_reader=False,native_IPC_broker=False,cache_storage_owner=False,default_lifecycle_services=False,original_monitor_exports=False,pe_executions=0,physical_printing=False,driver_complete=False)
    (HERE/'final-check.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))
if __name__=='__main__':main()
