"""Audit complete GC context reference, portable implementation and sealed lineage."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import tarfile
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
EXPECTED=dict(result='passed',original_cases=640,complete_context_images=640,unaligned_images=640,PDEV_bridges=596,PDEV_refused=44,bounds=1723)
CHANGED={'.gitignore','GOAL.md','analysis/full-driver/REIMPLEMENTATION-MATRIX.md'}
def pin(b):return dict(bytes=len(b),sha256=hashlib.sha256(b).hexdigest())
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(n):return json.loads((HERE/n).read_text())
def source(n):return ROOT/('driver_reimplementation/native/'+n if n.startswith('print_') else n)
def inputs():
    base=read('baseline.json');previous=ROOT/base['previous_stage'];checkpoint=json.loads((previous/'checkpoint.json').read_text())
    assert base['implementation_commit']==checkpoint['implementation_commit']=='33f0cb630ad58216a447688ec2b0171415f611b4'
    assert base['sources']==json.loads((previous/'current-source-pins.json').read_text())
    changed=[]
    for n,h in base['sources'].items():
        if digest(ROOT/n)!=h:changed.append(n);assert n in CHANGED and digest(HERE/'before'/n)==h,n
    assert set(changed)==CHANGED
    for n,wanted in checkpoint['manifests'].items():assert pin((previous/n).read_bytes())==wanted
    evidence=json.loads((previous/'evidence-pins.json').read_text())
    for n,wanted in evidence.items():assert pin((previous/n).read_bytes())==wanted,n
    ref=read('original-02/validation.json');assert ref==read('original-reproduced-02/validation.json')
    for n in ('cases.bin','reference-source.py'):assert (HERE/'original-02'/n).read_bytes()==(HERE/'original-reproduced-02'/n).read_bytes()
    assert ref['generator_sha256']==digest(HERE/'reference.py')==digest(HERE/'original-02/reference-source.py')
    assert ref['SD_sha256']==digest(ROOT/'extracted/drv32/HPM1210SD.DLL')=='54d1114392f917d0b25fa6e39e23b16b85b104e968a2aba43d84e98ea8db83aa'
    assert ref['GC_sha256']==digest(ROOT/'extracted/drv32/HPM1210GC.dll')=='346efc7fba909b0a8f1d723478c2078f6ff8015e138cb617d92a2b84a789c1e6'
    assert ref['method']=='complete-original-GC-GetDDMInfo-with-original-GC-SD-validation-and-SD-DevParams-explicit-configuration-fixtures' and ref['cases']==640
    assert ref['configuration_provider_fixture'] and not any(ref[k] for k in ('Windows_native','renderer','spooler'))
    b=(HERE/'original-02/cases.bin').read_bytes();assert pin(b)==dict(bytes=2508812,sha256='10e73cc68a15c40846500580f5a469790722c03239eabee982bac047b2c34d0e')
    assert ref['fixture_bytes']==len(b) and ref['fixture_sha256']==pin(b)['sha256'] and b[:8]==b'PCREF01\0' and struct.unpack_from('<I',b,8)==(640,)
    offset=12;paths=Counter();returns=Counter();bridges=0
    for index,row in enumerate(ref['rows']):
        case,value,cn,n=struct.unpack_from('<4I',b,offset);offset+=16;before=b[offset+cn:offset+cn+n];after=b[offset+cn+n:offset+cn+n*2];offset+=cn+n*2
        assert case==index==row['index'] and value==row['returned'] and n==1720
        assert before==(HERE/f'original-02/case-{index:03d}.before').read_bytes() and after==(HERE/f'original-02/case-{index:03d}.after').read_bytes()
        assert row['instructions']>0 and row['stdcall_stack'] and row['nonvolatile_GP'] and row['procedures']==['ValidateDevmode','DevParams']
        assert pin(after[:976])['sha256']==row['mode_sha256'] and pin(after[976:])['sha256']==row['context_sha256']
        paths[row['paths'][0] if row['paths'] else 'plain']+=1;returns[value]+=1
        assert struct.unpack_from('<HH',after,36)==(156,0x334) and struct.unpack_from('<I',after,156+0x174)==(0x334,)
        c=after[976:];assert struct.unpack_from('<III',c)==(0x600,0x2e8,2) and struct.unpack_from('<I',c,0x98)==(0x400,)
        assert struct.unpack_from('<II',c,0x170)==(0x20080000,0x2008009c)
        x,y=struct.unpack_from('<II',c,0x104);dx,dy=struct.unpack_from('<II',c,0x11c);stride=(x*3+3)&~3
        bridges+=bool(x and y and y<=0x7fffffff and stride<=0x7fffffff and stride*y<=0xffffffff and 0<dx<=65535 and 0<dy<=65535)
    assert offset==len(b) and len(ref['rows'])==640 and paths==dict(plain=128,nup=128,alternate=128,scale=128,poster=128) and returns=={1:520,0:120} and bridges==596
    assert sum(len(row['geometry']) for row in ref['rows'])==520 and sum(row['instructions'] for row in ref['rows'])==2664718
    host=read('host-01/validation.json');pi=read('pi-01/validation.json');package=read('delivery-01/validation.json')
    assert host['result']=='passed' and host['native']==dict(optimized=EXPECTED,sanitized=EXPECTED) and not host['Windows_native'] and host['configuration_provider_fixture']
    assert pi['result']=='passed' and pi['native']==dict(O0=EXPECTED,O2=EXPECTED) and read('pi-01/ssh-result.json')['exit']==0
    assert pi['uid']==1000 and pi['machine']=='armv6l' and pi['ELF']==dict(class_byte=1,machine=40)
    for n,h in host['sources'].items():assert digest(source(n))==digest(HERE/'host-01'/n)==pi['source_sha256'][n]==h,n
    assert host['fixture_sha256']==pi['source_sha256']['cases.bin']==ref['fixture_sha256']
    assert len(read('host-01/commands.json'))==4 and all(c['exit']==0 for c in read('host-01/commands.json')) and all(c['exit']==0 for c in pi['commands'])
    assert package['result']=='passed-isolated-source-build' and package['native']==EXPECTED and not any(package[k] for k in ('original_binaries','Windows_native','full_driver'))
    archive=HERE/'delivery-01/m1136-context-source.tar.gz';assert pin(archive.read_bytes())==package['bundle']
    with tarfile.open(archive,'r:gz') as tar:
        names=set()
        for m in tar.getmembers():
            assert m.isfile() and not Path(m.name).is_absolute() and '..' not in Path(m.name).parts;payload=tar.extractfile(m).read();names.add(m.name)
            if m.name=='manifest.json':assert json.loads(payload)==package['members'];continue
            assert pin(payload)==package['members'][m.name]
            if m.name!='README.md':assert pin((HERE/'original-02/cases.bin' if m.name=='cases.bin' else ROOT/m.name).read_bytes())==package['members'][m.name]
        assert names==set(package['members'])|{'manifest.json'}
    coff=read('coff-01/validation.json');assert not any(coff[k] for k in ('linked','executed','Windows_native')) and all(c['exit']==0 for c in coff['commands'])
    for n,h in coff['sources'].items():assert digest(source(n))==h
    for arch,machine in (('x86',0x14c),('x64',0x8664)):
        raw=(HERE/'coff-01'/f'context-{arch}.obj').read_bytes();assert struct.unpack_from('<H',raw)[0]==machine and dict(machine=machine,**pin(raw))==coff['artifacts'][arch]
    return dict(changed_existing=sorted(changed),baseline_sources=len(base['sources']),previous_evidence_files=len(evidence),original_paths=dict(paths),original_returns=dict(returns),native=EXPECTED,
        complete_GetDDMInfo_computation=True,PDEV_computed_geometry_synthetic_W_carrier=True,Pi_ELF32_O0_O2=True,source_only_isolated=True,previous_production_changed=False,
        configuration_provider_fixture=True,reference_tokens=True,Windows_native=False,original_SD_GC_ABI=False,GC_configuration=False,original_W_packaging=False,renderer=False,spooler=False,driver_complete=False)
def main():
    p=argparse.ArgumentParser(description=__doc__);g=p.add_mutually_exclusive_group();g.add_argument('--preflight',action='store_true');g.add_argument('--seal',action='store_true');a=p.parse_args();result=inputs()
    if a.preflight:print(json.dumps(dict(result='passed-context-inputs',**result)));return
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
    print(json.dumps(dict(result='passed-sealed-context',commit=receipt['implementation_commit'],**result)))
if __name__=='__main__':main()
