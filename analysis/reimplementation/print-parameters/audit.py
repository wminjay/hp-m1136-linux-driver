"""Audit parameter observations, independent core and the unchanged PDEV parser."""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import tarfile
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
EXPECTED=dict(result='passed',defaults=320,validation=2000,dimensions=722,PDEV_bridges=573,geometry_rejections=147,faults=40)
def pin(b):return dict(bytes=len(b),sha256=hashlib.sha256(b).hexdigest())
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(n):return json.loads((HERE/n).read_text())
def source(n):return ROOT/('driver_reimplementation/native/'+n if n.startswith('print_') else n)
def signed(n):return n if n<0x80000000 else n-0x100000000

def inputs():
    base=read('baseline.json');previous=ROOT/base['previous_stage'];checkpoint=json.loads((previous/'checkpoint.json').read_text())
    assert base['implementation_commit']==checkpoint['implementation_commit']=='22b217b3866379d9e370b634c9443aeb71fa2ca7'
    assert base['sources']==json.loads((previous/'current-source-pins.json').read_text())
    changed=[]
    for n,h in base['sources'].items():
        if digest(ROOT/n)!=h:changed.append(n);assert digest(HERE/'before'/n)==h,n
    assert set(changed)=={'.gitignore','GOAL.md','analysis/full-driver/REIMPLEMENTATION-MATRIX.md'}
    for n,wanted in checkpoint['manifests'].items():assert pin((previous/n).read_bytes())==wanted
    evidence=json.loads((previous/'evidence-pins.json').read_text())
    for n,wanted in evidence.items():assert pin((previous/n).read_bytes())==wanted,n
    ref=read('original-04/validation.json');assert ref==read('original-reproduced-04/validation.json')
    for n in ('cases.bin','original-source.py'):assert (HERE/'original-04'/n).read_bytes()==(HERE/'original-reproduced-04'/n).read_bytes()
    assert ref['generator_sha256']==digest(HERE/'original.py')==digest(HERE/'original-04/original-source.py')
    assert ref['SD_sha256']==digest(ROOT/'extracted/drv32/HPM1210SD.DLL') and ref['GC_sha256']==digest(ROOT/'extracted/drv32/HPM1210GC.dll')
    assert ref['counts']==[160,1000,722] and not ref['Windows_loader'] and not ref['spooler'] and not ref['renderer']
    b=(HERE/'original-04/cases.bin').read_bytes();assert pin(b)==dict(bytes=3001484,sha256='c0b2e265be480ffd64f18009495891a70b8c59788e923ad2e3d4d37115311ab3')
    assert ref['fixture_bytes']==len(b) and ref['fixture_sha256']==pin(b)['sha256'] and b[:8]==b'PPREF01\0' and struct.unpack_from('<3I',b,8)==(160,1000,722)
    offset=20;counts=[0,0,0]
    for row in ref['rows']:
        kind,value,cn,n,m=struct.unpack_from('<5I',b,offset);offset+=20;cfg=b[offset:offset+cn];before=b[offset+cn:offset+cn+n];after=b[offset+cn+n:offset+cn+n+m];offset+=cn+n+m
        assert row['kind']==kind and row['index']==counts[kind] and row['returned']==value and row['stdcall_stack'] and row['nonvolatile_GP']
        assert pin(before)['sha256']==row['input_sha256'] and pin(after)['sha256']==row['output_sha256'] and row['instructions']>0
        if kind<2:
            nb,np,nr=struct.unpack_from('<3I',cfg);assert cn==56+4*(nb+np+nr*2) and n==m==1180 and value==(0x134 if kind==0 else 1)
        else:
            x,y,unit,align,*tail=struct.unpack('<15i',cfg);paper=tail[:4];area=tail[4:10];assert n==m==52
            if not x or not y:assert not value and before==after and not row['events']
            else:
                denominator=unit or (x if paper[3]==1 else 254 if paper[3]==2 else 100);events=row['events'];assert value==1 and len(events)==8
                assert events[0]==dict(API='MulDiv',args=[signed((area[4]-area[2])&0xffffffff),x,denominator])
                assert events[1]==dict(API='MulDiv',args=[signed((area[5]-area[3])&0xffffffff),y,denominator])
                assert events[4]==dict(API='MulDiv',args=[area[2],x,denominator]) and events[6]==dict(API='MulDiv',args=[paper[1],x,denominator])
        counts[kind]+=1
    assert counts==[160,1000,722] and offset==len(b)
    host=read('host-04/validation.json');pi=read('pi-01/validation.json');package=read('delivery-01/validation.json')
    assert host['native']==dict(optimized=EXPECTED,sanitized=EXPECTED) and host['result']=='passed'
    assert pi['native']==dict(O0=EXPECTED,O2=EXPECTED) and pi['result']=='passed' and read('pi-01/ssh-result.json')['exit']==0
    assert pi['uid']==1000 and pi['machine']=='armv6l' and pi['ELF']==dict(class_byte=1,machine=40)
    for n,h in host['sources'].items():assert digest(source(n))==digest(HERE/'host-04'/n)==pi['source_sha256'][n]==h,n
    assert host['fixture_sha256']==pi['source_sha256']['cases.bin']==ref['fixture_sha256']
    assert len(read('host-04/commands.json'))==4 and all(c['exit']==0 for c in read('host-04/commands.json')) and all(c['exit']==0 for c in pi['commands'])
    assert package['result']=='passed-isolated-source-build' and package['native']==EXPECTED and not package['original_binaries'] and not package['Windows_native'] and not package['full_driver']
    archive=HERE/'delivery-01/m1136-parameters-source.tar.gz';assert pin(archive.read_bytes())==package['bundle']
    with tarfile.open(archive,'r:gz') as tar:
        names=set()
        for m in tar.getmembers():
            assert m.isfile() and not Path(m.name).is_absolute() and '..' not in Path(m.name).parts;payload=tar.extractfile(m).read();names.add(m.name)
            if m.name=='manifest.json':assert json.loads(payload)==package['members'];continue
            assert pin(payload)==package['members'][m.name]
            if m.name!='README.md':assert pin((HERE/'original-04/cases.bin' if m.name=='cases.bin' else ROOT/m.name).read_bytes())==package['members'][m.name]
        assert names==set(package['members'])|{'manifest.json'}
    coff=read('COFF-observation.json');assert not coff['linked'] and not coff['executed'] and not coff['Windows_native']
    for n,h in coff['sources'].items():assert digest(source(n))==h
    assert coff['undefined']==dict(x86=['__aulldiv'],x64=[])
    for arch,machine in (('x86',0x14c),('x64',0x8664)):
        raw=(HERE/f'parameters-{arch}.obj').read_bytes();assert struct.unpack_from('<H',raw)[0]==machine and dict(machine=machine,**pin(raw))==coff['artifacts'][arch]
    return dict(changed_existing=sorted(changed),baseline_sources=len(base['sources']),previous_evidence_files=len(evidence),original_defaults=160,original_validation=1000,original_dimensions=722,
        native=EXPECTED,Pi_ELF32_O0_O2=True,source_only_isolated=True,previous_production_changed=False,
        Windows_native=False,original_export_ABI=False,GC_standard_defaults=False,full_DevParams=False,renderer=False,spooler=False,driver_complete=False)

def main():
    p=argparse.ArgumentParser(description=__doc__);g=p.add_mutually_exclusive_group();g.add_argument('--preflight',action='store_true');g.add_argument('--seal',action='store_true');a=p.parse_args();result=inputs()
    if a.preflight:print(json.dumps(dict(result='passed-parameter-inputs',**result)));return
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
    print(json.dumps(dict(result='passed-sealed-parameters',commit=receipt['implementation_commit'],**result)))
if __name__=='__main__':main()
