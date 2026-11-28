"""Seal the qualified live publication stage, retaining all full-driver gates."""
from pathlib import Path
import hashlib, json, subprocess
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
def read(p): return json.loads(p.read_bytes())
def pin(raw): return dict(bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest())
def main():
    assert not (HERE / 'evidence-pins.json').exists(), 'sealed evidence is immutable'
    baseline = read(HERE / 'baseline.json')['sources']
    current = read(HERE / 'current-source-pins.json')
    assert (len(baseline), len(current)) == (753, 757)
    changed = {n for n in baseline if baseline[n] != current[n]}
    added = set(current) - set(baseline)
    assert changed == {'GOAL.md', 'driver_reimplementation/native/twain_core.c', 'driver_reimplementation/native/twain_core.h'}
    assert added == {'driver_reimplementation/native/twain_publication.c', 'driver_reimplementation/native/twain_publication.h', 'test_twain_live.c', 'test_twain_live.py'}
    for n, v in current.items():
        assert pin((ROOT / n).read_bytes())['sha256'] == v, n
        saved = HERE / ('tested-revision' if n in changed | added else 'before') / n
        assert pin(saved.read_bytes())['sha256'] == v, n
    for n, v in baseline.items(): assert pin((HERE / 'before' / n).read_bytes())['sha256'] == v, n
    old = HERE.parent / 'scan-stream-receiver'
    previous = read(old / 'evidence-pins.json')
    assert len(previous) == 3973
    for n, v in previous.items(): assert pin((old / n).read_bytes()) == v, n
    c = read(HERE / 'checkpoint.json')
    assert c['result'] == 'PASS-live-TWAIN-publication-core-NOT-full-driver'
    assert c['initial_baseline_header_race_recovered_from_previous_sealed_archive']
    repair = read(HERE / 'baseline-repair.json')
    assert len(repair['repaired']) == 1
    for row in repair['repaired']:
        assert row['expected'] == baseline[row['path']]
        assert pin((HERE / 'baseline-initial-race' / row['path']).read_bytes())['sha256'] == row['actual']
    assert (c['PE_calls'], c['PE_normal_flows'], c['Pi_commands'], c['Pi_ELFs'], c['Pi_ssh_wait']) == (3372, 160, 74, 3, 0)
    assert read(HERE / 'terminal-Pi-observation.json')['own_live_processes'] == []
    assert not c['actual_Win32_capture_stream_registered'] and not c['actual_Win32_async_stream_registered'] and not c['driver_complete']
    d = read(HERE / 'source-rebuild-result.json')
    assert (d['files'], d['isolated_tests']) == (317, 137) and pin((ROOT / d['path']).read_bytes()) == d['archive']
    assert (ROOT / d['run_directory'] / 'source-only-rebuild/BUILD.md').read_bytes() == (HERE / 'BUILD.md').read_bytes()
    assert '整个驱动仍未完成' in (HERE / 'REPORT.md').read_text() and not read(HERE / 'remaining-gates.json')['driver_complete']
    head = subprocess.run(['git', 'rev-parse', 'HEAD'], cwd=ROOT, capture_output=True, check=True, text=True).stdout.strip()
    c.update(sealed=True, current_sources=757, changed_sources=sorted(changed), new_sources=sorted(added),
        implementation_commit=head, previous_evidence_files_preserved=3973, all_owned_jobs_terminal=True)
    (HERE / 'checkpoint.json').write_text(json.dumps(c, indent=2) + '\n')
    paths = sorted(p for p in HERE.rglob('*') if p.is_file() and '__pycache__' not in p.parts and p.name != 'evidence-pins.json')
    pins = {str(p.relative_to(HERE)): pin(p.read_bytes()) for p in paths}
    (HERE / 'evidence-pins.json').write_text(json.dumps(pins, indent=2) + '\n')
    assert all(pin((HERE / n).read_bytes()) == v for n, v in pins.items())
    print(json.dumps(dict(result='PASS-live-TWAIN-publication-stage-sealed-NOT-full-driver',
        sources=757, evidence_files=len(pins), previous_evidence_preserved=3973,
        implementation_commit=head, source_archive=d['archive'], isolated_methods=137,
        Pi_commands=74, Pi_ELFs=3, driver_complete=False), indent=2))
if __name__ == '__main__': main()
