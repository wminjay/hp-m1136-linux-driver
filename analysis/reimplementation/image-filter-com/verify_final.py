"""Verify this portable COM increment without executing Windows code."""
from pathlib import Path
import ast,difflib,hashlib,json,re,struct,zipfile
import pefile
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
DOCS={'GOAL.md','driver_reimplementation/README.md','driver_reimplementation/native/README.md','analysis/full-driver/REIMPLEMENTATION-MATRIX.md'}
EXISTING=DOCS|{'driver_reimplementation/native/image_filter_win32.h','test_image_filter.c'}
NEW={'driver_reimplementation/native/image_filter_com.h','driver_reimplementation/native/image_filter_com.c','test_image_filter_com.c','test_image_filter_com.py','test_image_filter_integration.c','tools/image_filter_com_pi_validate.py','tools/image_filter_com_pi_validate_remote.py'}
STAGE={'analysis/reimplementation/image-filter-com/'+n for n in ('audit.py','delivery.py','verify_final.py','BUILD.md')}
def sha(b):return hashlib.sha256(b).hexdigest()
def read(p):return json.loads(p.read_text())
def main():
    previous=read(HERE/'previous-source-pins.json');assert len(previous)==197
    changed={n for n,h in previous.items() if sha((ROOT/n).read_bytes())!=h};assert changed==EXISTING,changed
    diff=''.join(''.join(difflib.unified_diff((HERE/'before'/n).read_text().splitlines(keepends=True),(ROOT/n).read_text().splitlines(keepends=True),fromfile='before/'+n,tofile='current/'+n)) for n in sorted(EXISTING));(HERE/'existing-source-changes.diff').write_text(diff)
    for name,count in [('host-com-final-result.json',4),('host-core-regression-final-result.json',2)]:
        host=read(HERE/name);assert host['wait']==0 and f'Ran {count} tests' in host['stderr'] and host['stderr'].rstrip().endswith('OK')
    original=read(HERE/'original-contract.json');assert len(original['originals'])==2 and original['original_executions']==0
    for r in original['originals']:
        data=(ROOT/r['path']).read_bytes();assert len(data)==r['bytes'] and sha(data)==r['sha256'];pe=pefile.PE(data=data)
        assert len(r['functions'])==13 and len(r['guids'])==11
        for f in r['functions']:
            assert sha(pe.get_data(int(f['rva'],16),f['bytes']))==f['sha256']
            for line in (HERE/f['disassembly']).read_text().splitlines():
                address,raw,*_=line.split('\t');b=bytes.fromhex(raw);assert pe.get_data(int(address,16)-pe.OPTIONAL_HEADER.ImageBase,len(b))==b
        for v in (*r['vtables'].values(),*r['guids'].values()):
            b=bytes.fromhex(v['bytes']);assert pe.get_data(int(v['rva'],16),len(b))==b
        assert [len(r['vtables'][n]['slots']) for n in ('filter','callback','cache')]==[7,5,14]
    pi=read(HERE/'pi-summary.json');assert pi['ssh_wait']==0 and pi['commands']==64 and pi['scenarios']==61 and pi['COM_to_core_integration']==1 and pi['source_files']==10
    assert not pi['usb_opened'] and not pi['services_modified'] and not pi['physical_image_processed'] and pi['root_invocations']==pi['pe_executions']==0
    directory=ROOT/pi['evidence'];remote=read(directory/'ssh.stdout');receipt=read(directory/'ssh-result.json');assert all(c['wait']==0 for c in remote['commands'])
    for n in ('ssh.stdout','ssh.stderr'):
        b=(directory/n).read_bytes();assert receipt[n]==dict(bytes=len(b),sha256=sha(b))
    for n,h in {**remote['source_pins'],**read(directory/'validation-input-pins.json')}.items():assert sha((ROOT/n).read_bytes())==h,n
    assert (directory/'remote.py').read_bytes().endswith((ROOT/'tools/image_filter_com_pi_validate_remote.py').read_bytes())
    compiled=read(HERE/'windows-objects/result.json');assert not compiled['pe_linked']
    rebuild=read(HERE/'source-only-rebuild/result.json');assert rebuild['host_command']['wait']==0 and len(rebuild['objects'])==2 and all(r['byte_identical'] for r in rebuild['objects'])
    for arch,r in compiled['objects'].items():
        b=Path(r['path']).read_bytes();assert len(b)==r['bytes'] and sha(b)==r['sha256'] and struct.unpack_from('<I',b,4)[0]==0 and not r['undefined_symbols']
        assert (HERE/'source-only-rebuild/objects'/(arch+'.obj')).read_bytes()==b
    assert compiled['objects']['x64']['sections']['.pdata']==312
    core=[]
    for arch in ('x86','x64'):
        old=read(HERE.parent/'image-filter-core'/('windows-'+arch+'-final')/'build-result.json');new=read(HERE/('core-regression-'+arch)/'build-result.json');assert old['artifacts']==new['artifacts']
        for name,fact in new['artifacts'].items():
            b=(HERE/('core-regression-'+arch)/name).read_bytes();assert len(b)==fact['bytes'] and sha(b)==fact['sha256'];core.append(dict(arch=arch,name=name,**fact))
    package=read(HERE/'package-result.json');archive=ROOT/package['path'];assert sha(archive.read_bytes())==package['sha256']==rebuild['archive_sha256'] and archive.stat().st_size==package['bytes']
    with zipfile.ZipFile(archive) as z:
        manifest=json.loads(z.read('manifest.json'));assert set(z.namelist())==set(manifest['files'])|{'manifest.json'} and len(z.namelist())==14 and package['source_files']==13 and package['pe_files']==0
        assert not manifest['default_Windows_services'] and not manifest['RAW_conversion'] and not manifest['driver_complete']
        for n,fact in manifest['files'].items():
            b=z.read(n);assert len(b)==fact['bytes'] and sha(b)==fact['sha256']
            current=HERE/'BUILD.md' if n=='source/BUILD.md' else ROOT/'driver_reimplementation/licenses/JBIG-GPL-2.0.txt' if n=='source/GPL-2.0.txt' else ROOT/n[7:]
            assert current.read_bytes()==b,n
    assert not NEW&set(previous)
    current={n:sha((ROOT/n).read_bytes()) for n in sorted(set(previous)|NEW|STAGE)}
    for n in current:
        if n.endswith('.py'):ast.parse((ROOT/n).read_bytes())
    (HERE/'current-source-pins.json').write_text(json.dumps(current,indent=2)+'\n')
    report=HERE/'REPORT.md'
    for link in re.findall(r'\]\(([^)]+)\)',report.read_text()):
        if '://' not in link and link!='final-check.json':assert (HERE/link).exists(),link
    result=dict(result='portable-image-filter-COM-increment-verified',previous_inputs=197,unchanged_previous_inputs=191,new_root_inputs=7,current_inputs_pinned=len(current),host_checks=6,COM_scenarios_per_configuration=61,COM_to_processor_scenarios_per_configuration=1,prior_core_scenarios_per_configuration=50,host_configurations=['optimized','ASan-UBSan'],Pi_commands=64,Pi_source_files=10,original_functions=26,original_GUIDs_per_architecture=11,COFF_objects=2,x64_object_unwind_entries=26,packaged_source_files=13,source_only_object_rebuilds_byte_identical=2,prior_core_PE_rebuilds_byte_identical=4,archive_sha256=package['sha256'],report_sha256=sha(report.read_bytes()),injected_COM_layer=True,default_Windows_services=False,RAW_conversion=False,new_original_DLL_exports=False,real_GDI_images_processed=0,pe_executions=0,driver_complete=False)
    (HERE/'final-check.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))
if __name__=='__main__':main()
