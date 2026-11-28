"""Preserve the tested ordered-pipeline revision with explicit preview gaps."""
from pathlib import Path
import json
from generate_original import HERE,ROOT,pin
def read(name):return json.loads((HERE/name).read_bytes())
def main():
    base=read('baseline.json');previous=read('previous-source-pins.json');assert len(previous)==644
    changed={n:dict(before=h,after=pin((ROOT/n).read_bytes())['sha256']) for n,h in previous.items() if pin((ROOT/n).read_bytes())['sha256']!=h}
    assert set(changed)<=set(base['planned_changes']) and len(changed)==24
    current={n:pin((ROOT/n).read_bytes())['sha256'] for n in sorted(set(previous)|set(base['new_sources']))};assert len(current)==656 and len(base['new_sources'])==12
    (HERE/'current-source-pins.json').write_text(json.dumps(current,indent=2)+'\n')
    for n in sorted(set(changed)|set(base['new_sources'])):
        p=HERE/'tested-revision'/n;p.parent.mkdir(parents=True,exist_ok=True)
        with p.open('xb') as f:f.write((ROOT/n).read_bytes())
    preserved={}
    for folder,name in [('twain-sharpen','module-evidence-pins.json'),('twain-sharpen','indexed-evidence-pins.json'),('twain-saturation','evidence-pins.json')]:
        previous_folder=HERE.parent/folder;records=json.loads((previous_folder/name).read_bytes())
        for n,wanted in records.items():assert pin((previous_folder/n).read_bytes())==wanted,(folder,n)
        preserved[folder+'/'+name]=len(records)
    host=read('host-20261128-034640-3c5c47/result.json');pi=read('pi-20261128-034933-bc5d88/result.json');pe=read('PE-20261128-034933-75468d/result.json');ssh=read('pi-20261128-034933-bc5d88/ssh-result.json');windows=read('windows-progress-checkpoint.json')
    assert all(r['result'].startswith('PASS-') for r in (host,pi,pe,windows))
    for n,wanted in host['source_pins'].items():assert pin((ROOT/n).read_bytes())==wanted,n
    for n,wanted in pi['source_pins'].items():
        assert pin((HERE/'pi-20261128-034933-bc5d88/sources'/n).read_bytes())['sha256']==wanted,n
        if n.startswith(('driver_reimplementation/','test_','tools/')):assert pin((ROOT/n).read_bytes())['sha256']==wanted,n
    assert ssh['ssh_wait']==0 and not (HERE/'pi-20261128-034933-bc5d88/ssh.stderr').read_bytes()
    assert len(pi['artifacts'])==12 and pi['bound_cases']==1469 and pi['reference_images']==288 and all(r['wait']==0 and not r['stderr']['bytes'] for r in pi['commands'])
    for n,wanted in pi['artifacts'].items():assert pin((HERE/'pi-20261128-034933-bc5d88/binaries'/n).read_bytes())==wanted,n
    assert pe['calls']==13924 and all(r['calls']==3481 for r in pe['rows'])
    assert windows['PE_files']==18 and len(windows['changed'])==4 and len(windows['unchanged'])==14
    for row in read('windows-progress-results.json'):
        folder=HERE/'windows-progress'/(row['kind']+'-'+row['arch']);build=json.loads((folder/'build-result.json').read_bytes())
        for n,wanted in build['sources'].items():assert pin(((ROOT/n) if n.startswith('test_') else (ROOT/'driver_reimplementation/native'/n)).read_bytes())['sha256']==wanted,n
        for n,wanted in row['artifacts'].items():assert pin((folder/n).read_bytes())=={k:wanted[k] for k in ('bytes','sha256')},n
    for name,folder,vector in [('ordered','reference-20261128-033352-872d0d','original-pipeline-vectors.bin'),('preview','preview-reference-20261128-034124-d39393','original-preview-vectors.bin'),('capture','capture-reference-20261128-034522-3456a6','original-capture-vectors.bin')]:
        reference=read(folder+'/result.json');assert pin((HERE/vector).read_bytes())==reference['vectors']
        for n,wanted in reference['source_pins'].items():assert pin((ROOT/n).read_bytes())==wanted,n
    compensation=read('preview-sharp-compensation.json');rounding=read('preview-sharp-rounding.json');candidate=read('sqrt-candidate-20261128-035822-aff79c/result.json');candidate_pe=read('sqrt-PE-20261128-035937-f96ec7/result.json')
    assert compensation['cases']==486 and not compensation['current_full_preview_compensation_implemented'] and rounding['integer_shortcut_counterexamples']==216
    assert candidate['original_branch_cases']==6156 and candidate['binary64_sqrt_pairs']==231070 and candidate_pe['calls']==12312
    assert pin((HERE/'preview_sqrt_candidate.c').read_bytes())==candidate['source']==candidate_pe['source']
    result=dict(result='PROGRESS-ordered-pipeline-tested-revision-NOT-complete-preview-or-driver',current_sources=len(current),changed_sources=changed,new_sources=base['new_sources'],unmodified_planned_sources=sorted(set(base['planned_changes'])-set(changed)),previous_evidence_preserved=preserved,host_methods=27,bound_cases_per_optimization=1469,ordered_cases_per_optimization=1944,preview_cases_per_optimization=768,final_transfer_cases=96,UI_images=16,Pi=dict(path='pi-20261128-034933-bc5d88/result.json',directory=pi['directory'],commands=len(pi['commands']),artifacts=12,reference_images=288,ssh_wait=0,seconds=ssh['seconds']),private_math_and_bound_PE_calls=13924,Windows_cross_builds=16,Windows_PE_files=18,preview_compensation_branch_cases=486,preview_rounding_cases=rounding['cases'],integer_shortcut_counterexamples=216,unwired_candidate_host_branch_cases=6156,unwired_candidate_binary64_sqrt_pairs=231070,unwired_candidate_PE_calls=12312,preview_compensation_wired=False,full_original_preview_sequence_verified=False,source_archive_rebuild=False,full_ordered_edits_complete=False,broader_current_Windows_callbacks_verified=False,Windows_execution=False,USB_opened=False,VM_mutations=False,stage_complete=False,driver_complete=False)
    checkpoint=HERE/'progress-checkpoint.json';checkpoint.write_text(json.dumps(result,indent=2)+'\n');files=sorted(p for p in HERE.rglob('*') if p.is_file() and '__pycache__' not in p.parts and p.name!='progress-evidence-pins.json');result['evidence_files']=len(files);checkpoint.write_text(json.dumps(result,indent=2)+'\n');evidence={str(p.relative_to(HERE)):pin(p.read_bytes()) for p in files};(HERE/'progress-evidence-pins.json').write_text(json.dumps(evidence,indent=2)+'\n')
    assert all(pin((HERE/n).read_bytes())==wanted for n,wanted in evidence.items());print(json.dumps({k:v for k,v in result.items() if k not in ('changed_sources','new_sources','unmodified_planned_sources')},indent=2))
if __name__=='__main__':main()
