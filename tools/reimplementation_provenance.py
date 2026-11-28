"""Read-only provenance replay across explicitly recorded source revisions."""
import hashlib
import json
from pathlib import Path

STAGES=('validation.json','scan-core-20261104/validation.json','scan-rows/validation.json',
        'scan-session/validation.json','scan-transport/validation.json','scan-bridge/validation.json')


def digest(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def previous_sources(root):
    latest={}; history={}; transitions=[]
    for stage in STAGES:
        path=root/'analysis/reimplementation'/stage
        report=json.loads(path.read_text())
        history[str(path.relative_to(root))]=digest(path)
        changes=report.get('intentional_revisions',{})
        for name,change in changes.items():
            assert latest.get(name)==change['previous_sha256'],(stage,name,'unexplained old version')
            assert report['source_hashes'][name]==change['current_sha256'],(stage,name,'wrong new version')
            assert digest(root/change['previous_snapshot'])==change['previous_sha256'],(stage,name,'snapshot')
        for name,expected in report['source_hashes'].items():
            if name in latest and latest[name]!=expected:
                assert name in changes,(stage,name,'unrecorded source transition')
                transitions.append({'stage':stage,'path':name,'old':latest[name],'new':expected})
            latest[name]=expected
    return latest,history,transitions


def originals(root):
    result={}
    for name in ('analysis/full-driver/recovery-20261104/original-hashes.json',
                 'analysis/reimplementation/scan-core-20261104/original-hashes.json'):
        for item in json.loads((root/name).read_text()):
            assert result.setdefault(item['path'],item['sha256'])==item['sha256']
    return result
