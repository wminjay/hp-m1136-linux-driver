"""Read-only source/evidence seal verification; no PE or device execution."""
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def pin(data):
    return dict(bytes=len(data), sha256=hashlib.sha256(data).hexdigest())


def main():
    checkpoint = json.loads((HERE/'checkpoint.json').read_text())
    for name in ('current-source-pins.json', 'evidence-pins.json'):
        assert pin((HERE/name).read_bytes()) == checkpoint['manifests'][name], name
    sources = json.loads((HERE/'current-source-pins.json').read_text())
    for name, digest in sources.items():
        assert hashlib.sha256((ROOT/name).read_bytes()).hexdigest() == digest, name
    evidence = json.loads((HERE/'evidence-pins.json').read_text())
    for name, expected in evidence.items():
        assert pin((HERE/name).read_bytes()) == expected, name
    baseline = json.loads((HERE/'baseline.json').read_text())
    for name, digest in baseline['sources'].items():
        assert hashlib.sha256((ROOT/name).read_bytes()).hexdigest() == digest, name
    previous = ROOT/baseline['previous_stage']
    previous_pins = json.loads((previous/'evidence-pins.json').read_text())
    assert hashlib.sha256((previous/'evidence-pins.json').read_bytes()).hexdigest() == baseline['previous_seal']
    for name, expected in previous_pins.items():
        assert pin((previous/name).read_bytes()) == expected, name
    delivery = json.loads((HERE/'delivery-result.json').read_text())
    for name, expected in (('source_archive', 'source_pin'), ('run_archive', 'run_pin')):
        assert pin((ROOT/delivery[name]).read_bytes()) == delivery[expected]
    assert delivery['PE_executions'] == 0
    print(json.dumps(dict(result='PASS-sealed-not-native-executed', current_sources=len(sources),
                          evidence_files=len(evidence), previous_sources=len(baseline['sources']),
                          previous_evidence_files=len(previous_pins), PE_executions=0)))


if __name__ == '__main__':
    main()
