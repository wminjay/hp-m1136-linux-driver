"""Verify the current revision and preserve the full-driver completion gates."""
from pathlib import Path
import hashlib,json,zipfile
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def pin(raw):return dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
def read(p):return json.loads(p.read_bytes())
def latest(pattern):
    paths=sorted(HERE.glob(pattern));assert paths,pattern;return paths[-1]
def main():
    assert not (HERE/'evidence-pins.json').exists(),'sealed evidence is immutable'
    baseline=read(HERE/'baseline.json');previous=read(HERE/'previous-source-pins.json');assert len(previous)==743
    changed={n:dict(before=v,after=pin((ROOT/n).read_bytes())['sha256']) for n,v in previous.items() if pin((ROOT/n).read_bytes())['sha256']!=v}
    assert len(changed)==7 and set(changed)<=set(baseline['planned_changes'])
    for n in changed:assert pin((HERE/'before'/n).read_bytes())['sha256']==previous[n]
    new=baseline['new_sources'];assert len(new)==6 and not set(new)&set(previous)
    current={n:pin((ROOT/n).read_bytes())['sha256'] for n in sorted(set(previous)|set(new))};assert len(current)==749 and read(HERE/'current-source-pins.json')==current
    old=HERE.parent/'selected-image-region';frozen=read(old/'evidence-pins.json');assert len(frozen)==2348
    for n,v in frozen.items():assert pin((old/n).read_bytes())==v,n
    reference=read(HERE/'reference.json');assert reference['result'].startswith('PASS-') and reference['cases']==3070
    rows=read(HERE/'cases.json');gold=(HERE/'original-vectors.bin').read_bytes();assert len(rows)==3070 and pin(gold)==reference['vectors']
    for r in rows:assert pin(gold[r['offset']:r['offset']+r['bytes']])=={k:r[k] for k in ('bytes','sha256')}
    assert reference['original_insert_fast_path_and_range_erase_calls']=={'0x1001dfd0':157,'0x10020ab0':995}
    assert reference['original_New_Scan_entry_flush_prefix_executed'] and pin((ROOT/'extracted/catalog/English/ScanDriver/M1130.ds').read_bytes())['sha256']==reference['DS_sha256']
    pending=read(HERE/'pending-GET-observation.json');assert pending['result'].startswith('PASS-') and pending['cases']==144 and pending['EOJ_bytes_preserved_in_every_case'] and not pending['native_pending_behavior_changed']
    log=(HERE/'final-host.stderr').read_bytes();assert b'Ran 14 tests' in log and b'\nOK\n' in log and not (HERE/'final-host.stdout').read_bytes()
    windows=read(HERE/'windows-checkpoint.json');assert windows['PE_files']==18 and len(windows['changed'])==2 and len(windows['unchanged'])==16
    for row in read(HERE/'windows-results.json'):
        folder=HERE/'windows'/(row['kind']+'-'+row['arch']);built=read(folder/'build-result.json');assert all(c['returncode']==0 for c in built['commands'])
        for n,v in built['sources'].items():
            p=ROOT/n
            if not p.is_file():p=ROOT/'driver_reimplementation/native'/n
            assert pin(p.read_bytes())['sha256']==v,n
        for n,v in row['artifacts'].items():assert pin((folder/n).read_bytes())=={k:v[k] for k in ('bytes','sha256')}
    pe_path=latest('PE-*/result.json');pe=read(pe_path);assert pe['result'].startswith('PASS-') and pe['calls']==12320 and len(pe['rows'])==4
    for n,v in pe['source_pins'].items():assert pin((ROOT/n).read_bytes())['sha256']==v
    for row in pe['rows']:
        folder=pe_path.parent/row['arch'] if row['artifact']=='private' else HERE/'windows'/('capture-'+row['arch']);name='image_list_private.dll' if row['artifact']=='private' else 'm1136_twain_capture_partial.ds'
        assert pin((folder/name).read_bytes())==row['PE'];raw=(pe_path.parent/(row['arch']+'-'+row['artifact']+'-vectors.bin')).read_bytes();assert raw==gold and pin(raw)==row['vectors']
        assert row['cases']==3070 and row['calls']==3080 and row['disposal_callback_failures_quarantined'] and row['full_width_list_storage_token_callback_context_and_output_pointers'] and row['stack_nonvolatile_integer_XMM_FP_and_buffer_guards'] and not row['OS_imports_executed']
    pi_path=latest('pi-*/result.json');pi=read(pi_path);ssh=read(pi_path.parent/'ssh-result.json');assert pi['result'].startswith('PASS-') and ssh['ssh_wait']==0 and not (pi_path.parent/'ssh.stderr').read_bytes()
    assert len(pi['commands'])==1013 and len(pi['artifacts'])==9 and all(c['wait']==0 and not c['stderr']['bytes'] for c in pi['commands'])
    assert (pi['image_list_steps_per_optimization'],pi['UI_cases'],pi['reference_cases'],pi['hidden_no_crop_cases'])==(3070,974,824,8)
    assert (pi['selected_layout_cases_per_optimization'],pi['pixel_cases_per_optimization'],pi['mils_cases_per_optimization'],pi['receiver_cases_per_optimization'])==(672,2240,360,1750)
    for n,v in pi['source_pins'].items():
        assert pin((pi_path.parent/'sources'/n).read_bytes())['sha256']==v
        if n.startswith(('driver_reimplementation/','test_')):assert pin((ROOT/n).read_bytes())['sha256']==v
    for n,v in pi['artifacts'].items():assert pin((pi_path.parent/'binaries'/n).read_bytes())==v
    correction=read(HERE/'revision-correction.json');name='driver_reimplementation/native/scan_image_list.c';assert correction['current_sha256']==current[name] and pin((HERE/'retirement-before.c').read_bytes())['sha256']==correction['previous_sha256']
    assert (HERE/'superseded-before-retirement/relocation.json').is_file()
    delivery=read(HERE/'source-rebuild-result.json');assert delivery['files']==296 and delivery['isolated_tests']==126 and delivery['result'].startswith('PASS-')
    assert len(delivery['builds'])==16 and sum(len(r['artifacts']) for r in delivery['builds'])==18 and all(r['PE_byte_identical'] for r in delivery['builds'])
    log=(HERE/'source-tests.stderr').read_bytes();assert b'Ran 126 tests' in log and b'\nOK\n' in log
    archive=ROOT/delivery['path'];assert pin(archive.read_bytes())==delivery['archive']
    with zipfile.ZipFile(archive) as z:
        pins=read(HERE/'source-only-rebuild/SOURCE-PINS.json');assert len(z.namelist())==296 and len(pins)==295
        for n,v in pins.items():
            assert pin(z.read(n))==v and pin((HERE/'source-only-rebuild'/n).read_bytes())==v
            if n not in ('COPYING','BUILD.md','README.md'):assert pin((ROOT/n).read_bytes())==v
    assert read(HERE/'remaining-gates.json')['driver_complete'] is False and '整个驱动仍未完成' in (HERE/'REPORT.md').read_text()
    import sys
    sys.path.insert(0,str(ROOT));from test_capture_win32 import CASES,UI_CASES
    assert (len(CASES),len(UI_CASES))==(2447,974)
    for n in sorted(set(changed)|set(new)):
        p=HERE/'tested-revision'/n;p.parent.mkdir(parents=True,exist_ok=True)
        with p.open('xb') as f:f.write((ROOT/n).read_bytes())
    result=dict(result='PASS-image-list-component-and-flatbed-preview-ownership-NOT-full-driver',previous_goal_turn_classification='progress',current_goal_turn_classification='progress',current_sources=749,changed_sources=changed,new_sources=new,previous_evidence_preserved=2348,original_list_steps=3070,host_methods=14,bound_cases_per_build=2447,UI_cases=974,new_list_UI_cases=4,source_archive=dict(path=delivery['path'],**delivery['archive'],entries=296,isolated_methods=126,byte_identical_PE_rebuilds=18),PE=dict(path=str(pe_path.relative_to(HERE)),calls=12320),Windows_cross_builds=16,Windows_PE_files=18,changed_PE_files=2,unchanged_PE_files=16,Pi=dict(path=str(pi_path.relative_to(HERE)),directory=pi['directory'],commands=1013,ELFs=9,UI_cases=974,new_list_UI_cases=4,reference_cases=824,image_list_steps_per_optimization=3070,ssh_wait=0,seconds=ssh['seconds']),scanned_list_active_entries_and_current_contract_implemented=True,current_flatbed_preview_ownership_connected=True,New_Scan_flush_prefix_verified=True,disposal_failure_quarantined_without_retries=True,successful_disposal_does_not_reload_retired_pointer=True,initial_qualification_superseded=True,full_original_multi_image_reception_UI_edits_and_transfer_connected=False,full_original_allocator_object_lifecycle_and_SDK_ABI_verified=False,native_GDI_pixels_verified=False,Windows_execution=False,USB_opened=False,scanner_START=False,VM_mutations=False,driver_complete=False)
    files=sorted(p for p in HERE.rglob('*') if p.is_file() and '__pycache__' not in p.parts and p.name not in ('evidence-pins.json','checkpoint.json'));result['evidence_files']=len(files)+1
    (HERE/'checkpoint.json').write_text(json.dumps(result,indent=2)+'\n');files.append(HERE/'checkpoint.json');evidence={str(p.relative_to(HERE)):pin(p.read_bytes()) for p in files};(HERE/'evidence-pins.json').write_text(json.dumps(evidence,indent=2)+'\n');assert all(pin((HERE/n).read_bytes())==v for n,v in evidence.items())
    print(json.dumps({k:v for k,v in result.items() if k not in ('changed_sources','new_sources')},indent=2))
if __name__=='__main__':main()
