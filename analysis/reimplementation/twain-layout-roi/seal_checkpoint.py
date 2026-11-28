"""Seal raw ROI integration evidence; keep the complete driver objective open."""
from pathlib import Path
import hashlib,json,struct,zipfile
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def pin(raw):return dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
def read(path):return json.loads(path.read_bytes())
def latest(pattern):
    paths=sorted(HERE.glob(pattern));assert paths,pattern;return paths[-1]
def main():
    assert not (HERE/'evidence-pins.json').exists(),'sealed evidence is immutable'
    base=read(HERE/'baseline.json');previous=read(HERE/'previous-source-pins.json');assert len(previous)==718
    changed={n:dict(before=h,after=pin((ROOT/n).read_bytes())['sha256']) for n,h in previous.items() if pin((ROOT/n).read_bytes())['sha256']!=h}
    assert len(changed)==10 and set(changed)<=set(base['planned_changes'])
    for n in changed:assert pin((HERE/'before'/n).read_bytes())['sha256']==previous[n],n
    new=base['new_sources'];assert len(new)==7 and not set(new)&set(previous)
    current={n:pin((ROOT/n).read_bytes())['sha256'] for n in sorted(set(previous)|set(new))};assert len(current)==725
    assert read(HERE/'current-source-pins.json')==current
    old=HERE.parent/'twain-size-ui';frozen=read(old/'evidence-pins.json');assert len(frozen)==2436
    for n,wanted in frozen.items():assert pin((old/n).read_bytes())==wanted,n
    reference=read(HERE/'original-result.json');assert reference['result'].startswith('PASS-') and reference['unique_rectangles']==780 and reference['previous_accepted_focus_rectangles']==601
    for kind,count in (('layout',9360),('wire',2340),('crop',648)):
        rows=read(HERE/(kind+'-cases.json'));raw=(HERE/('original-'+kind+'-vectors.bin')).read_bytes();assert len(rows)==count and pin(raw)==reference[kind]
        for r in rows:assert pin(raw[r['offset']:r['offset']+r['bytes']])=={k:r[k] for k in ('bytes','sha256')}
    sdk=read(HERE/'SDK-trim-result.json');linked=read(HERE/'linked-crop-result.json')
    assert sdk['result'].startswith('PASS-') and sdk['cases']==648 and sdk['wrapper_rejections']==461 and sdk['copy_calls']==11 and not sdk['pixels_copied']
    assert linked['result'].startswith('PASS-') and linked['cases']==648 and not linked['original_SDK_pixel_copy_executed']
    for rel,sha in (('extracted/catalog/English/ScanDriver/M1130.ds',reference['original_DS_sha256']),('extracted/support/Ltwvc15u.dll',sdk['wrapper_sha256']),('extracted/support/ltkrn15u.dll',sdk['kernel_sha256'])):assert pin((ROOT/rel).read_bytes())['sha256']==sha
    windows=read(HERE/'windows-checkpoint.json');assert windows['PE_files']==18 and len(windows['changed'])==4 and len(windows['unchanged'])==14
    for row in read(HERE/'windows-results.json'):
        folder=HERE/'windows'/(row['kind']+'-'+row['arch']);built=read(folder/'build-result.json')
        assert all(c['returncode']==0 for c in built['commands'])
        for n,wanted in built['sources'].items():
            path=ROOT/n
            if not path.is_file():path=ROOT/'driver_reimplementation/native'/n
            assert pin(path.read_bytes())['sha256']==wanted,n
        for n,wanted in row['artifacts'].items():assert pin((folder/n).read_bytes())=={k:wanted[k] for k in ('bytes','sha256')}
    pe_path=latest('PE-*/result.json');pe=read(pe_path);assert pe['result'].startswith('PASS-') and pe['calls']==53080 and len(pe['rows'])==4
    import sys
    sys.path.insert(0,str(ROOT));from test_twain_roi import request_corpus
    expected=(HERE/'original-layout-vectors.bin').read_bytes()+(HERE/'original-wire-vectors.bin').read_bytes()+request_corpus()[1]
    for n,h in pe['source_pins'].items():assert pin((ROOT/n).read_bytes())['sha256']==h
    for row in pe['rows']:
        folder=pe_path.parent/row['arch'] if row['artifact']=='private' else HERE/'windows'/('capture-'+row['arch'])
        name='roi_private.dll' if row['artifact']=='private' else 'm1136_twain_capture_partial.ds';assert pin((folder/name).read_bytes())==row['PE']
        raw=(pe_path.parent/(row['arch']+'-'+row['artifact']+'-vectors.bin')).read_bytes();assert raw==expected and pin(raw)==row['vectors']
        assert (row['layout_cases'],row['wire_cases'],row['request_cases'],row['setter_cases'],row['calls'])==(9360,2340,780,780,13270)
    pi_path=latest('pi-*/result.json');pi=read(pi_path);ssh=read(pi_path.parent/'ssh-result.json')
    assert pi['result'].startswith('PASS-') and ssh['ssh_wait']==0 and not (pi_path.parent/'ssh.stderr').read_bytes()
    assert len(pi['commands'])==921 and len(pi['artifacts'])==5 and all(c['wait']==0 and not c['stderr']['bytes'] for c in pi['commands'])
    assert (pi['UI_cases'],pi['new_UI_special_cases'],pi['reference_cases'],pi['UI_readout_snapshots'],pi['UI_reference_images'])==(906,7,760,19712,240)
    assert (pi['layout_cases_per_optimization'],pi['wire_cases_per_optimization'],pi['request_cases_per_optimization'],pi['ratio_lifecycle_optimizations'])==(9360,2340,780,2)
    for n,h in pi['source_pins'].items():
        assert pin((pi_path.parent/'sources'/n).read_bytes())['sha256']==h
        if n.startswith(('driver_reimplementation/','test_')):assert pin((ROOT/n).read_bytes())['sha256']==h
    for n,wanted in pi['artifacts'].items():assert pin((pi_path.parent/'binaries'/n).read_bytes())==wanted
    supplement=read(HERE/'preflight-host-result.json');assert supplement['result'].startswith('PASS-') and supplement['methods']==2 and all(r['wait']==0 for r in supplement['rows'])
    for n,h in supplement['source_pins'].items():assert pin((ROOT/n).read_bytes())['sha256']==h
    delivery=read(HERE/'source-rebuild-result.json');assert delivery['result'].startswith('PASS-') and delivery['files']==272 and delivery['isolated_tests']==119
    assert len(delivery['builds'])==16 and sum(len(r['artifacts']) for r in delivery['builds'])==18 and all(r['PE_byte_identical'] for r in delivery['builds'])
    assert b'Ran 119 tests' in (HERE/'source-tests.stderr').read_bytes() and b'\nOK\n' in (HERE/'source-tests.stderr').read_bytes()
    archive=ROOT/delivery['path'];assert pin(archive.read_bytes())==delivery['archive']
    with zipfile.ZipFile(archive) as z:
        pins=read(HERE/'source-only-rebuild/SOURCE-PINS.json');assert len(z.namelist())==272 and len(pins)==271
        for n,wanted in pins.items():
            assert pin(z.read(n))==wanted and pin((HERE/'source-only-rebuild'/n).read_bytes())==wanted
            if n not in ('COPYING','BUILD.md','README.md'):assert pin((ROOT/n).read_bytes())==wanted
    report=(HERE/'REPORT.md').read_text();assert '__PI_STATUS__' not in report and '整个驱动仍未完成' in report
    for n in sorted(set(changed)|set(new)):
        path=HERE/'tested-revision'/n;path.parent.mkdir(parents=True,exist_ok=True)
        with path.open('xb') as f:f.write((ROOT/n).read_bytes())
    result=dict(result='PASS-raw-Size-source-Layout-and-signed-endpoint-integration-NOT-full-driver',previous_goal_turn_classification='progress',current_goal_turn_classification='progress',current_sources=725,changed_sources=changed,new_sources=new,previous_evidence_preserved=2436,original_layout_cases=9360,original_endpoint_cases=2340,original_crop_coordinate_cases=648,original_linked_crop_and_SDK_cases=648,source_archive=dict(path=delivery['path'],**delivery['archive'],entries=272,isolated_methods=119,byte_identical_PE_rebuilds=18),supplemental_live_preview_host_methods=2,supplemental_preview_test_in_archive_or_Pi=False,PE=dict(path=str(pe_path.relative_to(HERE)),calls=53080),Windows_cross_builds=16,Windows_PE_files=18,changed_PE_files=4,unchanged_PE_files=14,Pi=dict(path=str(pi_path.relative_to(HERE)),directory=pi['directory'],commands=921,ELFs=5,UI_cases=906,new_special_cases=7,reference_cases=760,UI_readout_snapshots=19712,UI_reference_images=240,ssh_wait=0,seconds=ssh['seconds']),raw_signed_Size_ROI_published=True,original_unsigned_Layout_GET_conversion_connected=True,signed_scan_endpoint_truncation_and_model_bounds_connected=True,queued_edit_and_reopen_preserve_raw_ROI=True,minor_overrun_and_truncated_negative_final_transfer_synthetic=True,unsupported_Accept_preserves_existing_preview=True,Source_keeps_last_valid_bed_ROI_outside_adapter_domain=False,negative_physical_endpoints_supported=False,full_dynamic_GET_maximum_and_feeder_policy_verified=False,original_crop_pixel_copy_executed=False,full_original_crop_and_bitmap_lifecycle_complete=False,full_original_Size_UI_complete=False,full_original_UI_complete=False,original_SDK_ABI_verified=False,native_GDI_pixels_verified=False,Windows_execution=False,USB_opened=False,VM_mutations=False,driver_complete=False)
    files=sorted(p for p in HERE.rglob('*') if p.is_file() and '__pycache__' not in p.parts and p.name not in ('evidence-pins.json','checkpoint.json'));result['evidence_files']=len(files)+1
    (HERE/'checkpoint.json').write_text(json.dumps(result,indent=2)+'\n');files.append(HERE/'checkpoint.json');evidence={str(p.relative_to(HERE)):pin(p.read_bytes()) for p in files}
    (HERE/'evidence-pins.json').write_text(json.dumps(evidence,indent=2)+'\n');assert all(pin((HERE/n).read_bytes())==wanted for n,wanted in evidence.items())
    print(json.dumps({k:v for k,v in result.items() if k not in ('changed_sources','new_sources')},indent=2))
if __name__=='__main__':main()
