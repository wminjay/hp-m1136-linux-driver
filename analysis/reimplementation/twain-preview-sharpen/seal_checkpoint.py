"""Audit the current preview correction and preserve full-driver open gates."""
from pathlib import Path
import hashlib,json,zipfile
from reference_common import HERE,ROOT,pin
def read(name):return json.loads((HERE/name).read_bytes())
def main():
    base=read('baseline.json');previous=read('previous-source-pins.json');assert len(previous)==656
    changed={n:dict(before=h,after=pin((ROOT/n).read_bytes())['sha256']) for n,h in previous.items() if pin((ROOT/n).read_bytes())['sha256']!=h};assert set(changed)==set(base['planned_changes']) and len(changed)==17
    current={n:pin((ROOT/n).read_bytes())['sha256'] for n in sorted(set(previous)|set(base['new_sources']))};assert len(current)==668 and len(base['new_sources'])==12;(HERE/'current-source-pins.json').write_text(json.dumps(current,indent=2)+'\n')
    for n in sorted(set(changed)|set(base['new_sources'])):
        p=HERE/'tested-revision'/n;p.parent.mkdir(parents=True,exist_ok=True)
        with p.open('xb') as f:f.write((ROOT/n).read_bytes())
    old=HERE.parent/'twain-edit-pipeline';frozen=json.loads((old/'progress-evidence-pins.json').read_bytes());assert len(frozen)==1827
    for n,wanted in frozen.items():assert pin((old/n).read_bytes())==wanted,n
    host=read('host-20261128-042506-325c59/result.json');pi=read('pi-20261128-043042-327098/result.json');ssh=read('pi-20261128-043042-327098/ssh-result.json');pe=read('PE-20261128-042943-690f75/result.json');delivery=read('source-rebuild-result.json');windows=read('windows-checkpoint.json')
    assert all(r['result'].startswith('PASS-') for r in (host,pi,pe,delivery,windows))
    for n,wanted in host['source_pins'].items():assert pin((ROOT/n).read_bytes())==wanted,n
    for n,wanted in pi['source_pins'].items():
        assert pin((HERE/'pi-20261128-043042-327098/sources'/n).read_bytes())['sha256']==wanted,n
        if n.startswith(('driver_reimplementation/','test_','tools/')):assert pin((ROOT/n).read_bytes())['sha256']==wanted,n
    assert ssh['ssh_wait']==0 and not (HERE/'pi-20261128-043042-327098/ssh.stderr').read_bytes() and len(pi['commands'])==809 and len(pi['artifacts'])==7 and all(r['wait']==0 and not r['stderr']['bytes'] for r in pi['commands'])
    assert (pi['UI_cases'],pi['reference_images'])==(356,432)
    for n,wanted in pi['artifacts'].items():assert pin((HERE/'pi-20261128-043042-327098/binaries'/n).read_bytes())==wanted,n
    assert pe['calls']==111892 and len(pe['rows'])==4
    for row in read('windows-results.json'):
        folder=HERE/'windows'/(row['kind']+'-'+row['arch']);build=json.loads((folder/'build-result.json').read_bytes())
        for n,wanted in build['sources'].items():assert pin(((ROOT/n) if n.startswith('test_') else (ROOT/'driver_reimplementation/native'/n)).read_bytes())['sha256']==wanted,n
        for n,wanted in row['artifacts'].items():assert pin((folder/n).read_bytes())=={k:wanted[k] for k in ('bytes','sha256')},n
    assert windows['PE_files']==18 and len(windows['changed'])==4 and len(windows['unchanged'])==14
    assert delivery['files']==215 and delivery['isolated_tests']==102 and sum(len(r['artifacts']) for r in delivery['builds'])==18 and all(r['PE_byte_identical'] for r in delivery['builds']);archive=ROOT/delivery['path'];assert pin(archive.read_bytes())==delivery['archive']
    with zipfile.ZipFile(archive) as z:
        pins=json.loads(z.read('SOURCE-PINS.json'));assert len(z.namelist())==215
        for n,wanted in pins.items():assert pin(z.read(n))==wanted,n
        for n in base['new_sources']:assert pin(z.read(n))==pin((ROOT/n).read_bytes()),n
    for casefile,vector,report,count in [('level-cases.json','original-level-vectors.bin','level-reference.json',37710),('preview-cases.json','original-preview-vectors.bin','preview-reference.json',1920),('UI-cases.json','original-UI-vectors.bin','UI-reference.json',240),('zoom-cases.json','original-zoom-vectors.bin','zoom-reference.json',1500)]:
        rows=read(casefile);reference=read(report);raw=(HERE/vector).read_bytes();assert len(rows)==count and pin(raw)==reference['vectors']
        for r in rows:assert pin(raw[r['offset']:r['offset']+r['bytes']])=={k:r[k] for k in ('bytes','sha256')}
    assert read('copy-order-trace.json')['actual_CopyBitmapToPreview_and_Apply_copy_prefix_executed'] and read('centering-reference.json')['default_center_mode']==1
    result=dict(result='PASS-preview-fit-order-and-sharpen-compensation-NOT-full-driver',current_sources=len(current),changed_sources=changed,new_sources=base['new_sources'],previous_evidence_preserved=len(frozen),host_methods=21,bound_cases_per_optimization=1485,original_compensation_cases=37710,master_preview_cases=1920,legacy_preview_cases=768,UI_reference_images=240,viewport_cases=1500,Pi=dict(path='pi-20261128-043042-327098/result.json',directory=pi['directory'],commands=809,ELFs=7,UI_cases=356,reference_images=432,ssh_wait=0,seconds=ssh['seconds']),private_math_and_bound_PE_calls=111892,Windows_cross_builds=16,Windows_PE_files=18,changed_PE_files=windows['changed'],unchanged_PE_files=windows['unchanged'],source_archive=dict(path=delivery['path'],**delivery['archive'],entries=215,isolated_methods=102,byte_identical_PE_rebuilds=18),fit_copy_before_edits_connected=True,preview_compensation_wired=True,viewport_only_zoom_connected=True,user_records_and_master_immutable=True,whole_original_Apply_executed=False,original_full_UI_complete=False,original_SDK_ABI_verified=False,broader_current_Windows_callbacks_verified=False,native_GDI_pixels_verified=False,output_scale_complete=False,Windows_execution=False,USB_opened=False,VM_mutations=False,driver_complete=False)
    checkpoint=HERE/'checkpoint.json';checkpoint.write_text(json.dumps(result,indent=2)+'\n');files=sorted(p for p in HERE.rglob('*') if p.is_file() and '__pycache__' not in p.parts and p.name!='evidence-pins.json');result['evidence_files']=len(files);checkpoint.write_text(json.dumps(result,indent=2)+'\n');evidence={str(p.relative_to(HERE)):pin(p.read_bytes()) for p in files};(HERE/'evidence-pins.json').write_text(json.dumps(evidence,indent=2)+'\n');assert all(pin((HERE/n).read_bytes())==wanted for n,wanted in evidence.items());print(json.dumps({k:v for k,v in result.items() if k not in ('changed_sources','new_sources','changed_PE_files','unchanged_PE_files')},indent=2))
if __name__=='__main__':main()
