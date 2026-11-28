"""Audit the protected native reference, symbol diagnosis and unresolved scope."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
from candidate_vectors import definitions,pixels

HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]


def pin(data):return dict(bytes=len(data),sha256=hashlib.sha256(data).hexdigest())
def read(name):return json.loads((HERE/name).read_text())


def inputs():
    import pefile
    baseline=read('baseline.json');previous=ROOT/baseline['previous_stage']
    checkpoint=json.loads((previous/'checkpoint.json').read_text())
    assert baseline['implementation_commit']==checkpoint['implementation_commit']=='09bdf4420ac498ec8e7fb93f8c68e70449fc2565'
    assert baseline['sources']==json.loads((previous/'current-source-pins.json').read_text())
    changed=[]
    for name,digest in baseline['sources'].items():
        if hashlib.sha256((ROOT/name).read_bytes()).hexdigest()!=digest:
            changed.append(name);assert hashlib.sha256((HERE/'before'/name).read_bytes()).hexdigest()==digest,name
    assert set(changed)=={'.gitignore','GOAL.md','analysis/full-driver/REIMPLEMENTATION-MATRIX.md',
        'test_print_jbig_original_windows.c','tools/build_print_jbig_reference_lab.py'}
    for name,wanted in checkpoint['manifests'].items():assert pin((previous/name).read_bytes())==wanted
    old=json.loads((previous/'evidence-pins.json').read_text())
    for name,wanted in old.items():assert pin((previous/name).read_bytes())==wanted,name
    native=read('windows-observation.json');media=read('native-01/media.json');build=read('probe-01/build-result.json')
    assert native['evidence_kind']=='manual-transcription-from-CUA-console-not-exported-guest-logs'
    assert native['cases']==native['End_and_unload_returned']==26
    assert native['byte_and_callback_matches']==10 and native['differences']==16
    assert native['emulated_hash_matches']==19 and native['native_decode_pixel_matches']==10
    assert native['native_decode_failures_or_wrong_pixels']==9 and native['native_streams_without_decode_evidence']==7
    assert native['detected_RBX_violations']==52 and native['protected_caller']
    for name in ('original_code_patched','Windows_installed','Windows_EULA_accepted','real_USB','scanner_START',
                 'spooler_job','original_paused_VM_modified','Pi_executed_this_stage','x86_executed'):
        assert native[name] is False,name
    assert native['own_prompt_closed'] and native['original_ISO_restored']
    assert native['original']==media['original'] and native['ISO_pin']==media['ISO_pin']
    assert media['protected_RBX_caller'] and not media['original_code_patched'] and not media['printer_API_calls_by_client']
    assert pin(Path(media['ISO']).read_bytes())==media['ISO_pin']
    for name,wanted in media['files'].items():assert pin((HERE/'native-01/media'/name).read_bytes())==wanted
    assert native['original']['sha256']=='1f0cdddc4665e6e47003e1135778cef7054ca2ed5942b07fbe0d69dca419d409'
    assert pin((ROOT/native['original']['path']).read_bytes())=={k:v for k,v in native['original'].items() if k!='path'}
    assert native['artifacts']==build['artifacts'] and build==read('probe-reproduced/build-result.json')
    for name,digest in build['sources'].items():
        source=ROOT/'tools'/name if name.endswith('.s') else ROOT/name if name.startswith('test_') else ROOT/'driver_reimplementation/native'/name
        assert hashlib.sha256(source.read_bytes()).hexdigest()==digest,name
        assert hashlib.sha256((HERE/'probe-01'/name).read_bytes()).hexdigest()==digest,name
    name='m1136_original_jbig_test.exe';data=(HERE/'probe-01'/name).read_bytes()
    assert pin(data)==dict(bytes=28672,sha256='d1a421c6a70e21fbb40de30314a75cb3ebbb093330fab54f036448e221113eff')
    assert data==(HERE/'probe-reproduced'/name).read_bytes() and pin(data)==build['artifacts'][name]
    pe=pefile.PE(data=data);assert pe.FILE_HEADER.Machine==0x8664 and pe.OPTIONAL_HEADER.DllCharacteristics&0x140==0x140
    pattern=bytes.fromhex('53 48 83 ec 20 48 89 c8 48 89 d1');offset=data.index(pattern)
    assert data.count(pattern)==1;caller=pe.get_rva_from_offset(offset)
    entries=[e for e in pe.DIRECTORY_ENTRY_EXCEPTION if e.struct.BeginAddress==caller];assert len(entries)==1
    unwind=pe.get_data(entries[0].struct.UnwindData,8);assert unwind[2]==2 and unwind[4:8]==bytes.fromhex('05 32 01 30')
    imports={d.dll.decode():[i.name.decode() for i in d.imports] for d in pe.DIRECTORY_ENTRY_IMPORT}
    assert set(imports)=={'KERNEL32.dll'} and set(imports['KERNEL32.dll'])=={'GetModuleFileNameW','LoadLibraryExW','GetProcAddress','FreeLibrary','ExitProcess','GetStdHandle','WriteFile','GetLastError','GetModuleHandleW','GetEnvironmentVariableW','HeapValidate'}
    assert not build['original_binary_included'] and not build['printer_API_calls']
    candidates=read('candidates-01/validation.json');original=read('original-01/validation.json')
    assert original==read('original-reproduced/validation.json')
    assert candidates['cases']==original['cases']==len(native['records'])==26
    assert candidates['result']=='passed-independent-candidate-decode'
    assert pin((HERE/'original-01/validation.json').read_bytes())==media['reference_pin']
    assert media['expected_hashes']==[r['SHA256'] for r in original['records']]
    unknown={5,9,14,16,18,20,25};passed={0,10,11,12,15,19,21,22,23,24};decoded_failed=[]
    for index,(c,o,n) in enumerate(zip(candidates['records'],original['records'],native['records'])):
        assert c['index']==o['index']==n['index']==index
        for key in ('width','height','stripe','options','tx','extended'):assert c[key]==o[key],(index,key)
        assert c['decoded'] and pin((HERE/'candidates-01'/f'case-{index:02d}.jbg').read_bytes())==dict(bytes=c['bytes'],sha256=c['SHA256'])
        assert pin((HERE/'original-01'/f'original-{index:02d}.jbg').read_bytes())==dict(bytes=o['bytes'],sha256=o['SHA256'])
        assert (HERE/'original-01'/f'original-{index:02d}.jbg').read_bytes()==(HERE/'original-reproduced'/f'original-{index:02d}.jbg').read_bytes()
        if index<22:assert (HERE/'candidates-01'/f'case-{index:02d}.jbg').read_bytes()==(previous/'candidates-r3'/f'case-{index:02d}.jbg').read_bytes()
        assert n['data_equal']==o['candidate_equal']==(index in passed)
        assert n['events_equal']==(index in passed or index==7) and n['exit']==(0 if index in passed else 2)
        assert n['RBX_violations']==2 and n['emulated_hash_equal']==(index not in unknown)
        assert len(o['calls'])==4 and o['returns']==[1,1,0]
        assert all(call['x64_stack'] and call['nonvolatile_XMM'] for call in o['calls'])
        assert [call['nonvolatile_GP_mismatches'] for call in o['calls']]==[{}, {'37':'0x0'}, {'37':'0x0'}, {}]
        if index not in unknown:
            assert n['SHA256']==o['SHA256'] and n['bytes']==o['bytes']
            assert n['native_stream_independent_pixels_equal']==o['decode']['pixels_equal']
            if not o['decode']['pixels_equal']:decoded_failed.append(index)
        else:assert n['SHA256'] is None and n['native_stream_independent_pixels_equal'] is None
    assert decoded_failed==[1,2,3,4,6,7,8,13,17]
    for i in (1,2,3,4):
        row=original['records'][i];assert row['first_context_difference']==2 and row['first_actual']==[0,1] and row['first_expected']==[2,1]
    for i in (6,7,8):assert original['records'][i]['first_context_difference'] is None
    definitions_=list(definitions())
    for new,old_index in ((22,6),(23,7),(24,8),(25,9)):
        assert definitions_[new]==definitions_[old_index]
        before=pixels(old_index,*definitions_[old_index][:2]);after=pixels(new,*definitions_[new][:2])
        assert before[0]&128 and after==bytes([before[0]&127])+before[1:]
    for i in (22,23,24):assert original['records'][i]['candidate_equal'] and original['records'][i]['decode']['pixels_equal']
    for i in (5,9,25):assert original['records'][i]['symbols']==original['records'][i]['expected_symbols']+72
    for i in (13,17):assert original['records'][i]['symbols']==original['records'][i]['expected_symbols']+40
    for i in (14,18):assert original['records'][i]['symbols']==original['records'][i]['expected_symbols']+72
    boundaries=read('boundaries-01/validation.json');assert not boundaries['original_code_patched'] and len(boundaries['records'])==12
    for row in boundaries['records']:
        index=row['index'];a,b=row['variants'];assert [a['fill'],b['fill']]==[205,0]
        assert a['SHA256']==original['records'][index]['SHA256']
        assert row['allocator_fill_changes_stream']==(index in unknown)==(a['SHA256']!=b['SHA256'])
        assert all(v['heap_read_before_write_count']>0 for v in (a,b))
        assert all((v['input_overread_count']>0)==(index in unknown) for v in (a,b))
    arith={r['index']:r['variants'][0]['first_arithmetic'][0] for r in boundaries['records']}
    assert arith[6]['PC']==arith[22]['PC']=='0x180097f20'
    assert arith[6]['index']==1 and arith[6]['interval_before']=='0x0' and arith[6]['entry']==arith[6]['sub_result']=='0x80000000'
    assert arith[22]['index']==0 and arith[22]['entry']=='0x5a1d0000' and arith[22]['sub_result']=='0xa5e30000'
    return dict(changed_existing=sorted(changed),baseline_sources=len(baseline['sources']),previous_evidence_files=len(old),
        WinPE_original_cases=26,observed_RBX_violations=52,protected_caller=True,full_stream_hash_matches=19,
        independent_native_pixel_matches=10,independent_native_decode_or_pixel_failures=9,native_decode_unproved=7,
        paired_first_pixel_cases=3,allocator_fill_sensitive_cases=7,independently_decoded_candidates=26,
        production_code_changed=False,Pi_run_this_stage=False,x86_native=False,early_exit_255_fully_isolated=False,
        full_GC=False,print_DDI=False,driver_complete=False,caller_RVA=caller,imports=imports)


def main():
    p=argparse.ArgumentParser(description=__doc__);g=p.add_mutually_exclusive_group()
    g.add_argument('--preflight',action='store_true');g.add_argument('--seal',action='store_true');a=p.parse_args();result=inputs()
    if a.preflight:print(json.dumps(dict(result='passed-context-investigation-inputs',**result)));return
    if a.seal:
        assert not (HERE/'checkpoint.json').exists()
        assert not subprocess.check_output(['git','status','--porcelain'],cwd=ROOT),'Commit first'
        (HERE/'audit-result.json').write_text(json.dumps(result,indent=2)+'\n')
        names=subprocess.check_output(['git','ls-files','-z'],cwd=ROOT).decode().split('\0')
        sources={n:hashlib.sha256((ROOT/n).read_bytes()).hexdigest() for n in sorted(names) if n}
        (HERE/'current-source-pins.json').write_text(json.dumps(sources,indent=2)+'\n')
        excluded={'checkpoint.json','current-source-pins.json','evidence-pins.json'}
        evidence={str(p.relative_to(HERE)):pin(p.read_bytes()) for p in sorted(HERE.rglob('*')) if p.is_file() and p.name not in excluded and '__pycache__' not in p.parts}
        (HERE/'evidence-pins.json').write_text(json.dumps(evidence,indent=2)+'\n')
        commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT).decode().strip()
        receipt=dict(implementation_commit=commit,sources=len(sources),evidence_files=len(evidence),
            manifests={n:pin((HERE/n).read_bytes()) for n in ('current-source-pins.json','evidence-pins.json')},**result)
        (HERE/'checkpoint.json').write_text(json.dumps(receipt,indent=2)+'\n')
    checkpoint=read('checkpoint.json')
    for name,wanted in checkpoint['manifests'].items():assert pin((HERE/name).read_bytes())==wanted
    for name,digest in read('current-source-pins.json').items():assert hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==digest,name
    for name,wanted in read('evidence-pins.json').items():assert pin((HERE/name).read_bytes())==wanted,name
    print(json.dumps(dict(result='passed-sealed-context-investigation',commit=checkpoint['implementation_commit'],**result)))


if __name__=='__main__':main()
