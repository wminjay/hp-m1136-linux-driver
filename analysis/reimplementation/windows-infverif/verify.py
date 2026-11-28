"""Read-only verification of bounded native INF checks and unchanged history."""
import hashlib
import json
from pathlib import Path

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]


def pin(data):
    return dict(bytes=len(data),sha256=hashlib.sha256(data).hexdigest())


def verify_inputs():
    baseline=json.loads((HERE/'baseline.json').read_text())
    changed=[]
    for name,digest in baseline['sources'].items():
        if hashlib.sha256((ROOT/name).read_bytes()).hexdigest() != digest:
            changed.append(name)
            assert hashlib.sha256((HERE/'before'/name).read_bytes()).hexdigest() == digest,name
    assert set(changed)=={'GOAL.md','driver_reimplementation/WINDOWS-SCANNER.md',
        'driver_reimplementation/native/m1136wia.inf','tools/package_wia_scanner.py',
        'test_wia_installation.py'},changed
    old=ROOT/baseline['previous_stage']
    checkpoint=json.loads((old/'checkpoint.json').read_text())
    for name,wanted in checkpoint['manifests'].items():
        assert pin((old/name).read_bytes()) == wanted,name
    evidence=json.loads((old/'evidence-pins.json').read_text())
    for name,wanted in evidence.items():
        assert pin((old/name).read_bytes()) == wanted,name
    media=json.loads((HERE/'media-r2.json').read_text())
    for revision in ('r1','r2'):
        receipt=json.loads((HERE/('media-'+revision+'.json')).read_text())
        for name,wanted in receipt['payload'].items():
            if name.startswith('cases/') and name.endswith('.inf'):
                path=HERE/('payload-'+revision)/name.removeprefix('cases/')
                assert pin(path.read_bytes()) == wanted,name
        assert pin((HERE/('go-'+revision+'.cmd')).read_bytes()) == receipt['payload']['go.cmd']
    current=pin((ROOT/'driver_reimplementation/native/m1136wia.inf').read_bytes())
    assert current==media['payload']['cases/wia/m1136wia.inf']
    r1=json.loads((HERE/'native-r1-observation.json').read_text())
    final=json.loads((HERE/'native-r2-observation.json').read_text())
    assert r1['exits']['wia-h']==1627 and r1['wia_errors']==[1258]
    assert final['exits']['wia-h']==0 and not final['wia_errors']
    assert final['exits']['negative']==1627 and final['negative_errors']==[1010]
    assert final['wia_warnings']==[dict(code=2083,section='scan.events',line=45)]
    assert len(final['kernel_results'])==5
    for name,result in final['kernel_results'].items():
        assert final['exits'][name]==0 and result['result']=='INF is VALID'
        assert result['checked']==1 and not result['errors'] and not result['warnings']
    assert not final['Windows_installed'] and not final['physical_scan']
    assert final['drivers_installed']==final['catalogs_generated']==final['kernel_loads']==0
    delivery=json.loads((HERE/'delivery-result.json').read_text())
    for key in ('source','candidate'):
        assert pin((ROOT/delivery[key+'_archive']).read_bytes())==delivery[key+'_pin']
    assert delivery['isolated_installation_tests']==6 and delivery['C_rebuilds']==0
    package=json.loads((HERE/'delivery-01/candidate-current/result.json').read_text())
    assert package['files']['m1136wia.inf']==current
    vm=json.loads((HERE/'vm-final-observation.json').read_text())
    assert not vm['accept_checkbox'] and not vm['Next_enabled'] and not vm['confirmation_received']
    return dict(changed_existing=sorted(changed),previous_evidence_files=len(evidence),
        native_valid_INFs=6,negative_controls=1,WIA_warnings=1,Windows_installs=0,
        catalogs_generated=0,driver_complete=False)


def main():
    checkpoint=json.loads((HERE/'checkpoint.json').read_text())
    for name,wanted in checkpoint['manifests'].items():
        assert pin((HERE/name).read_bytes())==wanted,name
    sources=json.loads((HERE/'current-source-pins.json').read_text())
    for name,digest in sources.items():
        assert hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==digest,name
    evidence=json.loads((HERE/'evidence-pins.json').read_text())
    for name,wanted in evidence.items():
        assert pin((HERE/name).read_bytes())==wanted,name
    print(json.dumps(dict(result='PASS-sealed-native-InfVerif-increment',
        sources=len(sources),evidence_files=len(evidence),**verify_inputs())))


if __name__=='__main__':
    main()
