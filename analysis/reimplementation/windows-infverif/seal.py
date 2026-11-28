"""Seal this new phase once, after its source commit exists."""
import hashlib
import json
from pathlib import Path
import subprocess
from verify import pin, verify_inputs

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]


def main():
    assert not (HERE/'checkpoint.json').exists(),'Phase already sealed'
    assert not subprocess.check_output(['git','status','--porcelain'],cwd=ROOT),'Commit source first'
    audit=verify_inputs()
    (HERE/'audit-result.json').write_text(json.dumps(audit,indent=2)+'\n')
    paths=subprocess.check_output(['git','ls-files','-z'],cwd=ROOT).decode().split('\0')
    sources={n:hashlib.sha256((ROOT/n).read_bytes()).hexdigest() for n in sorted(paths) if n}
    (HERE/'current-source-pins.json').write_text(json.dumps(sources,indent=2)+'\n')
    excluded={'checkpoint.json','current-source-pins.json','evidence-pins.json'}
    evidence={str(p.relative_to(HERE)):pin(p.read_bytes()) for p in sorted(HERE.rglob('*'))
        if p.is_file() and p.name not in excluded and '__pycache__' not in p.parts}
    assert not any(n.endswith('infverif.exe') for n in evidence)
    (HERE/'evidence-pins.json').write_text(json.dumps(evidence,indent=2)+'\n')
    commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT).decode().strip()
    checkpoint=dict(implementation_commit=commit,sources=len(sources),evidence_files=len(evidence),
        manifests={n:pin((HERE/n).read_bytes()) for n in ('current-source-pins.json','evidence-pins.json')},
        **audit)
    (HERE/'checkpoint.json').write_text(json.dumps(checkpoint,indent=2)+'\n')
    print(json.dumps(checkpoint,indent=2))


if __name__=='__main__':
    main()
