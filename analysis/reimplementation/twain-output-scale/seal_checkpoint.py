"""Verify current scale stage and preserve all earlier evidence and open gates."""
from pathlib import Path
import hashlib,json,zipfile
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def pin(raw):return dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
def read(path):return json.loads(path.read_bytes())
def latest(pattern):
    paths=sorted(HERE.glob(pattern));assert paths,pattern;return paths[-1]
def main():
    base=read(HERE/'baseline.json');previous=read(HERE/'previous-source-pins.json');assert len(previous)==668
    changed={n:dict(before=h,after=pin((ROOT/n).read_bytes())['sha256']) for n,h in previous.items() if pin((ROOT/n).read_bytes())['sha256']!=h}
    assert set(changed)<=set(base['planned_changes'])
    for n in changed:assert pin((HERE/'before'/n).read_bytes())['sha256']==previous[n],n
    new=base['new_sources'];assert len(new)==7 and not set(new)&set(previous)
    current={n:pin((ROOT/n).read_bytes())['sha256'] for n in sorted(set(previous)|set(new))};assert len(current)==675
    old=HERE.parent/'twain-preview-sharpen';frozen=read(old/'evidence-pins.json');assert len(frozen)==2476
    for n,wanted in frozen.items():assert pin((old/n).read_bytes())==wanted,n
    hostpath=latest('host-*/result.json');host=read(hostpath);pipath=latest('pi-*/result.json');pi=read(pipath);pepath=latest('PE-*/result.json');pe=read(pepath);delivery=read(HERE/'source-rebuild-result.json');windows=read(HERE/'windows-checkpoint.json')
    assert all(r['result'].startswith('PASS-') for r in (host,pi,pe,delivery,windows))
    for n,wanted in host['source_pins'].items():assert pin((ROOT/n).read_bytes())==wanted,n
    for n,wanted in pi['source_pins'].items():
        assert pin((pipath.parent/'sources'/n).read_bytes())['sha256']==wanted,n
        if n.startswith(('driver_reimplementation/','test_')):assert pin((ROOT/n).read_bytes())['sha256']==wanted,n
    ssh=read(pipath.parent/'ssh-result.json');assert ssh['ssh_wait']==0 and not (pipath.parent/'ssh.stderr').read_bytes()
    assert len(pi['commands'])==703 and len(pi['artifacts'])==9 and all(r['wait']==0 and not r['stderr']['bytes'] for r in pi['commands'])
    assert pi['reference_images']==672 and pi['UI_cases']==8
    for n,wanted in pi['artifacts'].items():assert pin((pipath.parent/'binaries'/n).read_bytes())==wanted,n
    assert host['host_methods']==29 and host['bound_cases_per_optimization']==1829 and pe['calls']==11678
    assert windows['PE_files']==18 and len(windows['changed'])==10 and len(windows['unchanged'])==8
    for row in read(HERE/'windows-results.json'):
        folder=HERE/'windows'/(row['kind']+'-'+row['arch']);built=read(folder/'build-result.json')
        for n,wanted in built['sources'].items():assert pin(((ROOT/n) if n.startswith('test_') else ROOT/'driver_reimplementation/native'/n).read_bytes())['sha256']==wanted,n
        for n,wanted in row['artifacts'].items():assert pin((folder/n).read_bytes())=={k:wanted[k] for k in ('bytes','sha256')},n
    assert delivery['files']==222 and delivery['isolated_tests']==105 and sum(len(r['artifacts']) for r in delivery['builds'])==18 and all(r['PE_byte_identical'] for r in delivery['builds'])
    archive=ROOT/delivery['path'];assert pin(archive.read_bytes())==delivery['archive']
    with zipfile.ZipFile(archive) as z:
        pins=read(HERE/'source-only-rebuild/SOURCE-PINS.json');assert len(z.namelist())==222
        for n,wanted in pins.items():
            assert pin(z.read(n))==wanted,n
            if n not in ('COPYING','BUILD.md','README.md'):assert pin((ROOT/n).read_bytes())==wanted,n
    for casefile,vector,report,count in [('extent-cases.json','original-extent-vectors.bin','extent-reference.json',5828),('capture-cases.json','original-capture-vectors.bin','capture-reference.json',336)]:
        rows=read(HERE/casefile);reference=read(HERE/report);raw=(HERE/vector).read_bytes();assert len(rows)==count and pin(raw)==reference['vectors']
        for r in rows:assert pin(raw[r['offset']:r['offset']+r['bytes']])=={k:r[k] for k in ('bytes','sha256')}
    (HERE/'current-source-pins.json').write_text(json.dumps(current,indent=2)+'\n')
    for n in sorted(set(changed)|set(new)):
        p=HERE/'tested-revision'/n;p.parent.mkdir(parents=True,exist_ok=True)
        with p.open('xb') as f:f.write((ROOT/n).read_bytes())
    result=dict(result='PASS-combined-output-scale-progress-NOT-full-driver',current_sources=len(current),changed_sources=changed,new_sources=new,previous_evidence_preserved=len(frozen),host=dict(path=str(hostpath.relative_to(HERE)),methods=29,bound_cases_per_optimization=1829),original_extent_cases=5828,final_reference_images=336,preview_ignored_scale_cases_per_optimization=3840,private_PE_calls=11678,PE_result=str(pepath.relative_to(HERE)),Windows_cross_builds=16,Windows_PE_files=18,changed_PE_files=10,unchanged_PE_files=8,Pi=dict(path=str(pipath.relative_to(HERE)),directory=pi['directory'],commands=703,ELFs=9,UI_cases=8,reference_images=672,ssh_wait=0,seconds=ssh['seconds']),source_archive=dict(path=delivery['path'],**delivery['archive'],entries=222,isolated_methods=105,byte_identical_PE_rebuilds=18),final_percent_DPI_single_resize_connected=True,preview_ignores_scale=True,original_UI_presets_connected=True,full_original_output_dimensions_UI_complete=False,whole_original_Apply_executed=False,original_SDK_ABI_verified=False,native_GDI_pixels_verified=False,Windows_execution=False,USB_opened=False,VM_mutations=False,driver_complete=False)
    files=sorted(p for p in HERE.rglob('*') if p.is_file() and '__pycache__' not in p.parts and p.name!='evidence-pins.json');result['evidence_files']=len(files)+1
    (HERE/'checkpoint.json').write_text(json.dumps(result,indent=2)+'\n');files.append(HERE/'checkpoint.json');evidence={str(p.relative_to(HERE)):pin(p.read_bytes()) for p in files};(HERE/'evidence-pins.json').write_text(json.dumps(evidence,indent=2)+'\n');assert all(pin((HERE/n).read_bytes())==p for n,p in evidence.items())
    print(json.dumps({k:v for k,v in result.items() if k not in ('changed_sources','new_sources')},indent=2))
if __name__=='__main__':main()
