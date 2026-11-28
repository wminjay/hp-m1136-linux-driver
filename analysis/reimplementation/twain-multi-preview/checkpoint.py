"""Validate the wired Preview batch increment, preserving all full-driver gates."""
from pathlib import Path
import argparse
import hashlib
import json
import subprocess
import zipfile
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def read(p):return json.loads(p.read_bytes())
def pin(raw):return dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
def methods(name,count):
    raw=(HERE/name).read_bytes();assert ('Ran '+str(count)+' tests').encode() in raw and raw.endswith(b'\nOK\n'),name
def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--seal',action='store_true');seal=parser.parse_args().seal
    assert not (HERE/'evidence-pins.json').exists(),'sealed stage is immutable'
    baseline=read(HERE/'baseline.json');assert len(baseline['sources'])==783 and baseline['baseline_copy_completed_before_source_edits']
    for n,v in baseline['sources'].items():assert pin((HERE/'before'/n).read_bytes())['sha256']==v,n
    previous=HERE.parent/'scan-image-edits';frozen=read(previous/'evidence-pins.json');assert len(frozen)==1075
    for n,v in frozen.items():assert pin((previous/n).read_bytes())==v,n
    original=read(HERE/'original-preview-edits.json');assert len(original['constructor_cases'])==3 and len(original['selection_cases'])==32
    assert original['DS_sha256']==pin((ROOT/'extracted/catalog/English/ScanDriver/M1130.ds').read_bytes())['sha256']
    for row in original['constructor_cases']:assert row['records_count']==row['records_pointer']==row['capacity']==0
    methods('bound-host.stderr',18);methods('core-host.stderr',14)
    assert not (HERE/'bound-host.stdout').read_bytes() and not (HERE/'core-host.stdout').read_bytes()
    race=read(HERE/'native-tsan-observation.json');assert race['cases']==29 and not race['exit_code']
    assert pin((HERE/'native-tsan').read_bytes())==race['binary']
    for n,v in race['source_pins'].items():assert pin((ROOT/n).read_bytes())['sha256']==v,n
    order=read(HERE/'order-candidate/order-results.json');assert order[0]['wait'] and not order[1]['wait']
    assert 'memcmp(buffer,expected,36)' in order[0]['stderr'] and not order[1]['stderr']
    assert pin((HERE/'order-candidate/order-fixed-ui.c').read_bytes())['sha256']==order[1]['UI_source_sha256']
    assert all(not r['wait'] and not r['stderr'] for r in read(HERE/'order-candidate/navigation-result.json'))
    windows=read(HERE/'windows-results.json');assert len(windows)==16 and sum(len(r['artifacts']) for r in windows)==18
    for row in windows:
        folder=HERE/'windows-final'/(row['kind']+'-'+row['arch']);b=read(folder/'build-result.json')
        assert all(not c['returncode'] for c in b['commands'])
        for n,v in b['sources'].items():
            p=ROOT/n
            if not p.is_file():p=ROOT/'driver_reimplementation/native'/n
            assert pin(p.read_bytes())['sha256']==v,n
        for n,v in row['artifacts'].items():assert pin((folder/n).read_bytes())=={k:v[k] for k in ('bytes','sha256')}
    # The PE checker pins all actual candidate inputs; choose the current
    # matching revision, never the earlier completed capture/UI revision.
    candidates=[]
    for p in HERE.glob('PE-*/result.json'):
        v=read(p)
        matching=all(pin((ROOT/n).read_bytes())['sha256']==sha for n,sha in v['source_pins'].items())
        for r in v['rows']:
            if r['artifact']=='bound':
                target=HERE/'windows-final'/('capture-'+r['arch'])/'m1136_twain_capture_partial.ds'
                matching=matching and pin(target.read_bytes())==r['bound_PE']
        if matching:candidates.append((p,v))
    assert candidates
    assert len(candidates)==1
    pe_path,pe=candidates[0];assert pe['calls']==936 and sum(r['flows'] for r in pe['rows'])==64
    pi_candidates=[]
    for p in HERE.glob('pi-*/result.json'):
        v=read(p)
        if all(pin((ROOT/n).read_bytes())['sha256']==sha for n,sha in v['source_pins'].items()):pi_candidates.append((p,v))
    assert len(pi_candidates)==1
    pi_path,pi=pi_candidates[0];assert len(pi['commands'])==397 and len(pi['artifacts'])==5
    assert (len(pi['multi_cases']),len(pi['native_cases']),len(pi['bound_cases']),len(pi['generic_cases']))==(26,29,25,33)
    assert read(pi_path.parent/'ssh-result.json')['ssh_wait']==0 and not (pi_path.parent/'ssh.stderr').read_bytes()
    assert all(not c['wait'] and not c['stderr']['bytes'] for c in pi['commands'])
    for n,v in pi['source_pins'].items():assert pin((pi_path.parent/'sources'/n).read_bytes())['sha256']==v,n
    for n,v in pi['artifacts'].items():assert pin((pi_path.parent/'binaries'/n).read_bytes())==v,n
    deliveries=[]
    for p in HERE.glob('source-*/source-rebuild-result.json'):
        v=read(p)
        with zipfile.ZipFile(ROOT/v['path']) as z:
            pins=json.loads(z.read('SOURCE-PINS.json'))
            match=all(pin((ROOT/n).read_bytes())==pv for n,pv in pins.items() if n not in ('COPYING','BUILD.md','README.md'))
        if match:deliveries.append((p,v))
    assert len(deliveries)==1
    package_path,package=deliveries[0];assert (package['files'],package['isolated_tests'])==(337,145)
    assert pin((ROOT/package['path']).read_bytes())==package['archive'];methods(str(package_path.parent.relative_to(HERE)/'source-tests.stderr'),145)
    assert len(package['builds'])==16 and all(b['PE_byte_identical'] and b['source_pins_match'] and not b['wait'] for b in package['builds'])
    gates=read(HERE/'remaining-gates.json');assert gates['bounded_multi_preview_UI_connected'] and not gates['driver_complete']
    names=set(baseline['sources'])|{'test_twain_multi_preview.c','test_twain_multi_preview.py'}
    names.update(str(p.relative_to(ROOT)) for p in HERE.iterdir() if p.is_file() and p.suffix in ('.py','.md'))
    names.update('analysis/reimplementation/twain-multi-preview/'+n for n in ('pe_fixture.c','original-preview-edits.json','platform-references.json','remaining-gates.json','native-tsan-observation.json'))
    current={n:pin((ROOT/n).read_bytes())['sha256'] for n in sorted(names)}
    changed={n for n,v in baseline['sources'].items() if current[n]!=v}
    for n in changed|(names-set(baseline['sources'])):
        dest=HERE/'tested-revision'/n;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes((ROOT/n).read_bytes())
    (HERE/'current-source-pins.json').write_text(json.dumps(current,indent=2)+'\n')
    result=dict(result='PASS-bounded-multi-preview-reception-navigation-and-owned-edits-NOT-full-driver',previous_goal_turn_classification='progress',current_goal_turn_classification='progress',baseline_sources=783,current_sources=len(current),previous_evidence_preserved=1075,changed_sources=sorted(changed),new_sources=sorted(names-set(baseline['sources'])),original_constructors=3,original_selected_controls=32,current_bound_methods=18,other_core_methods=12,unique_host_methods=30,Native_ThreadSanitizer_cases=29,multi_UI_cases_per_optimization=26,bound_cases_per_build=2450,existing_UI_cases=974,Windows_builds=16,Windows_PE_files=18,NoUI_Accept_PE_calls=936,NoUI_Accept_PE_flows=64,Pi_commands=397,Pi_ELFs=5,Pi_ssh_wait=0,Pi_result=str(pi_path.relative_to(ROOT)),PE_result=str(pe_path.relative_to(ROOT)),source_package=package,bounded_multi_preview_UI_connected=True,new_image_records_start_empty=True,per_page_pixel_edits_ROI_owned=True,edit_event_order_preserved=True,latest_queued_navigation_target_preserved=True,flatbed_Accept_rescans=True,shared_ADF_edited_transfer_complete=False,Windows_execution=False,USB_opened=False,scanner_START=False,driver_complete=False,all_owned_jobs_terminal=True,sealed=seal)
    if seal:result['implementation_commit']=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
    (HERE/'checkpoint.json').write_text(json.dumps(result,indent=2)+'\n')
    if seal:
        evidence={str(p.relative_to(HERE)):pin(p.read_bytes()) for p in sorted(HERE.rglob('*')) if p.is_file() and '__pycache__' not in p.parts and p.name!='evidence-pins.json'}
        (HERE/'evidence-pins.json').write_text(json.dumps(evidence,indent=2)+'\n');assert all(pin((HERE/n).read_bytes())==v for n,v in evidence.items());result['sealed_evidence_files']=len(evidence)
    print(json.dumps({k:v for k,v in result.items() if k not in ('source_package','changed_sources','new_sources')},indent=2))
if __name__=='__main__':main()
