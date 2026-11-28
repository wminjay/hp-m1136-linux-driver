"""Check native evidence scope and source integrity; seal a new phase once."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]


def pin(data):
    return dict(bytes=len(data),sha256=hashlib.sha256(data).hexdigest())


def read(name):
    return json.loads((HERE/name).read_text())


def inputs():
    sys.path.insert(0,str(ROOT))
    import pefile
    from tools.build_twain_native_pipeline_lab import LAB
    LAB=(*LAB,"test_twain_real_dsm_windows.c")
    baseline=read('baseline.json');changed=[]
    for name,digest in baseline['sources'].items():
        if hashlib.sha256((ROOT/name).read_bytes()).hexdigest()!=digest:
            changed.append(name)
            assert hashlib.sha256((HERE/'before'/name).read_bytes()).hexdigest()==digest,name
    assert set(changed)=={'GOAL.md','analysis/full-driver/REIMPLEMENTATION-MATRIX.md',
        'driver_reimplementation/native/twain_events_win32.c','driver_reimplementation/native/twain_events_win32.h',
        'test_twain_events.c','test_twain_events.py','tools/build_twain_native_pipeline_lab.py'}
    old=ROOT/baseline['previous_stage'];checkpoint=json.loads((old/'checkpoint.json').read_text())
    for name,wanted in checkpoint['manifests'].items():assert pin((old/name).read_bytes())==wanted
    old_pins=json.loads((old/'evidence-pins.json').read_text())
    for name,wanted in old_pins.items():assert pin((old/name).read_bytes())==wanted,name
    imports={}
    for arch,machine in (('x86',0x14c),('x64',0x8664)):
        build=HERE/('build-r2-'+arch);receipt=json.loads((build/'build-result.json').read_text())
        assert receipt['production_units']+1==40
        for name,digest in receipt['sources'].items():
            path=ROOT/name if name in LAB else ROOT/'driver_reimplementation/native'/name
            assert hashlib.sha256(path.read_bytes()).hexdigest()==digest,name
            assert path.read_bytes()==(build/name).read_bytes()
        for name,wanted in receipt['artifacts'].items():
            data=(build/name).read_bytes();assert pin(data)==wanted
            pe=pefile.PE(data=data);assert pe.FILE_HEADER.Machine==machine
            assert pe.OPTIONAL_HEADER.DllCharacteristics&0x140==0x140
            symbols={i.dll.decode():[e.name.decode() if e.name else e.ordinal for e in i.imports]
                for i in getattr(pe,'DIRECTORY_ENTRY_IMPORT',[])}
            flat={n for values in symbols.values() for n in values}
            assert not flat&{'DeviceIoControl','CancelIo','GetOverlappedResult'}
            assert not any('setupapi' in n.casefold() for n in symbols)
            if name.endswith('.ds'):
                assert {'CreateThread','WaitForSingleObject','GetModuleHandleExW','LoadLibraryW','GetProcAddress'}<=flat
                exports={e.name.decode():e.ordinal for e in pe.DIRECTORY_ENTRY_EXPORT.symbols}
                assert exports['DS_Entry']==1 and {'LabObserve','LabPrepare','LabRetire'}<=exports.keys()
            imports[arch+'/'+name]=symbols
    native=read('native-final-observation.json');result=native['program_result']
    assert native['DSM_EXIT']==0 and result['result']=='passed'
    assert (result['preview_flows'],result['stream_flows'],result['fallback_flows'],result['cancel_flows'],result['pages'])==(12,12,12,3,60)
    assert not native['physical_scan'] and not native['x86_native'] and not native['Windows_installed']
    assert not result['test_DSM'] and result['official_DSM'] and not result['real_USB']
    assert native['RETIRE_EXIT']==native['EMPTY_DIR_EXIT']==0
    receipt=read('build-r2-x64/build-result.json');media=read('media-r2.json')
    assert native['artifacts']==receipt['artifacts']
    assert pin(Path(media['ISO']).read_bytes())==media['ISO_pin']
    official=read('official-extraction.json')['64']
    assert native['official_DSM_sha256']==official['sha256']
    assert media['files']['payload/TWAINDSM.DLL']=={k:official[k] for k in ('bytes','sha256')}
    assert not any('TWAIN_32' in n.upper() for n in media['files'])
    assert read('native-r1-observation.json')['DSM_EXIT']==1
    assert read('native-r1-observation.json')['winerr']==126
    for name,wanted in receipt['artifacts'].items():assert media['files']['payload/'+name]==wanted
    delivery=read('delivery-result.json')
    assert pin((ROOT/delivery['source_archive']).read_bytes())==delivery['source_pin']
    assert len(delivery['builds'])==2 and delivery['source_files']==180 and delivery['rebuilt_PEs']==8
    assert delivery['isolated_event_methods']==3
    for build in delivery['builds']:
        assert build['byte_identical']
        for label,artifacts in build['artifacts'].items():
            current=read(label+'-'+build['arch']+'/build-result.json')
            expected=current['artifacts'] if label=='build-r2' else {next(iter(artifacts)):{k:current[k] for k in ('bytes','sha256')}}
            assert artifacts==expected
            folder=HERE/(label+'-'+build['arch'])
            if label!='build-r2':
                for name,digest in current['sources'].items():
                    assert hashlib.sha256((ROOT/'driver_reimplementation/native'/name).read_bytes()).hexdigest()==digest
            for name,wanted in artifacts.items():
                assert pin((folder/name).read_bytes())==wanted
                assert pin((HERE/'delivery-01'/('rebuild-'+label+'-'+build['arch'])/name).read_bytes())==wanted
    assert (HERE/'delivery-01/isolated-events.stderr').read_bytes().endswith(b'\nOK\n')
    vm=read('vm-final-observation.json')
    assert not vm['accept_checkbox'] and not vm['Next_enabled'] and not vm['confirmation_received']
    return dict(changed_existing=sorted(changed),previous_evidence_files=len(old_pins),
        native_transfers=36,native_pages=60,native_cancellations=3,isolated_rebuilt_PEs=8,
        x86_native=False,real_USB=False,real_DSM=True,Windows_installed=False,driver_complete=False),imports


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    group=parser.add_mutually_exclusive_group();group.add_argument('--seal',action='store_true');group.add_argument('--preflight',action='store_true')
    args=parser.parse_args();result,imports=inputs()
    if args.preflight:
        print(json.dumps(dict(result='PASS-inputs',**result)));return
    if args.seal:
        assert not (HERE/'checkpoint.json').exists(),'Already sealed'
        assert not subprocess.check_output(['git','status','--porcelain'],cwd=ROOT),'Commit first'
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
    for name,wanted in checkpoint['manifests'].items():assert pin((HERE/name).read_bytes())==wanted
    for name,digest in read('current-source-pins.json').items():assert hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==digest,name
    evidence=read('evidence-pins.json')
    for name,wanted in evidence.items():assert pin((HERE/name).read_bytes())==wanted,name
    print(json.dumps(dict(result='PASS-sealed-official-DSM-increment',commit=checkpoint['implementation_commit'],evidence_files=len(evidence),**result)))


if __name__=='__main__':
    main()
