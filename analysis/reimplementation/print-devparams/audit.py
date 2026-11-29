"""Audit complete SD control-flow observations and the independent DevParams computation."""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import tarfile
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
EXPECTED=dict(result='passed',original_cases=656,layout_calls=1312,missing_printer=76,PDEV_bridges=602,geometry_rejections=0,zero_geometry=32,faults=12)
def pin(b):return dict(bytes=len(b),sha256=hashlib.sha256(b).hexdigest())
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(n):return json.loads((HERE/n).read_text())
def source(n):return ROOT/('driver_reimplementation/native/'+n if n.startswith('print_') else n)

def inputs():
    base=read('baseline.json');previous=ROOT/base['previous_stage'];checkpoint=json.loads((previous/'checkpoint.json').read_text())
    assert base['implementation_commit']==checkpoint['implementation_commit']=='e2fa8e5be852c90bc9eb7dc756439794ffa27b30'
    assert base['sources']==json.loads((previous/'current-source-pins.json').read_text())
    changed=[]
    for n,h in base['sources'].items():
        if digest(ROOT/n)!=h:changed.append(n);assert digest(HERE/'before'/n)==h,n
    assert set(changed)=={'.gitignore','GOAL.md','analysis/full-driver/REIMPLEMENTATION-MATRIX.md'}
    for n,wanted in checkpoint['manifests'].items():assert pin((previous/n).read_bytes())==wanted
    evidence=json.loads((previous/'evidence-pins.json').read_text())
    for n,wanted in evidence.items():assert pin((previous/n).read_bytes())==wanted,n
    ref=read('original-03/validation.json');assert ref==read('original-reproduced-03/validation.json')
    for n in ('cases.bin','reference-source.py'):assert (HERE/'original-03'/n).read_bytes()==(HERE/'original-reproduced-03'/n).read_bytes()
    assert ref['generator_sha256']==digest(HERE/'reference.py')==digest(HERE/'original-03/reference-source.py')
    assert ref['SD_sha256']==digest(ROOT/'extracted/drv32/HPM1210SD.DLL')=='54d1114392f917d0b25fa6e39e23b16b85b104e968a2aba43d84e98ea8db83aa'
    assert ref['GC_sha256']==digest(ROOT/'extracted/drv32/HPM1210GC.dll')=='346efc7fba909b0a8f1d723478c2078f6ff8015e138cb617d92a2b84a789c1e6'
    assert ref['method']=='complete-original-SD-DevParams-actual-relocated-GC-ReportDimensions-explicit-configuration-fixtures'
    assert ref['cases']==656 and ref['configuration_provider_fixture'] and not ref['Windows_loader'] and not ref['renderer'] and not ref['spooler']
    b=(HERE/'original-03/cases.bin').read_bytes();assert pin(b)==dict(bytes=1893860,sha256='ea4cc1c9cd6273e6bbd36059bd6cce2d862f77831d90ffc929e19a7dc357768b')
    assert ref['fixture_bytes']==len(b) and ref['fixture_sha256']==pin(b)['sha256'] and b[:8]==b'DPREF01\0' and struct.unpack_from('<I',b,8)==(656,)
    offset=12;counts=dict(missing=0,zero=0,success=0,geometry=0,custom=0)
    for index,row in enumerate(ref['rows']):
        case,value,cn,n,sn=struct.unpack_from('<5I',b,offset);offset+=20;cfg=struct.unpack_from('<'+'I'*(cn//4),b,offset)
        before=b[offset+cn:offset+cn+n];after=b[offset+cn+n:offset+cn+2*n];state_before=b[offset+cn+2*n:offset+cn+2*n+sn];state_after=b[offset+cn+2*n+sn:offset+cn+2*n+2*sn];offset+=cn+n*2+sn*2
        assert case==index==row['index'] and value==row['returned'] and row['instructions']>0 and row['stdcall_stack'] and row['nonvolatile_GP'] and row['context_changes_bounded']
        assert n==1180 and sn==108 and cn==4*(14+cfg[0]+cfg[1]+2*cfg[2]+50)
        for data,key in ((before,'input_sha256'),(after,'output_sha256'),(state_before,'state_before_sha256'),(state_after,'state_after_sha256')):assert pin(data)['sha256']==row[key]
        pos=14+cfg[0]+cfg[1]+2*cfg[2];config=cfg[pos:pos+20]
        if not config[0]:
            assert not value and before==after and state_before==state_after and not row['geometry'] and not row['events'];counts['missing']+=1
        else:
            assert len(row['geometry'])==1;geo=row['geometry'][0];assert geo['x']==geo['y'] and geo['alignment']==0 and geo['unit']==0;counts['geometry']+=1
            if geo['paper'][0]==256:counts['custom']+=1
            if index>=640:
                assert config[1]==0 and not value and not geo['x'] and state_after[:8]==state_before[:8] and state_after[12:52]==state_before[12:52];counts['zero']+=1
            else:assert value==1 and struct.unpack_from('<I',state_after,8)[0]%32==0;counts['success']+=1
    assert len(ref['rows'])==656 and offset==len(b) and counts==dict(missing=38,zero=16,success=602,geometry=618,custom=247)
    host=read('host-03/validation.json');pi=read('pi-02/validation.json');package=read('delivery-01/validation.json')
    assert host['result']=='passed' and host['native']==dict(optimized=EXPECTED,sanitized=EXPECTED) and not host['Windows_native'] and host['configuration_provider_fixture']
    assert pi['result']=='passed' and pi['native']==dict(O0=EXPECTED,O2=EXPECTED) and read('pi-02/ssh-result.json')['exit']==0
    assert pi['uid']==1000 and pi['machine']=='armv6l' and pi['ELF']==dict(class_byte=1,machine=40)
    for n,h in host['sources'].items():assert digest(source(n))==digest(HERE/'host-03'/n)==pi['source_sha256'][n]==h,n
    assert host['fixture_sha256']==pi['source_sha256']['cases.bin']==ref['fixture_sha256']
    assert len(read('host-03/commands.json'))==4 and all(c['exit']==0 for c in read('host-03/commands.json')) and all(c['exit']==0 for c in pi['commands'])
    assert package['result']=='passed-isolated-source-build' and package['native']==EXPECTED and not package['original_binaries'] and not package['Windows_native'] and not package['full_driver']
    archive=HERE/'delivery-01/m1136-devparams-source.tar.gz';assert pin(archive.read_bytes())==package['bundle']
    with tarfile.open(archive,'r:gz') as tar:
        names=set()
        for m in tar.getmembers():
            assert m.isfile() and not Path(m.name).is_absolute() and '..' not in Path(m.name).parts;payload=tar.extractfile(m).read();names.add(m.name)
            if m.name=='manifest.json':assert json.loads(payload)==package['members'];continue
            assert pin(payload)==package['members'][m.name]
            if m.name!='README.md':assert pin((HERE/'original-03/cases.bin' if m.name=='cases.bin' else ROOT/m.name).read_bytes())==package['members'][m.name]
        assert names==set(package['members'])|{'manifest.json'}
    coff=read('coff-02/validation.json');assert not coff['linked'] and not coff['executed'] and not coff['Windows_native'] and all(c['exit']==0 for c in coff['commands'])
    for n,h in coff['sources'].items():assert digest(source(n))==h
    for arch,machine in (('x86',0x14c),('x64',0x8664)):
        raw=(HERE/'coff-02'/f'devparams-{arch}.obj').read_bytes();assert struct.unpack_from('<H',raw)[0]==machine and dict(machine=machine,**pin(raw))==coff['artifacts'][arch]
    return dict(changed_existing=sorted(changed),baseline_sources=len(base['sources']),previous_evidence_files=len(evidence),original=counts,native=EXPECTED,
        SD_DevParams_computation=True,Pi_ELF32_O0_O2=True,source_only_isolated=True,previous_production_changed=False,
        configuration_provider_fixture=True,PDEV_extension_carrier_synthetic=True,Windows_native=False,original_SD_GC_ABI=False,GC_configuration=False,GC_private_DEVMODE=False,renderer=False,spooler=False,driver_complete=False)

def main():
    p=argparse.ArgumentParser(description=__doc__);g=p.add_mutually_exclusive_group();g.add_argument('--preflight',action='store_true');g.add_argument('--seal',action='store_true');a=p.parse_args();result=inputs()
    if a.preflight:print(json.dumps(dict(result='passed-devparams-inputs',**result)));return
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
    print(json.dumps(dict(result='passed-sealed-devparams',commit=receipt['implementation_commit'],**result)))
if __name__=='__main__':main()
