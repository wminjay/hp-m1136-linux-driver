"""Seal connected Size fields; preserve all original/native/device open gates."""
from pathlib import Path
import hashlib,json,struct,zipfile
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def pin(raw):return dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
def read(p):return json.loads(p.read_bytes())
def latest(pattern):
    paths=sorted(HERE.glob(pattern));assert paths,pattern;return paths[-1]
def main():
    assert not (HERE/'evidence-pins.json').exists(),'sealed evidence is immutable'
    base=read(HERE/'baseline.json');previous=read(HERE/'previous-source-pins.json');assert len(previous)==704
    changed={n:dict(before=h,after=pin((ROOT/n).read_bytes())['sha256']) for n,h in previous.items() if pin((ROOT/n).read_bytes())['sha256']!=h}
    assert len(changed)==12 and set(changed)<=set(base['planned_changes'])
    for n in changed:assert pin((HERE/'before'/n).read_bytes())['sha256']==previous[n],n
    new=base['new_sources'];assert len(new)==14 and not set(new)&set(previous)
    current={n:pin((ROOT/n).read_bytes())['sha256'] for n in sorted(set(previous)|set(new))};assert len(current)==718
    old=HERE.parent/'twain-size-parser';frozen=read(old/'evidence-pins.json');assert len(frozen)==490
    for n,wanted in frozen.items():assert pin((old/n).read_bytes())==wanted,n
    hostpath=latest('host-*/result.json');host=read(hostpath);pipath=latest('pi-*/result.json');pi=read(pipath);pepath=latest('PE-*/result.json');pe=read(pepath);delivery=read(HERE/'source-rebuild-result.json');windows=read(HERE/'windows-checkpoint.json');supp=read(HERE/'ratio-window-result.json')
    assert all(r['result'].startswith('PASS-') for r in (host,pi,pe,delivery,windows,supp))
    for n,wanted in host['source_pins'].items():
        assert pin((ROOT/n).read_bytes())==wanted,n
        assert pin((hostpath.parent/'sources'/n).read_bytes())==wanted,n
    assert host['host_methods']==21 and host['bound_cases_per_optimization']==2364 and host['UI_cases']==899
    for arch,wanted in host['artifacts'].items():assert pin((hostpath.parent/arch/'dimensions_private.dll').read_bytes())=={k:wanted[k] for k in ('bytes','sha256')}
    assert supp['methods']==2 and b'Ran 2 tests' in (HERE/'ratio-window.stderr').read_bytes() and b'\nOK\n' in (HERE/'ratio-window.stderr').read_bytes()
    for n,wanted in supp['source_pins'].items():assert pin((ROOT/n).read_bytes())==wanted,n
    assert windows['PE_files']==18 and len(windows['changed'])==2 and len(windows['unchanged'])==16
    for row in read(HERE/'windows-results.json'):
        folder=HERE/'windows'/(row['kind']+'-'+row['arch']);built=read(folder/'build-result.json')
        for n,wanted in built['sources'].items():assert pin(((ROOT/n) if n.startswith('test_') else ROOT/'driver_reimplementation/native'/n).read_bytes())['sha256']==wanted,n
        for n,wanted in row['artifacts'].items():assert pin((folder/n).read_bytes())=={k:wanted[k] for k in ('bytes','sha256')},n
    reference=read(HERE/'reference.json');gold={}
    for kind,count,key in [('edit',22624,'edit_vectors'),('tracker',2300,'tracker_vectors'),('ratio',336,'ratio_vectors'),('UI',512,'vectors')]:
        rows=read(HERE/(kind+'-cases.json'));raw=(HERE/('original-'+kind+'-vectors.bin')).read_bytes();metadata=read(HERE/'UI-reference.json') if kind=='UI' else reference;assert len(rows)==count and pin(raw)==metadata[key]
        for r in rows:assert pin(raw[r['offset']:r['offset']+r['bytes']])=={k:r[k] for k in ('bytes','sha256')}
        gold[kind]=raw
    assert read(HERE/'UI-reference.json')['physical_TW_FIX32']==[0x80010008,0xb0a4000b]
    numbers=read(old/'number-cases.json');numbergold=(old/'original-number-vectors.bin').read_bytes();dims=read(HERE.parent/'twain-size-edit/dimension-cases.json');dimgold=(HERE.parent/'twain-size-edit/original-dimension-vectors.bin').read_bytes()
    assert pe['calls']==172476 and len(pe['rows'])==4
    accepted=sum(bool(struct.unpack_from('<I',gold['edit'],80*i+48)[0]) for i in range(22624))
    for row in pe['rows']:
        fixture=row['artifact']=='math';folder=hostpath.parent/row['arch'] if fixture else HERE/'windows'/('capture-'+row['arch']);name='dimensions_private.dll' if fixture else 'm1136_twain_capture_partial.ds';assert pin((folder/name).read_bytes())==row['PE']
        numeric=b''.join(numbergold[r['offset']:r['offset']+8] for r in numbers if fixture or not r['callback_calls']);sample=b''.join(dimgold[r['offset']:r['offset']+r['bytes']] for r in dims[::257]);expected=gold['edit']+gold['tracker']+gold['ratio']+numeric+sample
        raw=(pepath.parent/(row['arch']+'-'+row['artifact']+'-vectors.bin')).read_bytes();assert raw==expected and pin(raw)==row['vectors'];assert row['accepted_tracker_calls']==accepted and row['numeric_text_cases']==(9202 if fixture else 9156)
    for n,wanted in pi['source_pins'].items():
        assert pin((pipath.parent/'sources'/n).read_bytes())['sha256']==wanted,n
        if n.startswith(('driver_reimplementation/','test_')):assert pin((ROOT/n).read_bytes())['sha256']==wanted,n
    ssh=read(pipath.parent/'ssh-result.json');assert ssh['ssh_wait']==0 and not (pipath.parent/'ssh.stderr').read_bytes()
    assert len(pi['commands'])==930 and len(pi['artifacts'])==9 and all(r['wait']==0 and not r['stderr']['bytes'] for r in pi['commands'])
    assert pi['UI_cases']==899 and pi['Size_UI_reference_cases']==512 and pi['Size_UI_special_cases']==15 and pi['reference_cases']==760 and pi['UI_reference_images']==240 and pi['UI_readout_snapshots']==19712
    assert pi['focus_commit_cases_per_optimization']==22624 and pi['tracker_cases_per_optimization']==2300 and pi['ratio_cases_per_optimization']==336 and pi['number_cases_per_optimization']==9202
    for n,wanted in pi['artifacts'].items():assert pin((pipath.parent/'binaries'/n).read_bytes())==wanted,n
    assert delivery['files']==265 and delivery['isolated_tests']==117 and sum(len(r['artifacts']) for r in delivery['builds'])==18 and all(r['PE_byte_identical'] for r in delivery['builds'])
    archive=ROOT/delivery['path'];assert pin(archive.read_bytes())==delivery['archive']
    with zipfile.ZipFile(archive) as z:
        pins=read(HERE/'source-only-rebuild/SOURCE-PINS.json');assert len(z.namelist())==265
        for n,wanted in pins.items():
            assert pin(z.read(n))==wanted,n
            if n not in ('COPYING','BUILD.md','README.md'):assert pin((ROOT/n).read_bytes())==wanted,n
    assert b'Ran 117 tests' in (HERE/'source-tests.stderr').read_bytes() and b'\nOK\n' in (HERE/'source-tests.stderr').read_bytes()
    assert read(HERE/'UI-fixture-corrections.json')['initial_128_pixel_case_failures_resolved']
    (HERE/'current-source-pins.json').write_text(json.dumps(current,indent=2)+'\n')
    for n in sorted(set(changed)|set(new)):
        p=HERE/'tested-revision'/n;p.parent.mkdir(parents=True,exist_ok=True)
        with p.open('xb') as f:f.write((ROOT/n).read_bytes())
    result=dict(result='PASS-connected-Size-WH-parser-tracker-and-ratio-progress-NOT-full-driver',current_sources=len(current),changed_sources=changed,new_sources=new,previous_evidence_preserved=len(frozen),original_focus_cases=22624,original_tracker_cases=2300,original_ratio_cases=336,original_new_UI_reference_cases=512,host=dict(path=str(hostpath.relative_to(HERE)),methods=21,supplemental_ratio_methods=2,bound_cases_per_optimization=2364,UI_cases=899),PE=dict(path=str(pepath.relative_to(HERE)),calls=172476),Windows_cross_builds=16,Windows_PE_files=18,changed_PE_files=2,unchanged_PE_files=16,Pi=dict(path=str(pipath.relative_to(HERE)),directory=pi['directory'],commands=930,ELFs=9,UI_cases=899,Size_UI_reference_cases=512,Size_UI_special_cases=15,reference_cases=760,UI_readout_snapshots=19712,UI_reference_images=240,ssh_wait=0,seconds=ssh['seconds']),source_archive=dict(path=delivery['path'],**delivery['archive'],entries=265,isolated_methods=117,byte_identical_PE_rebuilds=18),Selection_WH_editing_connected=True,original_default_constraint_checked=True,default_C_numeric_parser_connected=True,Unicode_native_callback_connected=True,native_Windows_Unicode_classification_verified=False,numeric_tracker_resize_connected=True,retained_scaled_mils_ratio_lifecycle_connected=True,selected_bitmap_and_no_preview_bounds_connected=True,raw_signed_tolerance_result_preserved=True,Source_keeps_last_valid_bed_ROI_outside_adapter_domain=True,acquisition_overrun_crop_and_source_layout_policy_verified=False,full_original_Size_UI_complete=False,full_original_UI_complete=False,original_SDK_ABI_verified=False,native_GDI_pixels_verified=False,Windows_execution=False,USB_opened=False,VM_mutations=False,driver_complete=False)
    files=sorted(p for p in HERE.rglob('*') if p.is_file() and '__pycache__' not in p.parts and p.name not in ('evidence-pins.json','checkpoint.json'));result['evidence_files']=len(files)+1
    (HERE/'checkpoint.json').write_text(json.dumps(result,indent=2)+'\n');files.append(HERE/'checkpoint.json');evidence={str(p.relative_to(HERE)):pin(p.read_bytes()) for p in files};(HERE/'evidence-pins.json').write_text(json.dumps(evidence,indent=2)+'\n');assert all(pin((HERE/n).read_bytes())==wanted for n,wanted in evidence.items())
    print(json.dumps({k:v for k,v in result.items() if k not in ('changed_sources','new_sources')},indent=2))
if __name__=='__main__':main()
