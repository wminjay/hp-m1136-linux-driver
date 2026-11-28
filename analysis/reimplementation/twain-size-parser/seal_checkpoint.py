"""Seal the parser prerequisite, preserving the full driver and UI open gates."""
from pathlib import Path
import hashlib,json,struct,zipfile
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def pin(raw):return dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
def read(path):return json.loads(path.read_bytes())
def latest(pattern):
    paths=sorted(HERE.glob(pattern));assert paths,pattern;return paths[-1]
def main():
    assert not (HERE/'evidence-pins.json').exists(),'sealed evidence is immutable'
    base=read(HERE/'baseline.json');previous=read(HERE/'previous-source-pins.json');assert len(previous)==695
    changed={n:dict(before=h,after=pin((ROOT/n).read_bytes())['sha256']) for n,h in previous.items() if pin((ROOT/n).read_bytes())['sha256']!=h}
    assert set(changed)=={'GOAL.md','driver_reimplementation/README.md','analysis/full-driver/REIMPLEMENTATION-MATRIX.md'} and set(changed)<=set(base['planned_changes'])
    for n in changed:assert pin((HERE/'before'/n).read_bytes())['sha256']==previous[n],n
    new=base['new_sources'];assert len(new)==9 and not set(new)&set(previous)
    current={n:pin((ROOT/n).read_bytes())['sha256'] for n in sorted(set(previous)|set(new))};assert len(current)==704
    old=HERE.parent/'twain-size-edit';frozen=read(old/'evidence-pins.json');assert len(frozen)==2265
    for n,wanted in frozen.items():assert pin((old/n).read_bytes())==wanted,n
    hostpath=latest('host-*/result.json');host=read(hostpath);pipath=latest('pi-*/result.json');pi=read(pipath);pepath=latest('PE-*/result.json');pe=read(pepath);delivery=read(HERE/'source-rebuild-result.json')
    assert all(r['result'].startswith('PASS-') for r in (host,pi,pe,delivery))
    for n,wanted in host['source_pins'].items():
        assert pin((ROOT/n).read_bytes())==wanted,n
        assert pin((hostpath.parent/'sources'/n).read_bytes())==wanted,n
    assert host['methods']==2 and len(host['builds'])==4 and host['original_number_cases']==9202
    for info in host['builds']:
        folder=hostpath.parent/info['label'];assert pin((folder/'m1136_number_partial.dll').read_bytes())=={k:info[k] for k in ('bytes','sha256')}
        assert not info['imports'] and info['exports']==(['tn_parse','tn_test_space'] if info['test_fixture'] else ['tn_parse'])
        for n,wanted in info['sources'].items():assert pin((ROOT/n).read_bytes())['sha256']==wanted,n
        assert all(r['wait']==0 for r in info['commands'])
    rows=read(HERE/'number-cases.json');gold=(HERE/'original-number-vectors.bin').read_bytes();reference=read(HERE/'reference.json');assert len(rows)==9202 and reference['cases']==9202 and pin(gold)==reference['vectors'] and sum(reference['categories'].values())==9202
    for index,row in enumerate(rows):assert row['offset']==8*index and pin(gold[8*index:8*index+8])=={k:row[k] for k in ('bytes','sha256')}
    assert reference['Unicode_OS_callback_cases']==46
    assert pe['calls']==36748 and len(pe['rows'])==4
    for item in pe['rows']:
        fixture=item['label'].endswith('-fixture');indices=[i for i,r in enumerate(rows) if fixture or not r['callback_calls']];assert indices==item['case_indices'] and len(indices)==(9202 if fixture else 9156) and item['calls']==len(indices)+8
        expected=b''.join(gold[8*i:8*i+8] for i in indices);wire=(pepath.parent/(item['label']+'-vectors.bin')).read_bytes();assert wire==expected and pin(wire)==item['vectors']
        assert pin((hostpath.parent/item['label']/'m1136_number_partial.dll').read_bytes())==item['PE']
    roots=set(new)|{'driver_reimplementation/native/twain_core.h'}
    for n,wanted in pi['source_pins'].items():
        assert pin((pipath.parent/'sources'/n).read_bytes())['sha256']==wanted,n
        if n in roots:assert pin((ROOT/n).read_bytes())['sha256']==wanted,n
    assert (pipath.parent/'sources/expected.bin').read_bytes()==gold
    expected=bytearray(struct.pack('<I',len(rows)))
    for row in rows:
        raw=row['text'].encode('utf-16-le',errors='surrogatepass');expected.extend(struct.pack('<2I',len(raw)//2,row['callback_calls'])+raw)
    assert (pipath.parent/'sources/input.bin').read_bytes()==expected
    ssh=read(pipath.parent/'ssh-result.json');assert ssh['ssh_wait']==0 and not (pipath.parent/'ssh.stderr').read_bytes()
    assert len(pi['commands'])==6 and len(pi['artifacts'])==2 and pi['original_number_cases_per_optimization']==9202 and all(r['wait']==0 and not r['stderr']['bytes'] for r in pi['commands'])
    for n,wanted in pi['artifacts'].items():assert pin((pipath.parent/'binaries'/n).read_bytes())==wanted,n
    assert delivery['files']==251 and delivery['isolated_methods']==2 and len(delivery['builds'])==4 and all(r['PE_byte_identical'] for r in delivery['builds']) and not delivery['previous_tests_rerun']
    archive=ROOT/delivery['path'];assert pin(archive.read_bytes())==delivery['archive']
    with zipfile.ZipFile(archive) as z:
        pins=read(HERE/'source-only-rebuild/SOURCE-PINS.json');assert len(z.namelist())==251 and len(pins)==250
        for n,wanted in pins.items():
            assert pin(z.read(n))==wanted,n
            if n not in ('COPYING','BUILD.md','README.md'):assert pin((ROOT/n).read_bytes())==wanted,n
    for row in delivery['builds']:assert pin((HERE/'source-rebuild-builds'/row['label']/'m1136_number_partial.dll').read_bytes())=={k:row[k] for k in ('bytes','sha256')}
    assert read(HERE/'powers-reference.json')['cases']==58
    powers=read(HERE/'derived-powers.json');assert len(powers['entries'])==42 and pin((ROOT/powers['target']).read_bytes())=={k:powers[k] for k in ('bytes','sha256')}
    (HERE/'current-source-pins.json').write_text(json.dumps(current,indent=2)+'\n')
    for n in sorted(set(changed)|set(new)):
        p=HERE/'tested-revision'/n;p.parent.mkdir(parents=True,exist_ok=True)
        with p.open('xb') as f:f.write((ROOT/n).read_bytes())
    result=dict(result='PASS-original-default-C-Size-numeric-parser-prerequisite-progress-NOT-full-driver',current_sources=len(current),changed_sources=changed,new_sources=new,previous_evidence_preserved=len(frozen),original_CRT_cases=9202,derived_powers=42,original_adjusted_power_table_matches=58,host=dict(path=str(hostpath.relative_to(HERE)),methods=2,new_PE_files=4),PE=dict(path=str(pepath.relative_to(HERE)),calls=36748,standalone_cases_per_architecture=9156,fixture_cases_per_architecture=9202),Pi=dict(path=str(pipath.relative_to(HERE)),directory=pi['directory'],commands=6,ELFs=2,cases_per_optimization=9202,ssh_wait=0,seconds=ssh['seconds']),source_archive=dict(path=delivery['path'],**delivery['archive'],entries=251,isolated_methods=2,byte_identical_new_PE_rebuilds=4),previous_stage_110_tests_and_18_PEs_reused_by_unchanged_source_pins=True,previous_tests_rerun=False,independent_default_C_numeric_conversion_implemented=True,Unicode_OS_classification_delegation_implemented=True,Unicode_native_Windows_category_membership_verified=False,text_parser_wired_to_window=False,numeric_focus_core_wired_to_window=False,actual_tracker_size_edit_wired=False,acquisition_overrun_policy_verified=False,full_original_Size_UI_complete=False,full_original_UI_complete=False,original_SDK_ABI_verified=False,Windows_execution=False,USB_opened=False,VM_mutations=False,driver_complete=False)
    files=sorted(p for p in HERE.rglob('*') if p.is_file() and '__pycache__' not in p.parts and p.name not in ('evidence-pins.json','checkpoint.json'));result['evidence_files']=len(files)+1
    (HERE/'checkpoint.json').write_text(json.dumps(result,indent=2)+'\n');files.append(HERE/'checkpoint.json');evidence={str(p.relative_to(HERE)):pin(p.read_bytes()) for p in files};(HERE/'evidence-pins.json').write_text(json.dumps(evidence,indent=2)+'\n');assert all(pin((HERE/n).read_bytes())==wanted for n,wanted in evidence.items())
    print(json.dumps({k:v for k,v in result.items() if k not in ('changed_sources','new_sources')},indent=2))
if __name__=='__main__':main()
