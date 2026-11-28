"""Validate and optionally seal the shared settings transition increment."""
from pathlib import Path
import argparse,hashlib,json,subprocess,zipfile
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def read(p):return json.loads(p.read_bytes())
def pin(b):return dict(bytes=len(b),sha256=hashlib.sha256(b).hexdigest())
def matches(v):return all(pin((ROOT/n).read_bytes())['sha256']==sha for n,sha in v['source_pins'].items())
def methods(path,n):
    raw=path.read_bytes();assert ('Ran '+str(n)+' tests').encode() in raw and raw.endswith(b'\nOK\n'),str(path)
def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--seal',action='store_true');seal=parser.parse_args().seal
    assert not (HERE/'evidence-pins.json').exists(),'sealed stages are immutable'
    baseline=read(HERE/'baseline.json');assert len(baseline['sources'])==816 and baseline['baseline_copy_completed_before_source_edits']
    for n,sha in baseline['sources'].items():assert pin((HERE/'before'/n).read_bytes())['sha256']==sha,n
    previous=ROOT/baseline['previous_stage'];assert pin((previous/'evidence-pins.json').read_bytes())['sha256']==baseline['previous_seal']
    frozen=read(previous/'evidence-pins.json');assert len(frozen)==5076
    for n,v in frozen.items():assert pin((previous/n).read_bytes())==v,n
    original=read(HERE/'original-transitions.json');assert (original['format_cases'],original['resolution_cases'])==(768,924)
    assert original['DS_sha256']==pin((ROOT/'extracted/catalog/English/ScanDriver/M1130.ds').read_bytes())['sha256']
    shared=read(HERE/'original-shared-preview.json');assert shared['cases']==24 and shared['DS_sha256']==original['DS_sha256']
    converted=read(HERE/'original-retained-conversion.json');assert converted['Apply_cases']==32 and len(converted['synthetic_pages'])==6
    assert converted['SDK_kernel_sha256']==pin((ROOT/'extracted/support/ltkrn15u.dll').read_bytes())['sha256']
    for row in converted['operations']:
        if not row['preview'] and row['pixel']==0:assert ['bw',127,1,0] in row['operations']
    methods(HERE/'final-target.stderr',2)
    windows=read(HERE/'windows-results.json');assert len(windows)==16 and sum(len(r['artifacts']) for r in windows)==18
    for row in windows:
        folder=HERE/'windows-final'/(row['kind']+'-'+row['arch']);b=read(folder/'build-result.json')
        assert not row['wait'] and all(not c['returncode'] for c in b['commands'])
        for n,sha in b['sources'].items():
            p=ROOT/n
            if not p.is_file():p=ROOT/'driver_reimplementation/native'/n
            assert pin(p.read_bytes())['sha256']==sha,n
        for n,v in row['artifacts'].items():assert pin((folder/n).read_bytes())=={k:v[k] for k in ('bytes','sha256')}
    pi=[(p,read(p)) for p in HERE.glob('pi-*/result.json') if matches(read(p))];assert len(pi)==1;pi_path,pi=pi[0]
    assert (pi['transfer_cases'],pi['core_cases'],pi['multi_cases'],pi['bound_cases'])==(62,9,26,25)
    assert len(pi['commands'])==1018 and pi['transition_cases']==737 and pi['original_policy_cases']==1692 and len(pi['artifacts'])==2 and pi['optimization']=='production-O2-fixture-O0' and len(pi['native_objects'])==41
    assert read(pi_path.parent/'ssh-result.json')['ssh_wait']==0 and not (pi_path.parent/'ssh.stderr').read_bytes()
    assert all(not c['wait'] and not c['stderr']['bytes'] for c in pi['commands'])
    for n,sha in pi['source_pins'].items():assert pin((pi_path.parent/'sources'/n).read_bytes())['sha256']==sha,n
    for n,v in pi['artifacts'].items():assert pin((pi_path.parent/'binaries'/n).read_bytes())==v,n
    pe=[(p,read(p)) for p in HERE.glob('PE-*/result.json') if matches(read(p))];assert len(pe)==1;pe_path,pe=pe[0]
    assert pe['calls']==936 and sum(r['flows'] for r in pe['rows'])==64
    for row in pe['rows']:
        if row['artifact']=='bound':assert pin((HERE/'windows-final'/('capture-'+row['arch'])/'m1136_twain_capture_partial.ds').read_bytes())==row['bound_PE']
    packages=[(p,read(p)) for p in HERE.glob('source-*/source-rebuild-result.json')];assert len(packages)==1;package_path,package=packages[0]
    assert package['isolated_tests']==151 and len(package['builds'])==16
    assert pin((ROOT/package['path']).read_bytes())==package['archive'];methods(package_path.parent/'source-tests.stderr',151)
    assert not (package_path.parent/'source-tests.stdout').read_bytes()
    with zipfile.ZipFile(ROOT/package['path']) as z:
        pins=read(package_path.parent/'source-only-rebuild/SOURCE-PINS.json');assert len(z.namelist())==package['files']
        for n,v in pins.items():
            raw=z.read(n);assert pin(raw)==v,n
            if n not in ('COPYING','BUILD.md','README.md'):assert raw==(ROOT/n).read_bytes(),n
    assert all(r['source_pins_match'] and r['PE_byte_identical'] and not r['wait'] for r in package['builds'])
    gates=read(HERE/'remaining-gates.json');assert gates['retained_per_image_public_transfer_implemented'] and not gates['driver_complete'] and not gates['shared_ADF_edited_transfer_complete']
    names=set(baseline['sources'])|{'driver_reimplementation/native/twain_settings_transition.h','test_twain_setting_transitions.c','test_twain_setting_transitions.py'}
    names.update(str(p.relative_to(ROOT)) for p in HERE.iterdir() if p.is_file() and p.suffix in ('.py','.md'))
    names.update(str((HERE/n).relative_to(ROOT)) for n in ('pe_fixture.c','original-transitions.json','original-shared-preview.json','original-retained-conversion.json','remaining-gates.json'))
    current={n:pin((ROOT/n).read_bytes())['sha256'] for n in sorted(names)}
    changed={n for n,sha in baseline['sources'].items() if current[n]!=sha};added=names-set(baseline['sources'])
    for n in changed|added:
        p=HERE/'tested-revision'/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes((ROOT/n).read_bytes())
    (HERE/'current-source-pins.json').write_text(json.dumps(current,indent=2)+'\n')
    result=dict(result='PASS-shared-settings-transitions-retained-Accept-and-conversion-NOT-full-driver',previous_goal_turn_classification='progress',current_goal_turn_classification='progress',baseline_sources=816,current_sources=len(current),previous_evidence_preserved=5076,changed_sources=sorted(changed),new_sources=sorted(added),original_setting_cases=1692,original_shared_300dpi_cases=24,original_Apply_order_cases=32,transition_cases_per_host_build=737,transfer_cases_per_host_build=62,private_core_cases_per_host_build=9,isolated_test_methods=151,Windows_builds=16,Windows_PE_files=18,NoUI_Accept_PE_calls=936,NoUI_Accept_PE_flows=64,Pi_commands=1018,Pi_ELFs=2,Pi_optimization='production-O2-fixture-O0',Pi_result=str(pi_path.relative_to(ROOT)),PE_result=str(pe_path.relative_to(ROOT)),source_package=package,shared_settings_UI_wired=True,shared_retained_Accept_wired=True,retained_cross_family_conversion_wired=True,physical_flatbed_Accept_rescans=True,shared_ADF_complete=False,Windows_execution=False,USB_opened=False,scanner_START=False,driver_complete=False,all_owned_jobs_terminal=True,sealed=seal)
    if seal:result['implementation_commit']=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
    (HERE/'checkpoint.json').write_text(json.dumps(result,indent=2)+'\n')
    if seal:
        evidence={str(p.relative_to(HERE)):pin(p.read_bytes()) for p in sorted(HERE.rglob('*')) if p.is_file() and '__pycache__' not in p.parts and p.name!='evidence-pins.json'}
        (HERE/'evidence-pins.json').write_text(json.dumps(evidence,indent=2)+'\n');assert all(pin((HERE/n).read_bytes())==v for n,v in evidence.items());result['sealed_evidence_files']=len(evidence)
    print(json.dumps({k:v for k,v in result.items() if k not in ('source_package','changed_sources','new_sources')},indent=2))
if __name__=='__main__':main()
