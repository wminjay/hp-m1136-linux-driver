"""Verify immutable stage evidence and preserve every whole-driver gate."""
from pathlib import Path
import hashlib,json,zipfile
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def pin(raw):return dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
def read(path):return json.loads(path.read_bytes())
def latest(pattern):
    paths=sorted(HERE.glob(pattern));assert paths,pattern;return paths[-1]
def main():
    assert not (HERE/'evidence-pins.json').exists(),'sealed evidence is immutable'
    base=read(HERE/'baseline.json');previous=read(HERE/'previous-source-pins.json');assert len(previous)==737
    changed={n:dict(before=h,after=pin((ROOT/n).read_bytes())['sha256']) for n,h in previous.items() if pin((ROOT/n).read_bytes())['sha256']!=h}
    assert len(changed)==11 and set(changed)<=set(base['planned_changes'])
    for n in changed:assert pin((HERE/'before'/n).read_bytes())['sha256']==previous[n],n
    new=base['new_sources'];assert len(new)==6 and not set(new)&set(previous)
    current={n:pin((ROOT/n).read_bytes())['sha256'] for n in sorted(set(previous)|set(new))};assert len(current)==743
    assert read(HERE/'current-source-pins.json')==current
    old=HERE.parent/'scan-crop';frozen=read(old/'evidence-pins.json');assert len(frozen)==2456
    for n,wanted in frozen.items():assert pin((old/n).read_bytes())==wanted,n
    reference=read(HERE/'reference.json');assert reference['result'].startswith('PASS-') and reference['actual_selected_lookup_crop_normalization_once_flag_and_Layout'] and reference['previous_mils_cases_rechecked_with_correct_cdecl_cleanup']==360
    for kind,count in (('selection',144),('layout',672)):
        rows=read(HERE/(kind+'-cases.json'));raw=(HERE/('original-'+kind+'-vectors.bin')).read_bytes();assert len(rows)==count and pin(raw)==reference[kind]
        for r in rows:assert pin(raw[r['offset']:r['offset']+r['bytes']])=={k:r[k] for k in ('bytes','sha256')}
    for r in read(HERE/'selection-cases.json'):
        first,second=r['first'],r['repeated'];assert first['region']==second['region'] and first['flag']==second['flag'] and first['crop_calls']==second['crop_calls']
    crop_reference=read(old/'reference.json')
    for rel,key in (('extracted/catalog/English/ScanDriver/M1130.ds','DS_sha256'),('extracted/support/Ltwvc15u.dll','wrapper_sha256'),('extracted/support/ltkrn15u.dll','kernel_sha256')):assert pin((ROOT/rel).read_bytes())['sha256']==crop_reference[key]
    log=(HERE/'host-tests.stderr').read_bytes();assert b'Ran 22 tests' in log and b'\nOK\n' in log and not (HERE/'host-tests.stdout').read_bytes()
    windows=read(HERE/'windows-checkpoint.json');assert windows['PE_files']==18 and len(windows['changed'])==4 and len(windows['unchanged'])==14
    for row in read(HERE/'windows-results.json'):
        folder=HERE/'windows'/(row['kind']+'-'+row['arch']);built=read(folder/'build-result.json')
        assert all(c['returncode']==0 for c in built['commands'])
        for n,wanted in built['sources'].items():
            path=ROOT/n
            if not path.is_file():path=ROOT/'driver_reimplementation/native'/n
            assert pin(path.read_bytes())['sha256']==wanted,n
        for n,wanted in row['artifacts'].items():assert pin((folder/n).read_bytes())=={k:wanted[k] for k in ('bytes','sha256')}
    pe_path=latest('PE-*/result.json');pe=read(pe_path);assert pe['result'].startswith('PASS-') and pe['calls']==74608 and len(pe['rows'])==4
    import sys
    sys.path.insert(0,str(ROOT));from test_twain_roi import request_corpus
    roi=HERE.parent/'twain-layout-roi';expected=(roi/'original-layout-vectors.bin').read_bytes()+(roi/'original-wire-vectors.bin').read_bytes()+request_corpus()[1]+(HERE/'original-layout-vectors.bin').read_bytes()
    for n,h in pe['source_pins'].items():assert pin((ROOT/n).read_bytes())['sha256']==h
    for row in pe['rows']:
        private=row['artifact']=='private';folder=pe_path.parent/row['arch'] if private else HERE/'windows'/('capture-'+row['arch'])
        name='roi_private.dll' if private else 'm1136_twain_capture_partial.ds';assert pin((folder/name).read_bytes())==row['PE']
        raw=(pe_path.parent/(row['arch']+'-'+row['artifact']+'-vectors.bin')).read_bytes();assert raw==expected and pin(raw)==row['vectors']
        assert (row['layout_cases'],row['wire_cases'],row['request_cases'],row['setter_cases'],row['selected_layout_cases'],row['selected_setter_clear_and_pointer_cases'],row['calls'])==(9360,2340,780,780,672,672,18652)
        assert row['full_width_pointers_stack_nonvolatile_integer_XMM_FP_and_buffer_guards'] and not row['OS_imports_executed']
    pi_path=latest('pi-*/result.json');pi=read(pi_path);ssh=read(pi_path.parent/'ssh-result.json')
    assert pi['result'].startswith('PASS-') and ssh['ssh_wait']==0 and not (pi_path.parent/'ssh.stderr').read_bytes()
    assert len(pi['commands'])==1003 and len(pi['artifacts'])==7 and all(c['wait']==0 and not c['stderr']['bytes'] for c in pi['commands'])
    assert (pi['UI_cases'],pi['new_crop_UI_cases'],pi['hidden_no_crop_cases'],pi['reference_cases'],pi['old_UI_readout_snapshots'],pi['old_UI_reference_images'])==(970,64,8,824,19712,240)
    assert (pi['pixel_cases_per_optimization'],pi['mils_cases_per_optimization'],pi['receiver_cases_per_optimization'])==(2240,360,1750)
    assert pi['selected_layout_cases_per_optimization']==672
    for n,h in pi['source_pins'].items():
        assert pin((pi_path.parent/'sources'/n).read_bytes())['sha256']==h
        if n.startswith(('driver_reimplementation/','test_')):assert pin((ROOT/n).read_bytes())['sha256']==h
    for n,wanted in pi['artifacts'].items():assert pin((pi_path.parent/'binaries'/n).read_bytes())==wanted
    delivery=read(HERE/'source-rebuild-result.json');assert delivery['result'].startswith('PASS-') and delivery['files']==290 and delivery['isolated_tests']==124
    assert len(delivery['builds'])==16 and sum(len(r['artifacts']) for r in delivery['builds'])==18 and all(r['PE_byte_identical'] for r in delivery['builds'])
    log=(HERE/'source-tests.stderr').read_bytes();assert b'Ran 124 tests' in log and b'\nOK\n' in log
    archive=ROOT/delivery['path'];assert pin(archive.read_bytes())==delivery['archive']
    with zipfile.ZipFile(archive) as z:
        pins=read(HERE/'source-only-rebuild/SOURCE-PINS.json');assert len(z.namelist())==290 and len(pins)==289
        for n,wanted in pins.items():
            assert pin(z.read(n))==wanted and pin((HERE/'source-only-rebuild'/n).read_bytes())==wanted
            if n not in ('COPYING','BUILD.md','README.md'):assert pin((ROOT/n).read_bytes())==wanted
    report=(HERE/'REPORT.md').read_text();assert '整个驱动仍未完成' in report and read(HERE/'remaining-gates.json')['driver_complete'] is False
    import sys
    sys.path.insert(0,str(ROOT));from test_capture_win32 import CASES,UI_CASES
    assert (len(CASES),len(UI_CASES))==(2443,970)
    for n in sorted(set(changed)|set(new)):
        path=HERE/'tested-revision'/n;path.parent.mkdir(parents=True,exist_ok=True)
        with path.open('xb') as f:f.write((ROOT/n).read_bytes())
    result=dict(result='PASS-selected-region-ownership-and-receiver-publication-NOT-full-driver',previous_goal_turn_classification='progress',current_goal_turn_classification='progress',current_sources=743,changed_sources=changed,new_sources=new,previous_evidence_preserved=2456,original_selection_cases=144,original_selected_Layout_cases=672,previous_mils_cases_rechecked_with_correct_cdecl_cleanup=360,host_methods=22,bound_cases_per_build=2443,UI_cases=970,enhanced_crop_UI_metadata_cases=64,source_archive=dict(path=delivery['path'],**delivery['archive'],entries=290,isolated_methods=124,byte_identical_PE_rebuilds=18),PE=dict(path=str(pe_path.relative_to(HERE)),calls=74608),Windows_cross_builds=16,Windows_PE_files=18,changed_PE_files=4,unchanged_PE_files=14,Pi=dict(path=str(pi_path.relative_to(HERE)),directory=pi['directory'],commands=1003,ELFs=7,UI_cases=970,enhanced_crop_UI_metadata_cases=64,hidden_no_crop_cases=8,reference_cases=824,selected_Layout_cases_per_optimization=672,old_UI_readout_snapshots=19712,old_UI_reference_images=240,ssh_wait=0,seconds=ssh['seconds']),selected_and_global_regions_separated=True,worker_normalized_receiver_mils_published=True,selected_Layout_Size_mouse_and_request_consumers_connected=True,full_image_retains_original_normalized_extent=True,window_close_restores_global_region=True,full_original_multi_image_and_bitmap_lifecycle_complete=False,original_ignored_crop_failure_normalization_connected=False,full_original_Size_UI_complete=False,full_original_UI_complete=False,original_SDK_ABI_verified=False,full_dynamic_device_feeder_and_negative_endpoint_policy_verified=False,native_GDI_pixels_verified=False,Windows_execution=False,USB_opened=False,scanner_START=False,VM_mutations=False,driver_complete=False)
    files=sorted(p for p in HERE.rglob('*') if p.is_file() and '__pycache__' not in p.parts and p.name not in ('evidence-pins.json','checkpoint.json'));result['evidence_files']=len(files)+1
    (HERE/'checkpoint.json').write_text(json.dumps(result,indent=2)+'\n');files.append(HERE/'checkpoint.json');evidence={str(p.relative_to(HERE)):pin(p.read_bytes()) for p in files}
    (HERE/'evidence-pins.json').write_text(json.dumps(evidence,indent=2)+'\n');assert all(pin((HERE/n).read_bytes())==wanted for n,wanted in evidence.items())
    print(json.dumps({k:v for k,v in result.items() if k not in ('changed_sources','new_sources')},indent=2))
if __name__=='__main__':main()
