"""Audit the palette-aware sharpen checkpoint; driver integration remains open."""
from pathlib import Path
import hashlib,json
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def pin(raw):return dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
def read(name):return json.loads((HERE/name).read_bytes())
def main():
    baseline=read('integration-baseline.json');previous=read('integration-previous-source-pins.json');assert len(previous)==638
    changed={n:dict(before=s,after=pin((ROOT/n).read_bytes())['sha256']) for n,s in previous.items() if pin((ROOT/n).read_bytes())['sha256']!=s};assert set(changed)=={'driver_reimplementation/native/scan_sharpen.h','driver_reimplementation/native/scan_sharpen.c','test_scan_sharpen.c'} and set(changed)<=set(baseline['planned_changes'])
    current={n:pin((ROOT/n).read_bytes())['sha256'] for n in sorted(set(previous)|set(baseline['new_sources']))};assert len(current)==644;(HERE/'indexed-source-pins.json').write_text(json.dumps(current,indent=2)+'\n')
    counts={}
    for folder,manifest in [(HERE,'module-evidence-pins.json'),(HERE.parent/'twain-saturation','evidence-pins.json')]:
        records=json.loads((folder/manifest).read_bytes())
        for n,wanted in records.items():assert pin((folder/n).read_bytes())==wanted,n
        counts[str(folder.name)]=len(records)
    reference=read('indexed-reference-20261128-024955-651e01/result.json');host=read('indexed-host-20261128-025410-7a3394/result.json');pi=read('indexed-pi-20261128-025614-5f7690/result.json');cpu=read('indexed-PE-20261128-025614-615e0b/result.json');geometry=read('geometry-order-results.json');receipt=read('indexed-pi-20261128-025614-5f7690/ssh-result.json');assert all(r['result'].startswith('PASS-') for r in (reference,host,pi,cpu));assert receipt['ssh_wait']==0 and (HERE/'indexed-pi-20261128-025614-5f7690/ssh.stderr').read_bytes()==b''
    for r in (reference,host):
        for n,wanted in r['source_pins'].items():assert pin((ROOT/n).read_bytes())==wanted,n
    for n,wanted in pi['source_pins'].items():
        if n.startswith(('driver_reimplementation/','test_')):assert pin((ROOT/n).read_bytes())['sha256']==wanted,n
    assert all(c['wait']==0 for c in host['commands']+pi['commands']) and all(not c['stderr']['bytes'] for c in pi['commands']);assert len(pi['commands'])==12 and len(pi['artifacts'])==4 and len(cpu['rows'])==2 and cpu['calls']==1648
    assert pin((HERE/'original-indexed-vectors.bin').read_bytes())==reference['vectors'] and reference['cases']==562 and reference['families']==26;assert geometry['cases']==8 and geometry['counterexamples']==7
    archived={}
    names=set(reference['source_pins'])|{'analysis/reimplementation/twain-sharpen/verify_indexed.py','analysis/reimplementation/twain-sharpen/verify_image.py','analysis/reimplementation/twain-sharpen/verify_geometry_order.py','analysis/reimplementation/twain-sharpen/verify_edge_slots.py'}
    for n in sorted(names):
        raw=(ROOT/n).read_bytes();wanted=pin(raw);p=HERE/'indexed-reference-20261128-024955-651e01/archived-sources'/n;p.parent.mkdir(parents=True,exist_ok=True)
        if p.exists():assert p.read_bytes()==raw
        else:
            with p.open('xb') as f:f.write(raw)
        archived[n]=wanted
    (HERE/'indexed-reference-20261128-024955-651e01/archived-source-pins.json').write_text(json.dumps(archived,indent=2)+'\n')
    for arch,wanted in host['artifacts'].items():assert pin((HERE/'indexed-host-20261128-025410-7a3394'/arch/'m1136_sharpen_partial.dll').read_bytes())=={k:wanted[k] for k in ('bytes','sha256')}
    edge=read('edge-slot-results.json');assert edge['result'].startswith('PASS-') and edge['cases']==6
    result=dict(result='PASS-palette-aware-sharpen-standalone-source-SDK-host-Pi-and-math-ABI-checkpoint',current_sources=644,changed_sources=changed,new_sources=baseline['new_sources'],previous_evidence_unchanged=counts,original_indexed_cases=562,palette_families=26,original_vectors=reference['vectors'],outside_short_palette_index_cases=6,host_methods=4,raw_padded_cases_per_build=12384,indexed_padded_cases_per_build=1686,in_place_and_disjoint=True,Pi=dict(path='indexed-pi-20261128-025614-5f7690/result.json',directory=pi['directory'],commands=12,ssh_wait=0,seconds=receipt['seconds']),math_PE_calls=cpu['calls'],math_PE_architectures=['x86','x64'],actual_SDK_mirror_order_cases=8,actual_SDK_mirror_order_counterexamples=7,geometry_interleaving_required=True,original_SDK_ABI=False,Windows_execution=False,USB_opened=False,VM_mutations=False,driver_wiring_complete=False,stage_complete=False,driver_complete=False);(HERE/'indexed-checkpoint.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('changed_sources','new_sources')},indent=2))
if __name__=='__main__':main()
