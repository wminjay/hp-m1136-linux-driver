"""Verify this native printing increment and preserve its local evidence once."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]


def pin(data):return dict(bytes=len(data),sha256=hashlib.sha256(data).hexdigest())
def read(name):return json.loads((HERE/name).read_text())


def inputs():
    sys.path.insert(0,str(ROOT))
    import pefile
    baseline=read('baseline.json');changed=[]
    for n,wanted in baseline['sources'].items():
        if hashlib.sha256((ROOT/n).read_bytes()).hexdigest()!=wanted:
            changed.append(n)
            assert hashlib.sha256((HERE/'before'/n).read_bytes()).hexdigest()==wanted,n
    assert set(changed)=={'GOAL.md','DEVELOPMENT.md','analysis/full-driver/REIMPLEMENTATION-MATRIX.md'}
    previous=ROOT/baseline['previous_stage'];checkpoint=json.loads((previous/'checkpoint.json').read_text())
    for n,wanted in checkpoint['manifests'].items():assert pin((previous/n).read_bytes())==wanted
    old=json.loads((previous/'evidence-pins.json').read_text())
    for n,wanted in old.items():assert pin((previous/n).read_bytes())==wanted,n
    host=read('host-03/validation.json')
    assert pin((HERE/'host-03/cases.bin').read_bytes())==dict(bytes=host['fixture_bytes'],sha256=host['fixture_sha256'])
    expected=dict(result='passed',cases=362,jbig=330,jobs=32,rejected=35,output_bytes=294326,guards=10)
    assert host['native']==dict(optimized=expected,sanitized=expected)
    assert (host['independent_images'],host['independent_encode_decode_calls'])==(306,612)
    checks=read('host-03/reference-checks.json')
    assert len(checks)==306 and sum(c['at_moves'] for c in checks)==6
    assert any(c['width']==512 and c['height']==977 and c['encoded_bytes']==65556 for c in checks)
    assert all((HERE/'host-03'/('run-'+n+'.stderr')).read_bytes()==b'' for n in ('optimized','sanitized'))
    for n,digest in host['source_sha256'].items():assert hashlib.sha256((ROOT/n).read_bytes()).hexdigest()==digest,n
    pi=read('pi-02/validation.json')
    assert pi['uid']==1000 and pi['machine']=='armv6l' and pi['ELF']['class_byte']==1 and pi['ELF']['machine']==40
    assert pi['native']==dict(optimized=expected,unoptimized=expected)
    for n,digest in pi['source_sha256'].items():
        p=HERE/'host-03/cases.bin' if n=='cases.bin' else ROOT/n if n.startswith('test_') else ROOT/'driver_reimplementation/native'/n
        assert hashlib.sha256(p.read_bytes()).hexdigest()==digest,n
    native=read('windows-native-observation.json')
    assert native['PRINT_EXIT']==0 and native['native']==expected and not native['x86_executed']
    assert not native['Windows_installed'] and not native['Windows_EULA_accepted'] and not native['real_USB']
    assert native['fixtures_sha256']==host['fixture_sha256']
    imports={}
    for arch,machine in (('x86',0x14c),('x64',0x8664)):
        folder=HERE/('windows-'+arch+'-03');build=json.loads((folder/'build-result.json').read_text())
        if arch=='x64':assert native['artifacts']==build['artifacts']
        for n,digest in build['sources'].items():
            p=ROOT/n if n.startswith('test_') else ROOT/'driver_reimplementation/native'/n
            assert hashlib.sha256(p.read_bytes()).hexdigest()==digest,n
        for n,wanted in build['artifacts'].items():
            data=(folder/n).read_bytes();assert pin(data)==wanted
            pe=pefile.PE(data=data);assert pe.FILE_HEADER.Machine==machine
            assert pe.OPTIONAL_HEADER.DllCharacteristics&0x140==0x140
            dlls={s.dll.decode():[i.name.decode() for i in s.imports] for s in getattr(pe,'DIRECTORY_ENTRY_IMPORT',[])}
            imports[arch+'/'+n]=dlls
            if n.endswith('.dll'):
                assert not dlls
                assert {s.name.decode() for s in pe.DIRECTORY_ENTRY_EXPORT.symbols}=={'pj_workspace','pj_jbig_encode','pj_build_job'}
            else:assert set(dlls)=={'KERNEL32.dll'}
            if arch=='x64':
                assert len(pe.DIRECTORY_ENTRY_EXCEPTION)>0
                assert data==(HERE/'windows-run-01/media'/n).read_bytes()
    media=read('windows-run-01/media.json')
    assert hashlib.sha256(Path(media['ISO']).read_bytes()).hexdigest()==media['iso_sha256']
    for n,wanted in media['files'].items():assert pin((HERE/'windows-run-01/media'/n).read_bytes())==wanted
    delivery=read('delivery-result.json')
    assert delivery['result']=='passed-source-only-rebuild' and delivery['PEs_rebuilt']==4
    assert pin((ROOT/delivery['source_archive']).read_bytes())==delivery['archive_pin']
    assert read('delivery-01/host-isolated/validation.json')==host
    for arch in ('x86','x64'):
        build=read('windows-'+arch+'-03/build-result.json')
        assert read('delivery-01/windows-'+arch+'/build-result.json')==build
        assert delivery['artifacts'][arch]==build['artifacts']
    return dict(changed_existing=sorted(changed),previous_evidence_files=len(old),
        cases_per_run=362,reference_images=306,Pi_ARM32=True,WinPE_x64=True,x86_native=False,
        rebuilt_PEs=4,driver_DDI=False,spooler_IO=False,real_USB=False,driver_complete=False),imports


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    options=parser.add_mutually_exclusive_group();options.add_argument('--preflight',action='store_true');options.add_argument('--seal',action='store_true')
    args=parser.parse_args();result,imports=inputs()
    if args.preflight:print(json.dumps(dict(result='passed-inputs',**result)));return
    if args.seal:
        assert not (HERE/'checkpoint.json').exists()
        assert not subprocess.check_output(['git','status','--porcelain'],cwd=ROOT),'Commit source first'
        (HERE/'audit-result.json').write_text(json.dumps(result,indent=2)+'\n')
        (HERE/'imports-final.json').write_text(json.dumps(imports,indent=2)+'\n')
        names=subprocess.check_output(['git','ls-files','-z'],cwd=ROOT).decode().split('\0')
        sources={n:hashlib.sha256((ROOT/n).read_bytes()).hexdigest() for n in sorted(names) if n}
        (HERE/'current-source-pins.json').write_text(json.dumps(sources,indent=2)+'\n')
        excluded={'checkpoint.json','current-source-pins.json','evidence-pins.json'}
        evidence={str(p.relative_to(HERE)):pin(p.read_bytes()) for p in sorted(HERE.rglob('*'))
                  if p.is_file() and p.name not in excluded and '__pycache__' not in p.parts}
        (HERE/'evidence-pins.json').write_text(json.dumps(evidence,indent=2)+'\n')
        commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT).decode().strip()
        checkpoint=dict(implementation_commit=commit,manifests={n:pin((HERE/n).read_bytes())
            for n in ('current-source-pins.json','evidence-pins.json')},sources=len(sources),evidence_files=len(evidence),**result)
        (HERE/'checkpoint.json').write_text(json.dumps(checkpoint,indent=2)+'\n')
    checkpoint=read('checkpoint.json')
    for n,wanted in checkpoint['manifests'].items():assert pin((HERE/n).read_bytes())==wanted
    for n,digest in read('current-source-pins.json').items():assert hashlib.sha256((ROOT/n).read_bytes()).hexdigest()==digest,n
    for n,wanted in read('evidence-pins.json').items():assert pin((HERE/n).read_bytes())==wanted,n
    print(json.dumps(dict(result='passed-sealed-printing-increment',commit=checkpoint['implementation_commit'],**result)))


if __name__=='__main__':main()
