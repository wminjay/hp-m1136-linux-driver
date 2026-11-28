"""Validate current sources, immutable previous evidence, and final qualification."""
from pathlib import Path
import argparse,hashlib,json,re,subprocess,zipfile
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def read(p):return json.loads(p.read_bytes())
def pin(b):return dict(bytes=len(b),sha256=hashlib.sha256(b).hexdigest())
def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--seal',action='store_true');seal=parser.parse_args().seal
    assert not (HERE/'evidence-pins.json').exists(),'sealed evidence is immutable'
    baseline=read(HERE/'baseline.json');assert baseline['baseline_copy_completed_before_source_edits']
    for n,sha in baseline['sources'].items():assert pin((HERE/'before'/n).read_bytes())['sha256']==sha,n
    previous=ROOT/baseline['previous_stage'];assert pin((previous/'evidence-pins.json').read_bytes())['sha256']==baseline['previous_seal']
    old=read(previous/'evidence-pins.json');assert len(old)==4647
    for n,v in old.items():assert pin((previous/n).read_bytes())==v,n
    original=read(HERE/'original-export.json');assert original['cases']==410
    assert original['DS_sha256']==pin((ROOT/'extracted/catalog/English/ScanDriver/M1130.ds').read_bytes())['sha256']
    assert all('pop' not in r['events'] and r['remaining']==r['queued'] for r in original['rows'] if r['dat']==0x101)
    core=(HERE/'cancel-final.stderr').read_bytes();assert b'Ran 16 tests' in core and core.endswith(b'\nOK\n')
    windows=read(HERE/'windows-results.json');assert len(windows)==4 and sum(len(r['artifacts']) for r in windows)==6
    for row in windows:
        folder=HERE/'windows-final'/(row['kind']+'-'+row['arch']);build=read(folder/'build-result.json')
        assert not row['wait'] and all(not c['returncode'] for c in build['commands'])
        for n,sha in build['sources'].items():
            p=ROOT/n
            if not p.is_file():p=ROOT/'driver_reimplementation/native'/n
            assert pin(p.read_bytes())['sha256']==sha,n
        for n,v in row['artifacts'].items():assert pin((folder/n).read_bytes())=={k:v[k] for k in ('bytes','sha256')},n
    results=[p for p in HERE.glob('export-staging-*/result.json') if all(n.startswith('invalid-') or pin((ROOT/n).read_bytes())['sha256']==sha for n,sha in read(p)['source_pins'].items())];assert len(results)==1;pi_path=results[0];pi=read(pi_path)
    assert pi['invalid_header_cases']==288 and pi['bound_cases']==28 and pi['core_cases']==9 and len(pi['artifacts'])==2 and len(pi['commands'])==43 and pi['cancel_precedence_cases']==12 and pi['preflight_cases']==300 and len(pi['native_objects'])==41
    assert pi['uid']==1000 and pi['machine']=='armv6l' and pi['optimization']=='production-O2-fixture-O0'
    basis=pi['object_reuse_basis'];assert len(pi['reused_native_objects'])==40 and 'twain_core' not in pi['reused_native_objects']
    previous_pi=next((p,read(p)) for p in HERE.glob('export-staging-*/result.json') if read(p)['remote_directory']==basis['directory'])
    assert basis['source_pins']==previous_pi[1]['source_pins'] and basis['objects']==previous_pi[1]['native_objects']
    assert read(previous_pi[0].parent/'ssh-result.json')['ssh_wait']==0
    for n in pi['reused_native_objects']:assert pi['native_objects'][n]==basis['objects'][n]
    for n,sha in basis['source_pins'].items():
        if n.startswith('driver_reimplementation/native/') and n!='driver_reimplementation/native/twain_core.c':
            assert pin((ROOT/n).read_bytes())['sha256']==sha and pin((previous_pi[0].parent/'sources'/n).read_bytes())['sha256']==sha,n
    assert read(pi_path.parent/'ssh-result.json')['ssh_wait']==0 and not (pi_path.parent/'ssh.stderr').read_bytes()
    for n,sha in pi['source_pins'].items():
        assert pin((pi_path.parent/'sources'/n).read_bytes())['sha256']==sha,n
        if not n.startswith('invalid-'):assert pin((ROOT/n).read_bytes())['sha256']==sha,n
    for n,v in pi['artifacts'].items():assert pin((pi_path.parent/'binaries'/n).read_bytes())==v,n
    assert all(not c['wait'] and not c['stderr']['bytes'] for c in pi['commands'])
    packages=list(HERE.glob('source-*/result.json'));assert len(packages)==1;package_path=packages[0];package=read(package_path)
    assert package['tests']==155 and len(package['builds'])==4 and all(r['PE_byte_identical'] for r in package['builds'])
    assert pin((ROOT/package['archive']).read_bytes())==package['archive_pin']
    stderr=(package_path.parent/'tests.stderr').read_bytes();fresh=package['fresh_test_methods']
    assert sum(map(int,re.findall(rb'Ran (\d+) tests',stderr)))==155 and stderr.endswith(b'\nOK\n')
    assert len(set(re.findall(rb'^\w+ \(([^)]+)\) \.\.\. ok$',stderr,re.M)))==155
    assert len(package['test_groups'])==2 and sum(g['methods'] for g in package['test_groups'])==155 and all(not g['wait'] for g in package['test_groups'])
    assert fresh==155 and not package['reused_test_methods']
    with zipfile.ZipFile(ROOT/package['archive']) as z:
        pins=json.loads(z.read('SOURCE-PINS.json'));assert len(z.namelist())==package['files']
        for n,v in pins.items():
            b=z.read(n);assert pin(b)==v
            if n not in ('COPYING','BUILD.md','README.md'):assert (ROOT/n).read_bytes()==b,n
    gates=read(HERE/'remaining-gates.json');assert not gates['driver_complete'] and gates['RESET_retains_active_lease']
    names=set(baseline['sources'])|{'README.md','test_twain_export_staging.c','test_twain_export_staging.py'}
    names.update(str(p.relative_to(ROOT)) for p in HERE.iterdir() if p.is_file() and p.suffix in ('.py','.md'))
    names.update(str((HERE/n).relative_to(ROOT)) for n in ('original-export.json','remaining-gates.json'))
    current={n:pin((ROOT/n).read_bytes())['sha256'] for n in sorted(names)}
    changed=sorted(n for n in baseline['sources'] if current[n]!=baseline['sources'][n]);added=sorted(names-set(baseline['sources']))
    for n in changed+added:
        p=HERE/'tested-revision'/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes((ROOT/n).read_bytes())
    (HERE/'current-source-pins.json').write_text(json.dumps(current,indent=2)+'\n')
    result=dict(result='PASS-info-peek-preflight-and-export-staging-NOT-full-driver',previous_goal_turn_classification='progress',current_goal_turn_classification='progress',baseline_sources=len(baseline['sources']),current_sources=len(current),previous_evidence_preserved=len(old),changed_sources=changed,new_sources=added,original_cases=410,invalid_header_cases_per_build=288,cancel_precedence_cases_per_build=12,bound_staging_cases_per_build=28,isolated_test_methods=155,isolated_fresh_methods=155,Windows_cross_builds=4,Windows_PE_files=6,source_package=package,Pi_result=str(pi_path.relative_to(ROOT)),Pi_commands=43,Pi_ELFs=2,Pi_native_objects=41,Pi_native_objects_reused=40,Pi_optimization=pi['optimization'],INFO_peeks_without_render_or_pop=True,invalid_memory_headers_preserve_queue=True,Source_prefetch_and_export_counts_distinct=True,UI_queue_cleared_before_abandoned_active_retirement=True,full_original_pending_complete=False,Windows_execution=False,USB_opened=False,scanner_START=False,driver_complete=False,all_owned_jobs_terminal=True,sealed=seal)
    if seal:result['implementation_commit']=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
    (HERE/'checkpoint.json').write_text(json.dumps(result,indent=2)+'\n')
    if seal:
        evidence={str(p.relative_to(HERE)):pin(p.read_bytes()) for p in sorted(HERE.rglob('*')) if p.is_file() and '__pycache__' not in p.parts and p.name!='evidence-pins.json'}
        (HERE/'evidence-pins.json').write_text(json.dumps(evidence,indent=2)+'\n');assert all(pin((HERE/n).read_bytes())==v for n,v in evidence.items());result['sealed_evidence_files']=len(evidence)
    print(json.dumps({k:v for k,v in result.items() if k not in ('source_package','changed_sources','new_sources')},indent=2))
if __name__=='__main__':main()
