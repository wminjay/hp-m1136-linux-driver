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
    base=read(HERE/'baseline.json');previous=read(HERE/'previous-source-pins.json');assert len(previous)==725
    changed={n:dict(before=h,after=pin((ROOT/n).read_bytes())['sha256']) for n,h in previous.items() if pin((ROOT/n).read_bytes())['sha256']!=h}
    assert len(changed)==10 and set(changed)<=set(base['planned_changes'])
    for n in changed:assert pin((HERE/'before'/n).read_bytes())['sha256']==previous[n],n
    new=base['new_sources'];assert len(new)==12 and not set(new)&set(previous)
    current={n:pin((ROOT/n).read_bytes())['sha256'] for n in sorted(set(previous)|set(new))};assert len(current)==737
    assert read(HERE/'current-source-pins.json')==current
    old=HERE.parent/'twain-layout-roi';frozen=read(old/'evidence-pins.json');assert len(frozen)==2374
    for n,wanted in frozen.items():assert pin((old/n).read_bytes())==wanted,n
    reference=read(HERE/'reference.json');assert reference['result'].startswith('PASS-') and reference['original_row_address_copy_loop_and_packed_bit_shift_executed']
    for kind,count in (('pixel',2240),('mils',360),('receiver',1750)):
        rows=read(HERE/(kind+'-cases.json'));raw=(HERE/('original-'+kind+'-vectors.bin')).read_bytes();assert len(rows)==count and pin(raw)==reference[kind]
        for r in rows:assert pin(raw[r['offset']:r['offset']+r['bytes']])=={k:r[k] for k in ('bytes','sha256')}
    events=reference['instruction_events'];assert (events['actual-CopyBitmapRect'],events['actual-GetRowCol'],events['actual-PutRowCol'],events['actual-packed-bit-shift'])==(1255,17855,17855,2238)
    for rel,key in (('extracted/catalog/English/ScanDriver/M1130.ds','DS_sha256'),('extracted/support/Ltwvc15u.dll','wrapper_sha256'),('extracted/support/ltkrn15u.dll','kernel_sha256')):assert pin((ROOT/rel).read_bytes())['sha256']==reference[key]
    ui=read(HERE/'UI-reference.json');rows=read(HERE/'UI-cases.json');raw=(HERE/'original-UI-vectors.bin').read_bytes();assert ui['cases']==len(rows)==64 and pin(raw)==ui['vectors']
    for r in rows:assert pin(raw[r['offset']:r['offset']+r['bytes']])=={k:r[k] for k in ('bytes','sha256')}
    fit=read(HERE/'fit-failure-reference.json');branch=read(HERE/'transfer-branch-reference.json')
    assert fit['result'].startswith('PASS-') and fit['cases']==4 and all(r['original_resample_result']==-11 and r['source_bitmap_retained'] for r in fit['rows'])
    assert branch['result'].startswith('PASS-') and branch['cases']==4
    assert [[e['call'] for e in r['events']] for r in branch['rows']]==[[],['Apply'],[],['CropImage','Apply']]
    log=(HERE/'host-tests.stderr').read_bytes();assert b'Ran 19 tests' in log and b'\nOK\n' in log and not (HERE/'host-tests.stdout').read_bytes()
    windows=read(HERE/'windows-checkpoint.json');assert windows['PE_files']==18 and len(windows['changed'])==4 and len(windows['unchanged'])==14
    for row in read(HERE/'windows-results.json'):
        folder=HERE/'windows'/(row['kind']+'-'+row['arch']);built=read(folder/'build-result.json')
        assert all(c['returncode']==0 for c in built['commands'])
        for n,wanted in built['sources'].items():
            path=ROOT/n
            if not path.is_file():path=ROOT/'driver_reimplementation/native'/n
            assert pin(path.read_bytes())['sha256']==wanted,n
        for n,wanted in row['artifacts'].items():assert pin((folder/n).read_bytes())=={k:wanted[k] for k in ('bytes','sha256')}
    pe_path=latest('PE-*/result.json');pe=read(pe_path);assert pe['result'].startswith('PASS-') and pe['calls']==33410 and len(pe['rows'])==4
    expected=b''.join((HERE/('original-'+kind+'-vectors.bin')).read_bytes() for kind in ('pixel','mils','receiver'))
    for n,h in pe['source_pins'].items():assert pin((ROOT/n).read_bytes())['sha256']==h
    for row in pe['rows']:
        private=row['artifact']=='private';folder=pe_path.parent/row['arch'] if private else HERE/'windows'/('capture-'+row['arch'])
        name='crop_private.dll' if private else 'm1136_twain_capture_partial.ds';assert pin((folder/name).read_bytes())==row['PE']
        raw=(pe_path.parent/(row['arch']+'-'+row['artifact']+'-vectors.bin')).read_bytes();assert raw==expected and pin(raw)==row['vectors']
        assert (row['pixel_cases'],row['mils_cases'],row['receiver_cases'],row['accepted_copy_cases'],row['in_place_cases'],row['fallback_prepare_cases'],row['calls'])==(2240,360,1750,1117,1117,8,8353 if private else 8352)
        assert row['full_width_pointer_lease_metadata_stack_integer_XMM_FP_control_and_buffer_guards'] and not row['OS_imports_executed']
    pi_path=latest('pi-*/result.json');pi=read(pi_path);ssh=read(pi_path.parent/'ssh-result.json')
    assert pi['result'].startswith('PASS-') and ssh['ssh_wait']==0 and not (pi_path.parent/'ssh.stderr').read_bytes()
    assert len(pi['commands'])==997 and len(pi['artifacts'])==5 and all(c['wait']==0 and not c['stderr']['bytes'] for c in pi['commands'])
    assert (pi['UI_cases'],pi['new_crop_UI_cases'],pi['hidden_no_crop_cases'],pi['reference_cases'],pi['old_UI_readout_snapshots'],pi['old_UI_reference_images'])==(970,64,8,824,19712,240)
    assert (pi['pixel_cases_per_optimization'],pi['mils_cases_per_optimization'],pi['receiver_cases_per_optimization'])==(2240,360,1750)
    for n,h in pi['source_pins'].items():
        assert pin((pi_path.parent/'sources'/n).read_bytes())['sha256']==h
        if n.startswith(('driver_reimplementation/','test_')):assert pin((ROOT/n).read_bytes())['sha256']==h
    for n,wanted in pi['artifacts'].items():assert pin((pi_path.parent/'binaries'/n).read_bytes())==wanted
    delivery=read(HERE/'source-rebuild-result.json');assert delivery['result'].startswith('PASS-') and delivery['files']==284 and delivery['isolated_tests']==122
    assert len(delivery['builds'])==16 and sum(len(r['artifacts']) for r in delivery['builds'])==18 and all(r['PE_byte_identical'] for r in delivery['builds'])
    log=(HERE/'source-tests.stderr').read_bytes();assert b'Ran 122 tests' in log and b'\nOK\n' in log
    archive=ROOT/delivery['path'];assert pin(archive.read_bytes())==delivery['archive']
    with zipfile.ZipFile(archive) as z:
        pins=read(HERE/'source-only-rebuild/SOURCE-PINS.json');assert len(z.namelist())==284 and len(pins)==283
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
    result=dict(result='PASS-crop-pixels-receiver-preview-and-retained-fit-NOT-full-driver',previous_goal_turn_classification='progress',current_goal_turn_classification='progress',current_sources=737,changed_sources=changed,new_sources=new,previous_evidence_preserved=2374,original_pixel_cases=2240,original_mils_cases=360,original_receiver_cases=1750,original_zero_fit_failure_cases=4,original_final_apply_branch_cases=4,new_UI_reference_cases=64,new_hidden_no_crop_transfer_cases=8,host_methods=19,bound_cases_per_build=2443,UI_cases=970,source_archive=dict(path=delivery['path'],**delivery['archive'],entries=284,isolated_methods=122,byte_identical_PE_rebuilds=18),PE=dict(path=str(pe_path.relative_to(HERE)),calls=33410),Windows_cross_builds=16,Windows_PE_files=18,changed_PE_files=4,unchanged_PE_files=14,Pi=dict(path=str(pi_path.relative_to(HERE)),directory=pi['directory'],commands=997,ELFs=5,UI_cases=970,new_crop_UI_cases=64,hidden_no_crop_cases=8,reference_cases=824,old_UI_readout_snapshots=19712,old_UI_reference_images=240,ssh_wait=0,seconds=ssh['seconds']),original_crop_pixel_copy_executed=True,crop_pixel_component_implemented=True,receiver_geometry_component_implemented=True,current_preview_crop_connected=True,original_zero_fit_failure_retained_master_connected=True,hidden_flatbed_final_transfer_skips_crop=True,full_original_selected_image_coordinate_and_bitmap_lifecycle_complete=False,full_original_Size_UI_complete=False,full_original_UI_complete=False,original_SDK_ABI_verified=False,full_dynamic_device_feeder_and_negative_endpoint_policy_verified=False,native_GDI_pixels_verified=False,Windows_execution=False,USB_opened=False,scanner_START=False,VM_mutations=False,driver_complete=False)
    files=sorted(p for p in HERE.rglob('*') if p.is_file() and '__pycache__' not in p.parts and p.name not in ('evidence-pins.json','checkpoint.json'));result['evidence_files']=len(files)+1
    (HERE/'checkpoint.json').write_text(json.dumps(result,indent=2)+'\n');files.append(HERE/'checkpoint.json');evidence={str(p.relative_to(HERE)):pin(p.read_bytes()) for p in files}
    (HERE/'evidence-pins.json').write_text(json.dumps(evidence,indent=2)+'\n');assert all(pin((HERE/n).read_bytes())==wanted for n,wanted in evidence.items())
    print(json.dumps({k:v for k,v in result.items() if k not in ('changed_sources','new_sources')},indent=2))
if __name__=='__main__':main()
