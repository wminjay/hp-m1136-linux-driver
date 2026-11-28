"""Read-only final seal audit. No PE, installation, USB or service operations."""
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def pin(data):
    return dict(bytes=len(data), sha256=hashlib.sha256(data).hexdigest())


def main():
    checkpoint = json.loads((HERE/'checkpoint.json').read_text())
    for name, expected in checkpoint['manifests'].items():
        assert pin((HERE/name).read_bytes()) == expected, name
    sources = json.loads((HERE/'current-source-pins.json').read_text())
    for name, digest in sources.items():
        assert hashlib.sha256((ROOT/name).read_bytes()).hexdigest() == digest, name
    evidence = json.loads((HERE/'evidence-pins.json').read_text())
    for name, expected in evidence.items():
        assert pin((HERE/name).read_bytes()) == expected, name
    baseline = json.loads((HERE/'baseline.json').read_text())
    audit = json.loads((HERE/'audit-result.json').read_text())
    changed = set(audit['changed_previous_sources'])
    for name, digest in baseline['sources'].items():
        path = HERE/'before'/name if name in changed else ROOT/name
        assert hashlib.sha256(path.read_bytes()).hexdigest() == digest, name
    previous = ROOT/baseline['previous_stage']
    old = json.loads((previous/'evidence-pins.json').read_text())
    for name, expected in old.items():
        assert pin((previous/name).read_bytes()) == expected, name
    delivery = json.loads((HERE/'delivery-result.json').read_text())
    for path, expected in (('source_archive', 'source_pin'), ('candidate_archive', 'candidate_pin')):
        assert pin((ROOT/delivery[path]).read_bytes()) == delivery[expected]
    pi = json.loads((HERE/'pi-verified.json').read_text())
    assert pi['ssh_wait'] == 0 and pi['commands'] == 125 and pi['independent_images'] == 46
    assert audit['PE_executions'] == delivery['PE_executions'] == pi['pe_executions'] == 0
    assert not audit['WDK_INF_verified'] and not audit['signed'] and not audit['Windows_installs']
    print(json.dumps(dict(result='PASS-sealed-WIA-installation-candidate', sources=len(sources),
        evidence_files=len(evidence), previous_evidence_files=len(old), host_methods=8,
        Pi_commands=pi['commands'], PE_executions=0, Windows_installs=0, driver_complete=False)))


if __name__ == '__main__':
    main()
