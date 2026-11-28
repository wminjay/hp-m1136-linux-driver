"""Read-only seal verification, including explicitly bounded native evidence."""
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def pin(data):
    return dict(bytes=len(data), sha256=hashlib.sha256(data).hexdigest())


def main():
    checkpoint = json.loads((HERE/'checkpoint.json').read_text())
    for name, wanted in checkpoint['manifests'].items():
        assert pin((HERE/name).read_bytes()) == wanted, name
    sources = json.loads((HERE/'current-source-pins.json').read_text())
    for name, digest in sources.items():
        assert hashlib.sha256((ROOT/name).read_bytes()).hexdigest() == digest, name
    evidence = json.loads((HERE/'evidence-pins.json').read_text())
    for name, wanted in evidence.items():
        assert pin((HERE/name).read_bytes()) == wanted, name
    baseline = json.loads((HERE/'baseline.json').read_text())
    audit = json.loads((HERE/'audit-result.json').read_text())
    changed = set(audit['changed_existing'])
    for name, digest in baseline['sources'].items():
        path = HERE/'before'/name if name in changed else ROOT/name
        assert hashlib.sha256(path.read_bytes()).hexdigest() == digest, name
    old = ROOT/baseline['previous_stage']
    old_pins = json.loads((old/'evidence-pins.json').read_text())
    for name, wanted in old_pins.items():
        assert pin((old/name).read_bytes()) == wanted, name
    native = json.loads((HERE/'native-final-observation.json').read_text())
    assert native['TWAIN_UI_exit'] == 0 and native['TWAIN_UI_result']['flows'] == 12
    assert native['TWAIN_UI_result']['pages'] == 36 and native['WIA_ABI_exit'] == 2
    assert not native['installed_Windows'] and not native['physical_scan']
    delivery = json.loads((HERE/'delivery-result.json').read_text())
    assert pin((ROOT/delivery['archive']).read_bytes()) == delivery['archive_pin']
    assert len(audit['artifacts']) == 6 and delivery['isolated_methods'] == 1
    license_stop = json.loads((HERE/'license-stop.json').read_text())
    assert not license_stop['accept_checkbox'] and not license_stop['confirmation_received']
    print(json.dumps(dict(result='PASS-sealed-native-WinPE-increment', sources=len(sources),
        evidence_files=len(evidence), previous_evidence_files=len(old_pins),
        native_x64_flows=12, native_pages=36, WIA_loaded=False, x86_native=False,
        Windows_installed=False, license_approval='pending', driver_complete=False)))


if __name__ == '__main__':
    main()
