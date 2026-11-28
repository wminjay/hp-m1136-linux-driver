"""Seal current bound live-capture evidence, leaving whole-driver requirements open."""
from pathlib import Path
import hashlib,json,subprocess
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def read(p):return json.loads(p.read_bytes())
def pin(raw):return dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
def main():
    assert not (HERE/'evidence-pins.json').exists(),'sealed evidence is immutable'
    baseline=read(HERE/'baseline.json')['sources'];current=read(HERE/'current-source-pins.json')
    assert (len(baseline),len(current))==(757,765)
    changed={n for n in baseline if baseline[n]!=current[n]};added=set(current)-set(baseline)
    assert len(changed)==12 and len(added)==8
    for n,v in current.items():
        assert pin((ROOT/n).read_bytes())['sha256']==v,n
        p=HERE/('tested-revision' if n in changed|added else 'before')/n
        assert pin(p.read_bytes())['sha256']==v,n
    for n,v in baseline.items():assert pin((HERE/'before'/n).read_bytes())['sha256']==v,n
    prior=HERE.parent/'twain-live-publication';previous=read(prior/'evidence-pins.json');assert len(previous)==4662
    for n,v in previous.items():assert pin((prior/n).read_bytes())==v,n
    c=read(HERE/'checkpoint.json');assert c['result']=='PASS-bound-live-capture-and-owner-NOT-full-driver'
    assert (c['PE_calls'],c['PE_normal_flows'],c['Pi_commands'],c['Pi_ELFs'],c['Pi_ssh_wait'])==(936,64,332,5,0)
    assert c['bound_NoUI_and_Accept_stream_registered'] and c['actual_raw_page_production_transforms_connected']
    assert not c['Windows_execution'] and not c['USB_opened'] and not c['driver_complete']
    assert read(HERE/'terminal-Pi-observation.json')['own_live_processes']==[]
    d=read(HERE/'source-rebuild-result.json');assert (d['files'],d['isolated_tests'])==(325,141)
    assert pin((ROOT/d['path']).read_bytes())==d['archive']
    assert (ROOT/d['run_directory']/'source-only-rebuild/BUILD.md').read_bytes()==(HERE/'BUILD.md').read_bytes()
    assert '整个驱动仍未完成' in (HERE/'REPORT.md').read_text() and not read(HERE/'remaining-gates.json')['driver_complete']
    head=subprocess.run(['git','rev-parse','HEAD'],cwd=ROOT,capture_output=True,check=True,text=True).stdout.strip()
    c.update(sealed=True,current_sources=765,changed_sources=sorted(changed),new_sources=sorted(added),implementation_commit=head,
        previous_evidence_files_preserved=4662,all_owned_jobs_terminal=True)
    (HERE/'checkpoint.json').write_text(json.dumps(c,indent=2)+'\n')
    paths=sorted(p for p in HERE.rglob('*') if p.is_file() and '__pycache__' not in p.parts and p.name!='evidence-pins.json')
    pins={str(p.relative_to(HERE)):pin(p.read_bytes()) for p in paths}
    (HERE/'evidence-pins.json').write_text(json.dumps(pins,indent=2)+'\n');assert all(pin((HERE/n).read_bytes())==v for n,v in pins.items())
    print(json.dumps(dict(result='PASS-bound-live-capture-stage-sealed-NOT-full-driver',sources=765,evidence_files=len(pins),previous_evidence_preserved=4662,
        implementation_commit=head,source_archive=d['archive'],isolated_methods=141,Pi_commands=332,Pi_ELFs=5,driver_complete=False),indent=2))
if __name__=='__main__':main()
