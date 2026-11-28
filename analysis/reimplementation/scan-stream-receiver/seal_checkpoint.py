"""Preserve raw stream qualification; keep the complete driver goal open."""
from pathlib import Path
import hashlib,json,zipfile
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def pin(raw):return dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
def read(p):return json.loads(p.read_bytes())
def main():
    assert not (HERE/'evidence-pins.json').exists(),'sealed evidence is immutable'
    baseline=read(HERE/'baseline.json')['sources'];current=read(HERE/'current-source-pins.json');assert (len(baseline),len(current))==(751,753)
    changed={n for n in baseline if current[n]!=baseline[n]};new=set(current)-set(baseline)
    assert len(changed)==6 and new=={'test_scanner_stream.c','test_scanner_stream.py'}
    for n,v in current.items():
        assert pin((ROOT/n).read_bytes())['sha256']==v,n
        saved=HERE/'tested-revision'/n if n in changed|new else HERE/'before'/n
        assert pin(saved.read_bytes())['sha256']==v,n
    for n,v in baseline.items():assert pin((HERE/'before'/n).read_bytes())['sha256']==v,n
    old=HERE.parent/'scan-pending-transfers';evidence=read(old/'evidence-pins.json');assert len(evidence)==5473
    for n,v in evidence.items():assert pin((old/n).read_bytes())==v,n
    c=read(HERE/'checkpoint.json');assert c['result']=='PASS-current-raw-stream-components' and c['PE_calls']==1418 and c['PE_flows']==46
    assert len(c['Pi'])==1 and (c['Pi'][0]['commands'],c['Pi'][0]['ELFs'],c['Pi'][0]['ssh_wait'])==(94,4,0)
    assert read(HERE/'terminal-Pi-observation.json')['own_live_processes']==[]
    assert c['source_archive']['isolated_methods']==135 and not c['TWAIN_live_multi_image_publication_connected'] and not c['driver_complete']
    d=read(HERE/'source-rebuild-result.json');assert (d['files'],d['isolated_tests'])==(313,135) and pin((ROOT/d['path']).read_bytes())==d['archive']
    for row in d['builds']:
        assert row['PE_byte_identical'] and row['source_pins_match'];label=row['kind']+'-'+row['arch']
        for n,v in row['artifacts'].items():assert pin((HERE/'source-rebuild-builds'/label/n).read_bytes())==v==pin((HERE/'windows'/label/n).read_bytes())
    with zipfile.ZipFile(ROOT/d['path']) as z:
        pins=json.loads(z.read('SOURCE-PINS.json'));assert len(pins)==312 and len(z.namelist())==313
        for n,v in pins.items():assert pin(z.read(n))==v==pin((HERE/'source-only-rebuild'/n).read_bytes()),n
    assert '整个驱动仍未完成' in (HERE/'REPORT.md').read_text() and read(HERE/'remaining-gates.json')['driver_complete'] is False
    c.update(sealed=True,current_sources=753,changed_sources=sorted(changed),new_sources=sorted(new),previous_evidence_files_preserved=5473,all_owned_jobs_terminal=True)
    (HERE/'checkpoint.json').write_text(json.dumps(c,indent=2)+'\n')
    paths=sorted(p for p in HERE.rglob('*') if p.is_file() and '__pycache__' not in p.parts and p.name!='evidence-pins.json');pins={str(p.relative_to(HERE)):pin(p.read_bytes()) for p in paths}
    (HERE/'evidence-pins.json').write_text(json.dumps(pins,indent=2)+'\n');assert all(pin((HERE/n).read_bytes())==v for n,v in pins.items())
    print(json.dumps(dict(result='PASS-raw-stream-receiver-stage-sealed-NOT-full-driver',sources=753,evidence_files=len(pins),previous_evidence_preserved=5473,source_archive=d['archive'],isolated_methods=135,Pi_commands=94,Pi_ELFs=4,driver_complete=False),indent=2))
if __name__=='__main__':main()
