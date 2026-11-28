"""Verify scope/current inputs and seal this partial streaming increment once."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]


def pin(data):return dict(bytes=len(data),sha256=hashlib.sha256(data).hexdigest())
def read(n):return json.loads((HERE/n).read_text())


def inputs():
    sys.path.insert(0,str(ROOT));import pefile
    baseline=read('baseline.json');changed=[]
    for n,digest in baseline['sources'].items():
        if hashlib.sha256((ROOT/n).read_bytes()).hexdigest()!=digest:
            changed.append(n);assert hashlib.sha256((HERE/'before'/n).read_bytes()).hexdigest()==digest,n
    assert set(changed)=={'GOAL.md','analysis/full-driver/REIMPLEMENTATION-MATRIX.md',
        'driver_reimplementation/native/print_job.c','test_print_job_native.py','tools/build_print_job_win32.py',
        'tools/validate_print_job_pi.py','tools/validate_print_job_pi_remote.py'}
    previous=ROOT/baseline['previous_stage'];checkpoint=json.loads((previous/'checkpoint.json').read_text())
    for n,wanted in checkpoint['manifests'].items():assert pin((previous/n).read_bytes())==wanted
    old=json.loads((previous/'evidence-pins.json').read_text())
    for n,wanted in old.items():assert pin((previous/n).read_bytes())==wanted,n
    host=read('host-05/validation.json');job=read('job-regression-02/validation.json');life=read('lifecycle-01/validation.json')
    stream_expected=dict(result='passed',cases=75,writes=186,callbacks=457,output_bytes=45836,rejected=8)
    job_expected=dict(result='passed',cases=362,jbig=330,jobs=32,rejected=35,output_bytes=294326,guards=10)
    assert host['native']==dict(optimized=stream_expected,sanitized=stream_expected)
    assert job['native']==dict(optimized=job_expected,sanitized=job_expected)
    assert host['original_cases']==67 and host['public_decoded_images']==63
    assert job['independent_images']==306 and job['independent_encode_decode_calls']==612
    assert pin((HERE/'host-05/cases.bin').read_bytes())==host['fixture_pin']
    assert hashlib.sha256((HERE/'job-regression-02/cases.bin').read_bytes()).hexdigest()==job['fixture_sha256']
    for receipt in (host,job,life):
        for n,digest in receipt['source_sha256'].items():assert hashlib.sha256((ROOT/n).read_bytes()).hexdigest()==digest,n
    original=read('host-05/original-observations.json');accepted=[r for r in original if r['original']]
    assert len(original)==75 and len(accepted)==67 and sum(r['MMX_feature_fixture'] for r in accepted)==8
    complete=[r for r in accepted if r['public_decode']['complete_image']]
    assert len(complete)==63 and all(r['public_decode']['exit']==0 and r['public_decode']['pixels_equal'] for r in complete)
    assert all(c['stdcall_stack'] and c['nonvolatile_registers'] for r in accepted for c in r['original_calls'])
    assert hashlib.sha256((ROOT/'extracted/drv32/HPM1210GC.dll').read_bytes()).hexdigest()==host['original_sha256']
    assert sum(not r['match'] for r in read('native-comparison-01.json'))==16
    for profile,expected,fixture in (('stream',stream_expected,'host-05'),('job',job_expected,'job-regression-02')):
        pi=read('pi-'+profile+'-01/validation.json')
        assert pi['uid']==1000 and pi['machine']=='armv6l' and pi['ELF']['class_byte']==1 and pi['ELF']['machine']==40
        assert pi['native']==dict(optimized=expected,unoptimized=expected)
        for n,digest in pi['source_sha256'].items():
            p=HERE/fixture/'cases.bin' if n=='cases.bin' else ROOT/n if n.startswith('test_') else ROOT/'driver_reimplementation/native'/n
            assert hashlib.sha256(p.read_bytes()).hexdigest()==digest,n
    native=read('windows-native-observation.json')
    assert native['STREAM_EXIT']==native['JOB_EXIT']==0 and native['stream']==stream_expected and native['job']==job_expected
    assert not native['Windows_installed'] and not native['Windows_EULA_accepted'] and not native['original_GC_native_loaded']
    assert not native['spooler_IO'] and not native['real_USB'] and not native['x86_executed']
    media=read('windows-run-01/media.json');assert pin(Path(media['ISO']).read_bytes())==media['ISO_pin']
    for n,wanted in media['files'].items():assert pin((HERE/'windows-run-01/media'/n).read_bytes())==wanted
    imports={}
    for profile in ('stream','job'):
        for arch,machine in (('x86',0x14c),('x64',0x8664)):
            label=profile+'-'+arch;folder=HERE/(label+'-final');build=read(label+'-final/build-result.json')
            assert read('delivery-01/'+label+'/build-result.json')==build
            for n,digest in build['sources'].items():
                p=ROOT/n if n.startswith('test_') else ROOT/'driver_reimplementation/native'/n
                assert hashlib.sha256(p.read_bytes()).hexdigest()==digest,n
            if arch=='x64':assert native['artifacts'][profile]==build['artifacts']
            for n,wanted in build['artifacts'].items():
                data=(folder/n).read_bytes();assert pin(data)==wanted
                assert pin((HERE/'delivery-01'/label/n).read_bytes())==wanted
                pe=pefile.PE(data=data);assert pe.FILE_HEADER.Machine==machine
                assert pe.OPTIONAL_HEADER.DllCharacteristics&0x140==0x140
                dlls={d.dll.decode():[i.name.decode() for i in d.imports] for d in getattr(pe,'DIRECTORY_ENTRY_IMPORT',[])}
                imports[label+'/'+n]=dlls
                if n.endswith('.dll'):
                    symbols={s.name.decode():s.ordinal for s in pe.DIRECTORY_ENTRY_EXPORT.symbols}
                    if profile=='stream':
                        assert symbols=={'JBIG_End':155,'JBIG_Start':156,'JBIG_StartEx':157,'JBIG_Write':158}
                        assert set(dlls)=={'KERNEL32.dll'} and set(dlls['KERNEL32.dll'])=={'GetProcessHeap','HeapAlloc','HeapFree'}
                    else:assert not dlls and set(symbols)=={'pj_workspace','pj_jbig_encode','pj_build_job'}
                else:assert set(dlls)=={'KERNEL32.dll'}
                if arch=='x64':
                    assert len(pe.DIRECTORY_ENTRY_EXCEPTION)>0
                    assert data==(HERE/'windows-run-01/media'/profile/n).read_bytes()
    delivery=read('delivery-result.json');assert delivery['rebuilt_PEs']==8
    assert not delivery['original_DLL_included'] and not delivery['original_oracle_regenerated']
    assert pin((ROOT/delivery['source_archive']).read_bytes())==delivery['source_pin']
    for variant in ('optimized','sanitized'):
        assert delivery['host']['stream-'+variant]==stream_expected
        assert delivery['host']['job-'+variant]==job_expected
        assert delivery['host']['lifecycle-'+variant]==life['native'][variant]
    return dict(changed_existing=sorted(changed),previous_evidence_files=len(old),stream_cases=75,
        original_observation_cases=67,independent_decoded_images=63,job_regressions=362,Pi_ARM32=True,
        WinPE_x64=True,x86_native=False,isolated_rebuilt_PEs=8,original_narrow_TX_and_optimization_gaps=True,
        full_GC=False,driver_DDI=False,spooler_IO=False,real_USB=False,driver_complete=False),imports


def main():
    parser=argparse.ArgumentParser(description=__doc__);group=parser.add_mutually_exclusive_group()
    group.add_argument('--preflight',action='store_true');group.add_argument('--seal',action='store_true')
    args=parser.parse_args();result,imports=inputs()
    if args.preflight:print(json.dumps(dict(result='passed-inputs',**result)));return
    if args.seal:
        assert not (HERE/'checkpoint.json').exists()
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
    for n,wanted in checkpoint['manifests'].items():assert pin((HERE/n).read_bytes())==wanted
    for n,digest in read('current-source-pins.json').items():assert hashlib.sha256((ROOT/n).read_bytes()).hexdigest()==digest,n
    for n,wanted in read('evidence-pins.json').items():assert pin((HERE/n).read_bytes())==wanted,n
    print(json.dumps(dict(result='passed-sealed-partial-streaming-increment',commit=checkpoint['implementation_commit'],**result)))


if __name__=='__main__':main()
