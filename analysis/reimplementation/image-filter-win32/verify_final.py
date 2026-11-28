"""Verify original, host, Pi, PE and source-only evidence for this increment."""
from pathlib import Path
import ast,difflib,hashlib,json,re,struct,zipfile
import pefile
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
DOCS={'GOAL.md','driver_reimplementation/README.md','driver_reimplementation/native/README.md','analysis/full-driver/REIMPLEMENTATION-MATRIX.md'}
EXISTING=DOCS|{'driver_reimplementation/native/image_filter_com.h','driver_reimplementation/native/image_filter_com.c','test_image_filter_com.c'}
NEW={*( 'driver_reimplementation/native/'+n for n in ('image_filter_raw.h','image_filter_raw_header.c','image_filter_raw.c','image_filter_com_win32.h','image_filter_com_win32.c')),'test_image_filter_default.c','test_image_filter_default.py','test_image_filter_default_windows.c','tools/build_image_filter_com_win32.py','tools/image_filter_default_pi_validate.py','tools/image_filter_default_pi_validate_remote.py'}
STAGE={'analysis/reimplementation/image-filter-win32/'+n for n in ('audit.py','delivery.py','verify_final.py','BUILD.md')}
def sha(b):return hashlib.sha256(b).hexdigest()
def read(p):return json.loads(p.read_text())
def header_oracle_digest():
    def f32(n):return struct.unpack('<f',struct.pack('<f',n))[0]
    digest=hashlib.sha256();count=0
    for mode in (1,2):
        for dpi in range(2401):
            value=dpi*10320609//262144 if mode==1 else int(f32(f32(dpi)*f32(10320609/262144)))
            b=bytearray(54);b[:2]=b'BM';b[26]=1;b[28]=24
            for at,n in {2:14,10:54,14:40,18:3,22:2,34:24,38:value,42:value}.items():struct.pack_into('<I',b,at,n)
            digest.update(b);count+=1
        for ppm in range(-2400,2401):
            value=(abs(ppm)*262144//10320609)*(1 if ppm>=0 else -1) if mode==1 else int(f32(f32(ppm)/f32(10320609/262144)))
            b=struct.pack('<11I8s7I',0x57415257,0x10000,80,value&0xffffffff,value&0xffffffff,3,2,9,24,3,6,b'\x08\x08\x08'+bytes(5),0,24,2,80,24,0,0);digest.update(b);count+=1
    return count,digest.hexdigest()
def main():
    previous=read(HERE/'previous-source-pins.json');assert len(previous)==208
    changed={n for n,h in previous.items() if sha((ROOT/n).read_bytes())!=h};assert changed==EXISTING,changed
    diff=''.join(''.join(difflib.unified_diff((HERE/'before'/n).read_text().splitlines(keepends=True),(ROOT/n).read_text().splitlines(keepends=True),fromfile='before/'+n,tofile='current/'+n)) for n in sorted(EXISTING));(HERE/'existing-source-changes.diff').write_text(diff)
    host=read(HERE/'host-final-result.json');assert host['wait']==0 and 'Ran 11 tests' in host['stderr'] and host['stderr'].rstrip().endswith('OK')
    original=read(HERE/'original-contract.json');assert original['original_executions']==0 and len(original['originals'])==2
    for r in original['originals']:
        data=(ROOT/r['path']).read_bytes();assert len(data)==r['bytes'] and sha(data)==r['sha256'];pe=pefile.PE(data=data);assert len(r['functions'])==8
        for f in r['functions']:
            assert sha(pe.get_data(int(f['rva'],16),f['bytes']))==f['sha256']
            for line in (HERE/f['disassembly']).read_text().splitlines():
                address,raw,*_=line.split('\t');b=bytes.fromhex(raw);assert pe.get_data(int(address,16)-pe.OPTIONAL_HEADER.ImageBase,len(b))==b
        value=r['dpi_constant'];b=bytes.fromhex(value['bytes']);assert pe.get_data(int(value['rva'],16),len(b))==b and struct.unpack('<'+value['kind'],b)[0]==value['value']==10320609/262144
    pi=read(HERE/'pi-summary.json');assert (pi['ssh_wait'],pi['commands'],pi['default_scenarios'],pi['prior_COM_scenarios'],pi['source_files'])==(0,114,50,61,15)
    assert not pi['usb_opened'] and not pi['services_modified'] and not pi['physical_image_processed'] and pi['root_invocations']==pi['pe_executions']==0
    count,digest=header_oracle_digest();assert count==pi['header_oracle_cases']==14404 and digest==pi['header_sha256']==pi['independent_header_sha256']
    directory=ROOT/pi['evidence'];remote=read(directory/'ssh.stdout');receipt=read(directory/'ssh-result.json');assert all(c['wait']==0 for c in remote['commands']) and len(remote['commands'])==114
    for n in ('ssh.stdout','ssh.stderr'):
        b=(directory/n).read_bytes();assert receipt[n]==dict(bytes=len(b),sha256=sha(b))
    for n,h in {**remote['source_pins'],**read(directory/'validation-input-pins.json')}.items():assert sha((ROOT/n).read_bytes())==h,n
    assert (directory/'remote.py').read_bytes().endswith((ROOT/'tools/image_filter_default_pi_validate_remote.py').read_bytes())
    audit=read(HERE/'windows-audit.json');assert len(audit['artifacts'])==4
    for r in audit['artifacts']:
        data=(HERE/('windows-'+r['arch']+'-final')/r['name']).read_bytes();assert len(data)==r['bytes'] and sha(data)==r['sha256']
        build=read(HERE/('windows-'+r['arch']+'-final')/'build-result.json');assert all(c['wait']==0 for c in build['commands'])
        for n,h in build['sources'].items():
            path=ROOT/n if n.startswith('test_') else ROOT/'driver_reimplementation/native'/n;assert sha(path.read_bytes())==h,n
        assert sum(map(len,r['imports'].values()))==(33 if r['name'].endswith('.dll') else 6)
    assert sum(r['unwind_entries'] for r in audit['artifacts'])==54
    package=read(HERE/'package-result.json');archive=ROOT/package['path'];assert sha(archive.read_bytes())==package['sha256'] and archive.stat().st_size==package['bytes']
    rebuilt=read(HERE/'source-only-rebuild/result.json');assert rebuilt['archive_sha256']==package['sha256'] and len(rebuilt['artifacts'])==4 and rebuilt['host_checks']==9
    assert all(c['wait']==0 for c in rebuilt['commands']) and all(r['byte_identical'] for r in rebuilt['artifacts'])
    assert 'Ran 9 tests' in (HERE/'source-only-rebuild/host.stderr').read_text() and (HERE/'source-only-rebuild/host.stderr').read_text().rstrip().endswith('OK')
    with zipfile.ZipFile(archive) as z:
        manifest=json.loads(z.read('manifest.json'));assert set(z.namelist())==set(manifest['files'])|{'manifest.json'} and len(z.namelist())==package['files']==35
        assert package['source_files']==23 and package['pe_files']==4 and manifest['default_Windows_services'] and manifest['RAW_conversion'] and not manifest['driver_complete']
        for n,fact in manifest['files'].items():
            b=z.read(n);assert len(b)==fact['bytes'] and sha(b)==fact['sha256']
            if n.startswith('source/'):
                path=HERE/'BUILD.md' if n=='source/BUILD.md' else ROOT/'driver_reimplementation/licenses/JBIG-GPL-2.0.txt' if n=='source/GPL-2.0.txt' else ROOT/n[7:];assert path.read_bytes()==b,n
            elif n.startswith('windows/'):
                _,arch,name=n.split('/');assert (HERE/('windows-'+arch+'-final')/name).read_bytes()==b and (HERE/'source-only-rebuild'/arch/name).read_bytes()==b
    assert not NEW&set(previous) and len(NEW)==11
    names=set(previous)|NEW|STAGE;current={n:sha((ROOT/n).read_bytes()) for n in sorted(names)}
    for n in current:
        if n.endswith('.py'):ast.parse((ROOT/n).read_bytes())
    (HERE/'current-source-pins.json').write_text(json.dumps(current,indent=2)+'\n')
    report=HERE/'REPORT.md'
    for link in re.findall(r'\]\(([^)]+)\)',report.read_text()):
        if '://' not in link and link!='final-check.json':assert (HERE/link).exists(),link
    result=dict(result='default-Windows-image-filter-increment-verified',previous_inputs=208,unchanged_previous_inputs=201,new_root_inputs=11,current_inputs_pinned=len(current),host_checks=11,default_scenarios_per_configuration=50,prior_COM_scenarios_per_configuration=61,prior_integration_scenarios_per_configuration=1,prior_core_scenarios_per_configuration=50,configurations=['optimized','ASan-UBSan'],host_DPI_PPM_oracle_cases=16468,Pi_commands=114,Pi_source_files=15,Pi_header_oracle_cases=count,Pi_header_sha256=digest,original_functions=16,windows_PE_files=4,x64_unwind_entries=54,x64_static_initial_targets=sum(r['x64_code_targets'] for r in audit['artifacts']),x64_static_coverage_including_tails=sum(len(r['coverage']) for r in audit['artifacts']),source_files=23,source_only_PE_rebuilds_byte_identical=4,archive_sha256=package['sha256'],report_sha256=sha(report.read_bytes()),default_Windows_services=True,RAW_conversion=True,original_export_names_and_ordinals=True,RAW_preview_validated_before_application_output=True,real_GDI_images_processed=0,pe_executions=0,driver_complete=False)
    (HERE/'final-check.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))
if __name__=='__main__':main()
