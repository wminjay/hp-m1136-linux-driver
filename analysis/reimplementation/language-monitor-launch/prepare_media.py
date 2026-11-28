"""Update task-owned future Windows probe media; never attach it to the VM."""
from pathlib import Path
import hashlib,json,subprocess
ROOT=Path(__file__).resolve().parents[3];HERE=Path(__file__).resolve().parent
def pin(raw):return dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
def main():
    lab=ROOT/'toolchain/windows-driver-lab';previous=lab/'probe-media-v3';target=lab/'probe-media-v4'
    assert target.is_dir() and not (lab/'probe-media-v4.iso').exists()
    manifest=json.loads((previous/'tests-manifest.json').read_text())
    updated=[]
    for arch in ('x86','x64'):
        label='language_monitor_factory-'+arch;group=next(r for r in manifest['cases'] if r['label']==label)
        records=[]
        for name in ('m1136_language_monitor_factory_partial.dll','test-language-monitor-factory.exe','m1136-status.exe'):
            work=HERE/'builds-release'/('gui-'+arch if name=='m1136-status.exe' else 'factory-'+arch)
            raw=(work/name).read_bytes();destination=target/'tests'/label/name
            assert destination.is_file() and destination.read_bytes()==raw
            records.append(dict(name=name,**pin(raw)))
        group['files']=records
        group['probe_scope']='entry tables and fixed sibling plan only; no child, spooler I/O or hardware'
        updated.append(label)
    manifest['automatic_status_launch_runtime_tested']=False;manifest['Windows_executions']=0
    raw=json.dumps(manifest,indent=2)+'\n'
    (target/'tests-manifest.json').write_text(raw);(HERE/'windows-probe-manifest.json').write_text(raw)
    for row in manifest['cases']:
        for f in row['files']:assert pin((target/'tests'/row['label']/f['name']).read_bytes())=={k:f[k] for k in ('bytes','sha256')}
    inputs={str(p.relative_to(target)):pin(p.read_bytes()) for p in sorted(target.rglob('*')) if p.is_file()}
    (HERE/'probe-media-v4-inputs.json').write_text(json.dumps(inputs,indent=2)+'\n')
    args=['/usr/bin/hdiutil','makehybrid','-o',str(lab/'probe-media-v4.iso'),str(target),'-iso','-joliet','-default-volume-name','M1136PROBES']
    r=subprocess.run(args,capture_output=True,timeout=120)
    (HERE/'probe-iso.stdout').write_bytes(r.stdout);(HERE/'probe-iso.stderr').write_bytes(r.stderr)
    assert r.returncode==0,r.stderr.decode()
    result=dict(argv=args,wait=r.returncode,path=str((lab/'probe-media-v4.iso').relative_to(ROOT)),**pin((lab/'probe-media-v4.iso').read_bytes()),files=len(inputs),cases=len(manifest['cases']),updated_groups=updated,mounted_in_VM=False,executed_cases=0)
    (HERE/'probe-media-v4-image.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k!='argv'}))
if __name__=='__main__':main()
