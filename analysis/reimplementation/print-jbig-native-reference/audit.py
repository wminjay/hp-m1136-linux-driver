"""Pin the native reference investigation, including its unresolved failures."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]


def pin(data):return dict(bytes=len(data),sha256=hashlib.sha256(data).hexdigest())
def read(name):return json.loads((HERE/name).read_text())


def inputs():
    import pefile
    baseline=read('baseline.json');changed=[]
    previous=ROOT/baseline['previous_stage'];checkpoint=json.loads((previous/'checkpoint.json').read_text())
    assert baseline['implementation_commit']==checkpoint['implementation_commit']=='c1691aef2f94e91e72c5fe79a5203ac76c266e52'
    assert baseline['sources']==json.loads((previous/'current-source-pins.json').read_text())
    for name,digest in baseline['sources'].items():
        if hashlib.sha256((ROOT/name).read_bytes()).hexdigest()!=digest:
            changed.append(name);assert hashlib.sha256((HERE/'before'/name).read_bytes()).hexdigest()==digest,name
    assert set(changed)=={'GOAL.md','analysis/full-driver/REIMPLEMENTATION-MATRIX.md'}
    for name,wanted in checkpoint['manifests'].items():assert pin((previous/name).read_bytes())==wanted,name
    old=json.loads((previous/'evidence-pins.json').read_text())
    for name,wanted in old.items():assert pin((previous/name).read_bytes())==wanted,name
    observation=read('windows-observation.json')
    assert observation['evidence_kind']=='manual-transcription-from-CUA-console-not-exported-guest-logs'
    assert observation['cases']==observation['End_returned_cases']==observation['FreeLibrary_returned_cases']==22
    assert observation['equal_cases']==7 and observation['differences']==15
    assert observation['original_GC_native_loaded'] and observation['ordinary_Windows_loader']
    assert observation['candidate_via_private_stripe_engine'] and not observation['production_ABI_expanded']
    for name in ('original_code_patched','dependency_DLL_replacement','Windows_installed','Windows_EULA_accepted',
                 'real_USB','scanner_START','spooler_job','original_paused_VM_modified','Pi_executed_this_stage',
                 'x86_executed','physical_x64_hardware','original_streams_exported'):
        assert observation[name] is False,name
    assert observation['original_ISO_restored'] and observation['own_prompt_closed']
    assert observation['printer_API_calls_by_client']==0
    assert observation['original_streams_independently_decode_supported_by_equality']==7
    assert observation['original_streams_not_independently_decoded']==15
    assert [r['exit'] for r in observation['early_attempts']]==[255,255]
    assert all(r['complete_comparisons']==0 for r in observation['early_attempts'])
    assert observation['early_exit_root_cause']=='unresolved-multiple-changes-before-r3-no-causal-isolation'
    for revision in ('r1','r2','r3'):
        media=read('native-'+revision+'/media.json');build=read('probe-build-'+revision+'/build-result.json')
        assert media['contains_original_binary'] and not media['original_code_patched']
        assert pin(Path(media['ISO']).read_bytes())==media['ISO_pin']
        for name,wanted in media['files'].items():assert pin((HERE/('native-'+revision)/'media'/name).read_bytes())==wanted
        for name,wanted in build['artifacts'].items():
            assert pin((HERE/('probe-build-'+revision)/name).read_bytes())==wanted
            assert media['files'][name]==wanted
    original=ROOT/observation['original']['path']
    assert pin(original.read_bytes())=={k:v for k,v in observation['original'].items() if k!='path'}
    assert observation['original']['sha256']=='1f0cdddc4665e6e47003e1135778cef7054ca2ed5942b07fbe0d69dca419d409'
    build=read('probe-build-r3/build-result.json');assert observation['artifacts']==build['artifacts']
    assert not build['original_binary_included'] and not build['printer_API_calls']
    for name,digest in build['sources'].items():
        source=ROOT/name if name.startswith('test_') else ROOT/'driver_reimplementation/native'/name
        assert hashlib.sha256(source.read_bytes()).hexdigest()==digest,name
        assert hashlib.sha256((HERE/'probe-build-r3'/name).read_bytes()).hexdigest()==digest,name
    name='m1136_original_jbig_test.exe';data=(HERE/'probe-build-r3'/name).read_bytes()
    assert pin(data)==dict(bytes=25088,sha256='3d8cd2e9de10f88266805d646510de5590ebf0d2e6ef569b24066205664cac7f')
    assert data==(HERE/'probe-build-reproduced'/name).read_bytes()
    assert build==read('probe-build-reproduced/build-result.json')
    pe=pefile.PE(data=data);assert pe.FILE_HEADER.Machine==0x8664 and not pe.FILE_HEADER.Characteristics&0x2000
    assert pe.OPTIONAL_HEADER.DllCharacteristics&0x140==0x140 and pe.DIRECTORY_ENTRY_EXCEPTION
    imports={d.dll.decode():[i.name.decode() for i in d.imports] for d in pe.DIRECTORY_ENTRY_IMPORT}
    assert set(imports)=={'KERNEL32.dll'}
    assert set(imports['KERNEL32.dll'])=={'GetModuleFileNameW','LoadLibraryExW','GetProcAddress','FreeLibrary',
        'ExitProcess','GetStdHandle','WriteFile','GetLastError','GetModuleHandleW','GetEnvironmentVariableW','HeapValidate'}
    candidates=read('candidates-r3/validation.json');assert candidates['result']=='passed-independent-candidate-decode' and candidates['cases']==22
    passed={0,10,11,12,15,19,21}
    assert len(candidates['records'])==len(observation['records'])==22
    for index,(candidate,actual) in enumerate(zip(candidates['records'],observation['records'])):
        assert actual['index']==candidate['index']==index
        for key in ('width','height','stripe','options','tx','extended'):assert actual[key]==candidate[key],(index,key)
        assert actual['data_equal']==(index in passed) and actual['events_equal']==(index in passed or index==7)
        assert actual['exit']==(0 if index in passed else 2) and actual['End_callback']==1
        assert actual['CRT_attach']==1 and actual['CRT_heap_present']
        assert actual['HeapValidate']==dict(heap=1,session=1,band=1,pending_list=2,free_list=1)
        assert actual['candidate_bytes']==candidate['bytes']
        assert actual['candidate_SHA256']==candidate['SHA256'] and actual['candidate_pixel_SHA256']==candidate['pixel_SHA256']
        assert candidate['decoded'] and actual['candidate_independently_decoded']
        assert pin((HERE/'candidates-r3'/f'case-{index:02d}.jbg').read_bytes())==dict(bytes=candidate['bytes'],sha256=candidate['SHA256'])
        if index in passed:assert actual['original_bytes']==actual['candidate_bytes']
    return dict(changed_existing=sorted(changed),baseline_sources=len(baseline['sources']),previous_evidence_files=len(old),
        native_original_cases=22,byte_and_callback_matches=7,unresolved_differences=15,original_End_and_unload_returned=22,
        independently_decoded_candidates=22,early_exit_255_unresolved=True,production_code_changed=False,
        physical_x64_hardware=False,Pi_run_this_stage=False,x86_native=False,driver_complete=False,imports=imports)


def main():
    p=argparse.ArgumentParser(description=__doc__);group=p.add_mutually_exclusive_group()
    group.add_argument('--preflight',action='store_true');group.add_argument('--seal',action='store_true');args=p.parse_args()
    result=inputs()
    if args.preflight:print(json.dumps(dict(result='passed-investigation-inputs',**result)));return
    if args.seal:
        assert not (HERE/'checkpoint.json').exists()
        assert not subprocess.check_output(['git','status','--porcelain'],cwd=ROOT),'Commit first'
        (HERE/'audit-result.json').write_text(json.dumps(result,indent=2)+'\n')
        names=subprocess.check_output(['git','ls-files','-z'],cwd=ROOT).decode().split('\0')
        sources={n:hashlib.sha256((ROOT/n).read_bytes()).hexdigest() for n in sorted(names) if n}
        (HERE/'current-source-pins.json').write_text(json.dumps(sources,indent=2)+'\n')
        excluded={'checkpoint.json','current-source-pins.json','evidence-pins.json'}
        evidence={str(p.relative_to(HERE)):pin(p.read_bytes()) for p in sorted(HERE.rglob('*'))
            if p.is_file() and p.name not in excluded and '__pycache__' not in p.parts}
        (HERE/'evidence-pins.json').write_text(json.dumps(evidence,indent=2)+'\n')
        commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT).decode().strip()
        receipt=dict(implementation_commit=commit,sources=len(sources),evidence_files=len(evidence),
            manifests={n:pin((HERE/n).read_bytes()) for n in ('current-source-pins.json','evidence-pins.json')},**result)
        (HERE/'checkpoint.json').write_text(json.dumps(receipt,indent=2)+'\n')
    checkpoint=read('checkpoint.json')
    for name,wanted in checkpoint['manifests'].items():assert pin((HERE/name).read_bytes())==wanted
    for name,digest in read('current-source-pins.json').items():assert hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==digest,name
    for name,wanted in read('evidence-pins.json').items():assert pin((HERE/name).read_bytes())==wanted,name
    print(json.dumps(dict(result='passed-sealed-reference-investigation',commit=checkpoint['implementation_commit'],**result)))


if __name__=='__main__':main()
