"""Freeze this finite-queue revision; full-driver gates deliberately stay open."""
from pathlib import Path
import hashlib,json,zipfile
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def pin(raw):return dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
def read(p):return json.loads(p.read_bytes())
def main():
    assert not (HERE/'evidence-pins.json').exists(),'sealed evidence is immutable'
    current=read(HERE/'current-source-pins.json');before=read(HERE/'baseline.json')['sources'];assert (len(before),len(current))==(749,751)
    changed={n for n in before if before[n]!=current[n]};new=set(current)-set(before);assert len(changed)==7 and new=={'test_twain_pending.c','test_twain_pending.py'}
    for n,v in current.items():
        assert pin((ROOT/n).read_bytes())['sha256']==v,n
        frozen=HERE/'tested-revision'/n if n in changed|new else HERE/'before'/n
        assert pin(frozen.read_bytes())['sha256']==v,n
    for n,v in before.items():assert pin((HERE/'before'/n).read_bytes())['sha256']==v,n
    old=HERE.parent/'scan-image-list';old_pins=read(old/'evidence-pins.json');assert len(old_pins)==4639
    for n,v in old_pins.items():assert pin((old/n).read_bytes())==v,n
    checkpoint=read(HERE/'checkpoint.json');assert checkpoint['result']=='PASS-current-finite-pending-queue-components'
    assert checkpoint['current_host_methods']==24 and checkpoint['current_PE_wrapper_calls']==1266 and checkpoint['original_scan_loop_references_for_next_integration']==36
    assert len(checkpoint['current_Pi'])==1 and checkpoint['current_Pi'][0]['commands']==134
    assert checkpoint['current_source_archive_rebuilt'] and not checkpoint['driver_complete']
    assert all(not r['own_live_processes'] for r in read(HERE/'terminal-Pi-observation.json')['jobs'])
    for folder,wait in (('pi-20261128-102108-681010',1),('pi-20261128-102717-4498c3',1),('pi-final-20261128-103100-7c0eba',0)):
        assert read(HERE/folder/'ssh-result.json')['ssh_wait']==wait
    delivery=read(HERE/'source-rebuild-result.json');assert (delivery['files'],delivery['isolated_tests'])==(299,128)
    archive=ROOT/delivery['path'];assert pin(archive.read_bytes())==delivery['archive']
    assert len(delivery['builds'])==16 and sum(len(r['artifacts']) for r in delivery['builds'])==18
    for row in delivery['builds']:
        assert row['PE_byte_identical'] and row['source_pins_match']
        label=row['kind']+'-'+row['arch']
        for n,v in row['artifacts'].items():assert pin((HERE/'source-rebuild-builds'/label/n).read_bytes())==v==pin((HERE/'windows'/label/n).read_bytes())
    with zipfile.ZipFile(archive) as z:
        pins=json.loads(z.read('SOURCE-PINS.json'));assert len(pins)==298 and len(z.namelist())==299
        for n,v in pins.items():
            assert pin(z.read(n))==v==pin((HERE/'source-only-rebuild'/n).read_bytes())
            if n not in ('COPYING','BUILD.md','README.md'):assert pin((ROOT/n).read_bytes())==v,n
    assert '整个驱动仍未完成' in (HERE/'REPORT.md').read_text() and read(HERE/'remaining-gates.json')['driver_complete'] is False
    checkpoint.update(sealed=True,current_sources=751,changed_sources=sorted(changed),new_sources=sorted(new),previous_evidence_files_preserved=4639,all_owned_jobs_terminal=True)
    (HERE/'checkpoint.json').write_text(json.dumps(checkpoint,indent=2)+'\n')
    paths=sorted(p for p in HERE.rglob('*') if p.is_file() and '__pycache__' not in p.parts and p.name!='evidence-pins.json')
    evidence={str(p.relative_to(HERE)):pin(p.read_bytes()) for p in paths}
    (HERE/'evidence-pins.json').write_text(json.dumps(evidence,indent=2)+'\n')
    assert all(pin((HERE/n).read_bytes())==v for n,v in evidence.items())
    print(json.dumps(dict(result='PASS-finite-queue-current-revision-sealed-NOT-full-driver',sources=751,evidence_files=len(evidence),previous_evidence_preserved=4639,source_archive=delivery['archive'],isolated_methods=128,Pi_commands=134,Pi_ELFs=6,driver_complete=False),indent=2))
if __name__=='__main__':main()
