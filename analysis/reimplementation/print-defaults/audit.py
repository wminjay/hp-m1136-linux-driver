"""Audit complete GC standard defaults reference, portable implementation and sealed lineage."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import tarfile
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
EXPECTED=dict(result='passed',original_cases=512,default_images=512,unaligned_images=512,public_sizes=1024,context_chains=155,bounds=979)
CHANGED={'.gitignore','GOAL.md','analysis/full-driver/REIMPLEMENTATION-MATRIX.md'}
def pin(b):return dict(bytes=len(b),sha256=hashlib.sha256(b).hexdigest())
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def read(n):return json.loads((HERE/n).read_text())
def source(n):return ROOT/('driver_reimplementation/native/'+n if n.startswith('print_') else n)
def inputs():
    base=read('baseline.json');previous=ROOT/base['previous_stage'];checkpoint=json.loads((previous/'checkpoint.json').read_text())
    assert base['implementation_commit']==checkpoint['implementation_commit']=='78eefacc6fc46cae0c041ef7e521f2f89c41e10d'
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
    assert ref['method']=='complete-original-GC-standard-defaults-with-original-descriptor-readers-and-SD-defaults-explicit-configuration-fixtures' and ref['cases']==512
    assert ref['configuration_provider_fixture'] and ref['CRT_TLS_fixture'] and not any(ref[k] for k in ('Windows_native','renderer','spooler'))
    b=(HERE/'original-02/cases.bin').read_bytes();assert pin(b)==dict(bytes=3340490,sha256='1b812c0c3a8523aa8605570769d57bb70d1af7ba7197d01d96e9bb858fec768c')
    assert ref['fixture_bytes']==len(b) and ref['fixture_sha256']==pin(b)['sha256'] and b[:8]==b'GSREF01\0' and struct.unpack_from('<I',b,8)==(512,)
    offset=12;sizes=Counter();returns=Counter();chains=0
    for index,row in enumerate(ref['rows']):
        case,value,ps,pv,cn,n,nc=struct.unpack_from('<7I',b,offset);offset+=28;cfg=b[offset:offset+cn];before=b[offset+cn:offset+cn+n];after=b[offset+cn+n:offset+cn+n*2];chain=b[offset+cn+n*2:offset+cn+n*2+nc];offset+=cn+n*2+nc
        assert case==index==row['index'] and value==row['returned'] and ps==row['public_size'] and pv==row['public_version'] and n==2048
        assert before==(HERE/f'original-02/case-{index:03d}.before').read_bytes() and after==(HERE/f'original-02/case-{index:03d}.after').read_bytes()
        assert row['instructions']>0 and row['stdcall_stack'] and row['nonvolatile_GP']
        assert pin(before)['sha256']==row['input_sha256'] and pin(after)['sha256']==row['output_sha256']
        nb,np,nr=struct.unpack_from('<3I',cfg);env=struct.unpack_from('<13I',cfg,4*(14+nb+np+2*nr))
        assert value==env[3] and row['defaults_calls']==2*int(bool(env[3] and env[8]))
        sizes[ps]+=1;returns[value]+=1
        if not value:assert before==after and not row['reads'] and not row['procedures']
        else:
            assert struct.unpack_from('<4H',after,32)==(pv,env[5]&65535,ps,0x334 if env[8] else 0x200)
            assert struct.unpack_from('<II',after,ps)==(0x4d444453,0x600)
            if env[8]:assert struct.unpack_from('<I',after,ps+8)==(0x600,)
            assert {r['profile'] for r in row['reads']}=={0,1}
        want_chain=bool(index%2==0 and env[3] and env[8] and ps>=136)
        assert want_chain==bool(nc)==bool(row['chain'])
        if nc:
            assert nc==ps+0x334+0x2e8 and row['chain']['returned']==1 and row['chain']['stdcall_stack'] and row['chain']['nonvolatile_GP'] and row['chain']['instructions']>0
            assert chain==(HERE/f'original-02/case-{index:03d}.chain').read_bytes() and pin(chain)['sha256']==row['chain']['sha256'];chains+=1
    assert offset==len(b) and len(ref['rows'])==512 and returns=={1:495,0:17} and sizes=={156:292,124:76,148:72,68:72} and chains==155
    assert sum(r['defaults_calls'] for r in ref['rows'])==880 and sum(r['instructions'] for r in ref['rows'])==11045128
    assert sum(r['chain']['instructions'] for r in ref['rows'] if r['chain'])==640579
    host=read('host-01/validation.json');pi=read('pi-01/validation.json');package=read('delivery-01/validation.json')
    assert host['result']=='passed' and host['native']==dict(optimized=EXPECTED,sanitized=EXPECTED) and not host['Windows_native'] and host['configuration_provider_fixture']
    assert pi['result']=='passed' and pi['native']==dict(O0=EXPECTED,O2=EXPECTED) and read('pi-01/ssh-result.json')['exit']==0
    assert pi['uid']==1000 and pi['machine']=='armv6l' and pi['ELF']==dict(class_byte=1,machine=40)
    for n,h in host['sources'].items():assert digest(source(n))==digest(HERE/'host-01'/n)==pi['source_sha256'][n]==h,n
    assert host['fixture_sha256']==pi['source_sha256']['cases.bin']==ref['fixture_sha256']
    assert len(read('host-01/commands.json'))==4 and all(c['exit']==0 for c in read('host-01/commands.json')) and all(c['exit']==0 for c in pi['commands'])
    assert package['result']=='passed-isolated-source-build' and package['native']==EXPECTED and not any(package[k] for k in ('original_binaries','Windows_native','full_driver'))
    archive=HERE/'delivery-01/m1136-defaults-source.tar.gz';assert pin(archive.read_bytes())==package['bundle']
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
        raw=(HERE/'coff-01'/f'defaults-{arch}.obj').read_bytes();assert struct.unpack_from('<H',raw)[0]==machine and dict(machine=machine,**pin(raw))==coff['artifacts'][arch]
    return dict(changed_existing=sorted(changed),baseline_sources=len(base['sources']),previous_evidence_files=len(evidence),original_sizes=dict(sizes),original_returns=dict(returns),original_chains=chains,native=EXPECTED,
        GC_standard_defaults=True,public_size_selection=True,defaults_to_context_chain=True,Pi_ELF32_O0_O2=True,source_only_isolated=True,previous_production_changed=False,
        configuration_provider_fixture=True,CRT_TLS_fixture=True,Windows_native=False,original_SD_GC_ABI=False,GC_configuration=False,original_W_packaging=False,renderer=False,spooler=False,driver_complete=False)

def main():
    p=argparse.ArgumentParser(description=__doc__);g=p.add_mutually_exclusive_group();g.add_argument('--preflight',action='store_true');g.add_argument('--seal',action='store_true');a=p.parse_args();result=inputs()
    if a.preflight:print(json.dumps(dict(result='passed-default-inputs',**result)));return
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
    print(json.dumps(dict(result='passed-sealed-defaults',commit=receipt['implementation_commit'],**result)))
if __name__=='__main__':main()
