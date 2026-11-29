"""Audit original GC mode rules, independent C and metadata/child integration."""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import tarfile
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
EXPECTED=dict(result='passed',original_cases=960,validation_calls=1920,sign_calls=1920,confirm_calls=3840,metadata_bridges=960,child_calls=1212,faults=14)
def pin(b):return dict(bytes=len(b),sha256=hashlib.sha256(b).hexdigest())
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(n):return json.loads((HERE/n).read_text())
def source(n):return ROOT/('driver_reimplementation/native/'+n if n.startswith('print_') else n)
def inputs():
    base=read('baseline.json');previous=ROOT/base['previous_stage'];checkpoint=json.loads((previous/'checkpoint.json').read_text())
    assert base['implementation_commit']==checkpoint['implementation_commit']=='88af91934787d7032c0563456f353e7fa571bb8e'
    assert base['sources']==json.loads((previous/'current-source-pins.json').read_text())
    changed=[]
    for n,h in base['sources'].items():
        if digest(ROOT/n)!=h:changed.append(n);assert digest(HERE/'before'/n)==h,n
    assert set(changed)=={'.gitignore','GOAL.md','analysis/full-driver/REIMPLEMENTATION-MATRIX.md'}
    for n,wanted in checkpoint['manifests'].items():assert pin((previous/n).read_bytes())==wanted
    evidence=json.loads((previous/'evidence-pins.json').read_text())
    for n,wanted in evidence.items():assert pin((previous/n).read_bytes())==wanted,n
    ref=read('original-01/validation.json');assert ref==read('original-reproduced-01/validation.json')
    for n in ('cases.bin','reference-source.py'):assert (HERE/'original-01'/n).read_bytes()==(HERE/'original-reproduced-01'/n).read_bytes()
    assert ref['generator_sha256']==digest(HERE/'reference.py')==digest(HERE/'original-01/reference-source.py')
    assert ref['SD_sha256']==digest(ROOT/'extracted/drv32/HPM1210SD.DLL')=='54d1114392f917d0b25fa6e39e23b16b85b104e968a2aba43d84e98ea8db83aa'
    assert ref['GC_sha256']==digest(ROOT/'extracted/drv32/HPM1210GC.dll')=='346efc7fba909b0a8f1d723478c2078f6ff8015e138cb617d92a2b84a789c1e6'
    assert ref['method']=='original-GC-validation-sign-confirm-with-real-SD-child-or-explicit-failed-child-fixture' and ref['cases']==960
    assert ref['configuration_provider_fixture'] and ref['failed_child_fixture'] and not any(ref[k] for k in ('Windows_native','context_builder','renderer','spooler'))
    b=(HERE/'original-01/cases.bin').read_bytes();assert pin(b)==dict(bytes=3410557,sha256='9ba2149851c5f9c09584d1cd5d56c6628103c5abe0ceabc1d36f14889c7b0679')
    assert ref['fixture_bytes']==len(b) and ref['fixture_sha256']==pin(b)['sha256'] and b[:8]==b'GMREF01\0' and struct.unpack_from('<I',b,8)==(960,)
    offset=12;counts=dict(invalid_marker=0,success=0,mutated_failure=0,real_SD_child=0,failed_child=0,confirm_A=0,confirm_W=0)
    for index,row in enumerate(ref['rows']):
        case,value,ca,cw,cn,n=struct.unpack_from('<6I',b,offset);offset+=24;cfg=struct.unpack_from('<'+'I'*(cn//4),b,offset);before=b[offset+cn:offset+cn+n];after=b[offset+cn+n:offset+cn+n*2];signed=b[offset+cn+n*2:offset+cn+n*3];offset+=cn+n*3
        assert case==index==row['index'] and value==row['returned'] and ca==row['confirm_A'] and cw==row['confirm_W']
        assert row['instructions']>0 and row['stdcall_stack'] and row['nonvolatile_GP'] and row['sign_A_W'] and row['corrupt_A_W_rejected_preserved']
        for data,key in ((before,'input_sha256'),(after,'output_sha256'),(signed,'signed_sha256')):assert pin(data)['sha256']==row[key]
        pos=14+cfg[0]+cfg[1]+2*cfg[2];nf,nm,nn=cfg[pos:pos+3];child=cfg[pos+9];assert cn==4*(pos+10+nf+nm+nn) and child==row['child']
        size,extra=struct.unpack_from('<HH',before,36);assert size+extra==n and struct.unpack_from('<I',signed,size+0x174)==(extra,)
        magic=struct.unpack_from('<I',before,size)[0]
        if magic!=0x4d444453:
            assert not value and before==after and row['child_calls']==0 and not row['queries'];counts['invalid_marker']+=1
        else:
            assert row['child_calls']==int(child!=0) and after==signed and struct.unpack_from('<I',after,size+0x174)==(extra,)
            if child==2:assert not value and before!=after;counts['failed_child']+=1;counts['mutated_failure']+=1
            else:assert value==1;counts['success']+=1
            if child==1:counts['real_SD_child']+=1
        counts['confirm_A']+=ca;counts['confirm_W']+=cw
    assert len(ref['rows'])==960 and offset==len(b) and counts==dict(invalid_marker=51,success=606,mutated_failure=303,real_SD_child=303,failed_child=303,confirm_A=363,confirm_W=372)
    host=read('host-01/validation.json');pi=read('pi-01/validation.json');package=read('delivery-01/validation.json')
    assert host['result']=='passed' and host['native']==dict(optimized=EXPECTED,sanitized=EXPECTED) and not host['Windows_native'] and host['configuration_provider_fixture']
    assert pi['result']=='passed' and pi['native']==dict(O0=EXPECTED,O2=EXPECTED) and read('pi-01/ssh-result.json')['exit']==0
    assert pi['uid']==1000 and pi['machine']=='armv6l' and pi['ELF']==dict(class_byte=1,machine=40)
    for n,h in host['sources'].items():assert digest(source(n))==digest(HERE/'host-01'/n)==pi['source_sha256'][n]==h,n
    assert host['fixture_sha256']==pi['source_sha256']['cases.bin']==ref['fixture_sha256']
    assert len(read('host-01/commands.json'))==4 and all(c['exit']==0 for c in read('host-01/commands.json')) and all(c['exit']==0 for c in pi['commands'])
    assert package['result']=='passed-isolated-source-build' and package['native']==EXPECTED and not any(package[k] for k in ('original_binaries','Windows_native','full_driver'))
    archive=HERE/'delivery-01/m1136-mode-source.tar.gz';assert pin(archive.read_bytes())==package['bundle']
    with tarfile.open(archive,'r:gz') as tar:
        names=set()
        for m in tar.getmembers():
            assert m.isfile() and not Path(m.name).is_absolute() and '..' not in Path(m.name).parts;payload=tar.extractfile(m).read();names.add(m.name)
            if m.name=='manifest.json':assert json.loads(payload)==package['members'];continue
            assert pin(payload)==package['members'][m.name]
            if m.name!='README.md':assert pin((HERE/'original-01/cases.bin' if m.name=='cases.bin' else ROOT/m.name).read_bytes())==package['members'][m.name]
        assert names==set(package['members'])|{'manifest.json'}
    coff=read('coff-01/validation.json');assert not any(coff[k] for k in ('linked','executed','Windows_native')) and all(c['exit']==0 for c in coff['commands'])
    for n,h in coff['sources'].items():assert digest(source(n))==h
    for arch,machine in (('x86',0x14c),('x64',0x8664)):
        raw=(HERE/'coff-01'/f'mode-{arch}.obj').read_bytes();assert struct.unpack_from('<H',raw)[0]==machine and dict(machine=machine,**pin(raw))==coff['artifacts'][arch]
    return dict(changed_existing=sorted(changed),baseline_sources=len(base['sources']),previous_evidence_files=len(evidence),original=counts,native=EXPECTED,
        GC_validation=True,private_checksum=True,metadata_tag_bridge=True,Pi_ELF32_O0_O2=True,source_only_isolated=True,previous_production_changed=False,
        configuration_provider_fixture=True,failed_child_fixture=True,Windows_native=False,original_SD_GC_ABI=False,GC_configuration=False,context_builder=False,renderer=False,spooler=False,driver_complete=False)
def main():
    p=argparse.ArgumentParser(description=__doc__);g=p.add_mutually_exclusive_group();g.add_argument('--preflight',action='store_true');g.add_argument('--seal',action='store_true');a=p.parse_args();result=inputs()
    if a.preflight:print(json.dumps(dict(result='passed-mode-inputs',**result)));return
    if a.seal:
        assert not (HERE/'checkpoint.json').exists() and not subprocess.check_output(['git','status','--porcelain'],cwd=ROOT),'Commit implementation first'
        (HERE/'audit-result.json').write_text(json.dumps(result,indent=2)+'\n')
        names=subprocess.check_output(['git','ls-files','-z'],cwd=ROOT).decode().split('\0');sources={n:digest(ROOT/n) for n in sorted(names) if n}
        (HERE/'current-source-pins.json').write_text(json.dumps(sources,indent=2)+'\n');excluded={'checkpoint.json','current-source-pins.json','evidence-pins.json'}
        evidence={str(path.relative_to(HERE)):pin(path.read_bytes()) for path in sorted(HERE.rglob('*')) if path.is_file() and path.name not in excluded and '__pycache__' not in path.parts and not ('source' in path.relative_to(HERE).parts and path.relative_to(HERE).parts[0].startswith('delivery-'))}
        (HERE/'evidence-pins.json').write_text(json.dumps(evidence,indent=2)+'\n');commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT).decode().strip()
        receipt=dict(implementation_commit=commit,sources=len(sources),evidence_files=len(evidence),manifests={n:pin((HERE/n).read_bytes()) for n in ('current-source-pins.json','evidence-pins.json')},**result)
        (HERE/'checkpoint.json').write_text(json.dumps(receipt,indent=2)+'\n')
    receipt=read('checkpoint.json')
    for n,wanted in receipt['manifests'].items():assert pin((HERE/n).read_bytes())==wanted
    for n,h in read('current-source-pins.json').items():assert digest(ROOT/n)==h,n
    for n,wanted in read('evidence-pins.json').items():assert pin((HERE/n).read_bytes())==wanted,n
    print(json.dumps(dict(result='passed-sealed-mode',commit=receipt['implementation_commit'],**result)))
if __name__=='__main__':main()
