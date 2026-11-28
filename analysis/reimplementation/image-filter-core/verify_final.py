"""Verify this core increment against source, original, Pi and build evidence."""
from pathlib import Path
import ast,difflib,hashlib,json,re,struct,zipfile
import pefile

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
DOCS={'GOAL.md','driver_reimplementation/README.md','driver_reimplementation/native/README.md','analysis/full-driver/REIMPLEMENTATION-MATRIX.md'}
def sha(b):return hashlib.sha256(b).hexdigest()
def read(p):return json.loads(p.read_text())
def main():
    previous=read(HERE/'previous-source-pins.json');changed={n for n,h in previous.items() if sha((ROOT/n).read_bytes())!=h};assert changed==DOCS,changed
    diff=''.join(''.join(difflib.unified_diff((HERE/'before'/n).read_text().splitlines(keepends=True),(ROOT/n).read_text().splitlines(keepends=True),fromfile='before/'+n,tofile='current/'+n)) for n in sorted(DOCS));(HERE/'existing-source-changes.diff').write_text(diff)
    host=read(HERE/'host-final-result.json');assert host['wait']==0 and 'Ran 4 tests' in host['stderr'] and host['stderr'].rstrip().endswith('OK')
    original=read(HERE/'original-contract.json');assert len(original['originals'])==2 and original['original_executions']==0
    for r in original['originals']:
        data=(ROOT/r['path']).read_bytes();assert sha(data)==r['sha256'];pe=pefile.PE(data=data)
        for f in r['functions']:
            code=pe.get_data(int(f['rva'],16),f['bytes']);assert sha(code)==f['sha256']
            for line in (HERE/f['disassembly']).read_text().splitlines():
                address,raw,*_=line.split('\t');b=bytes.fromhex(raw);assert pe.get_data(int(address,16)-pe.OPTIONAL_HEADER.ImageBase,len(b))==b
        for v in r['constants'].values():
            b=bytes.fromhex(v['bytes']);assert pe.get_data(int(v['rva'],16),len(b))==b and struct.unpack('<'+v['kind'],b)[0]==v['value']
    pi=read(HERE/'pi-summary.json');assert pi['ssh_wait']==0 and pi['commands']==51 and pi['scenarios']==50 and pi['synthetic_bmp_decodes']==11
    assert pi['numeric_digest']==dict(pairs=1002001,x86=2749153276,x64=322313729) and not pi['usb_opened'] and not pi['services_modified'] and pi['root_invocations']==0
    directory=ROOT/pi['evidence'];remote=read(directory/'ssh.stdout');receipt=read(directory/'ssh-result.json')
    for n in ('ssh.stdout','ssh.stderr'):
        b=(directory/n).read_bytes();assert receipt[n]==dict(bytes=len(b),sha256=sha(b))
    assert all(c['wait']==0 for c in remote['commands'])
    for n,h in {**remote['source_pins'],**read(directory/'validation-input-pins.json')}.items():assert sha((ROOT/n).read_bytes())==h,n
    assert (directory/'remote.py').read_bytes().endswith((ROOT/'tools/image_filter_pi_validate_remote.py').read_bytes())
    audit=read(HERE/'windows-audit.json');assert len(audit['artifacts'])==4
    for r in audit['artifacts']:
        data=(HERE/('windows-'+r['arch']+'-final')/r['name']).read_bytes();assert len(data)==r['bytes'] and sha(data)==r['sha256']
    assert sum(r['unwind_entries'] for r in audit['artifacts'])==10
    package=read(HERE/'package-result.json');archive=ROOT/package['path'];assert sha(archive.read_bytes())==package['sha256'] and archive.stat().st_size==package['bytes']
    rebuilt=read(HERE/'source-only-rebuild/result.json');assert rebuilt['archive_sha256']==package['sha256'] and len(rebuilt['artifacts'])==4
    assert all(c['wait']==0 for c in rebuilt['commands']) and all(r['byte_identical'] for r in rebuilt['artifacts'])
    pins=read(HERE/'source-pins.json')
    for n,h in pins.items():assert sha((ROOT/n).read_bytes())==h
    with zipfile.ZipFile(archive) as z:
        manifest=json.loads(z.read('manifest.json'));assert set(z.namelist())==set(manifest['files'])|{'manifest.json'} and len(z.namelist())==package['files']==23
        assert not manifest['COM_filter_connected'] and not manifest['RAW_stream_glue']
        for n,fact in manifest['files'].items():
            b=z.read(n);assert len(b)==fact['bytes'] and sha(b)==fact['sha256']
            if n.startswith('source/'):
                current=HERE/'BUILD.md' if n=='source/BUILD.md' else ROOT/'driver_reimplementation/licenses/JBIG-GPL-2.0.txt' if n=='source/GPL-2.0.txt' else ROOT/n[7:]
                assert b==current.read_bytes(),n
            elif n.startswith('windows/'):
                _,arch,name=n.split('/');assert b==(HERE/('windows-'+arch+'-final')/name).read_bytes()
    new_root=set(pins)|{'tools/image_filter_pi_validate.py','tools/image_filter_pi_validate_remote.py'}
    assert not new_root&set(previous)
    stage={'analysis/reimplementation/image-filter-core/'+n for n in ('delivery.py','verify_final.py','BUILD.md')}
    names=set(previous)|new_root|stage;current={n:sha((ROOT/n).read_bytes()) for n in sorted(names)}
    for n in current:
        if n.endswith('.py'):ast.parse((ROOT/n).read_bytes())
    (HERE/'current-source-pins.json').write_text(json.dumps(current,indent=2)+'\n')
    report=HERE/'REPORT.md'
    for link in re.findall(r'\]\(([^)]+)\)',report.read_text()):
        if '://' not in link and link!='final-check.json':assert (HERE/link).exists(),link
    result=dict(result='image-filter-processing-core-increment-verified',previous_inputs=len(previous),previous_product_inputs_unchanged=len(previous)-len(DOCS),new_root_inputs=len(new_root),current_inputs_pinned=len(current),host_checks=4,quantized_input_pairs_per_mode=1002001,numeric_modes=2,geometry_cases=1024,synthetic_scenarios_per_build=50,synthetic_BMP_decodes_per_build=11,pi_commands=51,pi_source_files=6,pi_numeric_digest=pi['numeric_digest'],windows_PE_files=4,x64_unwind_entries=10,source_files=11,independent_PE_rebuilds_byte_identical=4,archive_sha256=package['sha256'],report_sha256=sha(report.read_bytes()),system_dependencies=['GDIPLUS','KERNEL32','MSVCRT-math'],COM_filter_connected=False,RAW_stream_glue=False,real_GDI_images_processed=0,pe_executions=0,driver_complete=False)
    (HERE/'final-check.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))
if __name__=='__main__':main()
