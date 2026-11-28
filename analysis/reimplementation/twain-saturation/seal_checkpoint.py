"""Audit the completed saturation checkpoint without closing full driver acceptance."""
from pathlib import Path
import hashlib,json
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def pin(raw):return dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
def read(name):return json.loads((HERE/name).read_bytes())
def main():
    base=read('baseline.json');previous=read('previous-source-pins.json');assert len(previous)==618
    changed={n:dict(before=s,after=pin((ROOT/n).read_bytes())['sha256']) for n,s in previous.items() if pin((ROOT/n).read_bytes())['sha256']!=s};assert set(changed)==set(base['planned_changes'])
    current={n:pin((ROOT/n).read_bytes())['sha256'] for n in sorted(set(previous)|set(base['new_sources']))};assert len(current)==632 and len(base['new_sources'])==14
    (HERE/'current-source-pins.json').write_text(json.dumps(current,indent=2)+'\n')
    old=HERE.parent/'twain-live-preview';evidence=json.loads((old/'evidence-pins.json').read_bytes());assert len(evidence)==8008
    for n,wanted in evidence.items():assert pin((old/n).read_bytes())==wanted,n
    original=read('original-results.json');ordered=read('ordered-results.json');pipeline=read('pipeline-20261128-014140-b51522/result.json');host=read('host-20261128-014645-6537e8/result.json');pi=read('pi-20261128-014645-bb51c0/result.json');delivery=read('source-rebuild-result.json');satpe=read('saturation-PE-20261128-014823-d26347/result.json');previewpe=read('color-PE-20261128-014823-e03df6/result.json');satpreview=read('preview-saturation-PE-20261128-015439-487fef/result.json')
    assert all(r['result'].startswith('PASS-') for r in (original,ordered,pipeline,host,pi,delivery,satpe,previewpe,satpreview))
    for file,item in [('original-saturation-vectors.bin',original['vectors']),('original-ordered-vectors.bin',ordered['vectors']),('original-pipeline-vectors.bin',pipeline['vectors'])]:assert pin((HERE/file).read_bytes())==item,file
    for r in (pipeline,host):
        for n,wanted in r['source_pins'].items():
            raw=(ROOT/n).read_bytes();assert (pin(raw) if isinstance(wanted,dict) else pin(raw)['sha256'])==wanted,n
    for n,wanted in pi['source_pins'].items():
        if n.startswith('driver_reimplementation/') or n.startswith('test_'):assert pin((ROOT/n).read_bytes())['sha256']==wanted,n
    receipt=read('pi-20261128-014645-bb51c0/ssh-result.json');assert receipt['ssh_wait']==0 and (HERE/'pi-20261128-014645-bb51c0/ssh.stderr').read_bytes()==b''
    assert len(pi['commands'])>1500 and all(row['wait']==0 and not row['stderr']['bytes'] for row in pi['commands']) and pi['bound_cases']==1354 and pi['exact_images']==176
    windows=read('windows-results.json');prior=json.loads((HERE.parent/'twain-edit-order/windows-results.json').read_bytes());oldpe={(r['kind'],r['arch'],n):v['sha256'] for r in prior for n,v in r['artifacts'].items()};changed_pe=[];unchanged_pe=[]
    for row in windows:
        built=json.loads((HERE/'windows'/(row['kind']+'-'+row['arch'])/'build-result.json').read_bytes())
        for n,wanted in built['sources'].items():assert pin(((ROOT/n) if n.startswith('test_') else (ROOT/'driver_reimplementation/native'/n)).read_bytes())['sha256']==wanted,n
        for n,wanted in row['artifacts'].items():
            actual=pin((HERE/'windows'/(row['kind']+'-'+row['arch'])/n).read_bytes());assert actual=={k:wanted[k] for k in ('bytes','sha256')}
            (unchanged_pe if actual['sha256']==oldpe[row['kind'],row['arch'],n] else changed_pe).append(dict(kind=row['kind'],arch=row['arch'],name=n,**actual))
    assert len(changed_pe)==4 and len(unchanged_pe)==14
    assert delivery['files']==179 and delivery['isolated_tests']==90 and sum(len(r['artifacts']) for r in delivery['builds'])==18 and all(r['PE_byte_identical'] for r in delivery['builds']);assert pin((ROOT/delivery['path']).read_bytes())==delivery['archive']
    result=dict(result='PASS-saturation-source-image-Pi-PE-and-independent-rebuild-checkpoint',current_sources=len(current),changed_sources=changed,new_sources=base['new_sources'],previous_evidence_unchanged=len(evidence),original_saturation_cases=original['cases'],ordered_color_cases=630,order_counterexamples=ordered['order_counterexamples'],final_transfer_cases=96,preview_cases=8,host_methods=22,bound_cases_per_build=1354,Pi=dict(path='pi-20261128-014645-bb51c0/result.json',directory=pi['directory'],commands=len(pi['commands']),bound_cases=1354,exact_images=176,settings_cases=pi['settings_cases'],async_cases=pi['async_cases'],ssh_wait=0,seconds=receipt['seconds']),current_saturation_PE_calls=satpe['calls'],current_legacy_color_preview_PE_calls=previewpe['calls'],changed_PE_files=changed_pe,unchanged_PE_files=unchanged_pe,source_archive=dict(path=delivery['path'],**delivery['archive'],entries=179,isolated_methods=90,byte_identical_PE_rebuilds=18),broader_current_Windows_callbacks_verified=False,full_ordered_edits_complete=False,whole_original_Apply_executed=False,Windows_execution=False,USB_opened=False,VM_mutations=False,stage_complete=False,driver_complete=False)
    result['current_saturation_preview_entry_PE_calls']=satpreview['calls'];(HERE/'checkpoint.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('changed_sources','new_sources','changed_PE_files','unchanged_PE_files')},indent=2))
if __name__=='__main__':main()
