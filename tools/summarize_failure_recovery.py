#!/usr/bin/env python3
"""Check final C exports, preserve first-pass counts, and verify original hashes."""
from pathlib import Path
import datetime
import hashlib
import json

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/'analysis/full-driver/recovery-20261104'
FINALS = [
    ('HPM1210GC.dll-14c-346efc7fba','1004523d','final-hpmgc','hpmgc-unlocked'),
    ('Ltwvc15u.dll-14c-8a58f8418e','10074db0','final-ltwvc','ltwvc-prototypes-proto-b-only-typed-vec-no-tree'),
    ('WdfCoInstaller01009.dll-14c-7a6bf1f950','0200c509','final-wdf','wdf-prototypes-inline-cookie-typed-locals'),
]


def main():
    originals = json.loads((OUT/'original-hashes.json').read_text())
    for item in originals:
        actual = hashlib.sha256((ROOT/item['path']).read_bytes()).hexdigest()
        assert actual==item['sha256'], 'Original changed: '+item['path']
    records = []
    for group,address,folder,previous in FINALS:
        dest = OUT/folder
        result = dict(line.split('=',1) for line in (dest/'result.txt').read_text().splitlines() if '=' in line)
        assert result['completed']=='true' and result['has_c']=='true' and int(result['c_chars'])>500
        c = (dest/'pseudocode.c').read_bytes()
        assert b'/* FAILED:' not in c
        assert c==(OUT/previous/'pseudocode.c').read_bytes(), 'Repeat differs: '+folder
        records.append({'group':group,'function':address,'path':str((dest/'pseudocode.c').relative_to(ROOT)),
                        'pseudocode_sha256':hashlib.sha256(c).hexdigest(),
                        'result':result,'repeat_output_identical':True})
    original_counts = json.loads((ROOT/'analysis/full-driver/progress.json').read_text())['totals']
    assert original_counts['failed']==3
    loader = json.loads((OUT/'loader-verification.json').read_text())
    assert loader['passed']
    report = {
        'time':datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8))).isoformat(),
        'scope':'Previously failed functions in the acquired 2012 CAB; static recovery only',
        'original_files_checked':len(originals),'original_hashes_unchanged':True,
        'first_pass_counts':original_counts,
        'recovered_failed_functions':len(records),
        'combined_decompiled':original_counts['decompiled']+len(records),
        'remaining_of_original_three_failures':0,
        'semantically_verified_complete_functions':False,
        'vendor_code_executed':False,'printer_contacted':False,
        'functions':records,'loader_verification':loader,
    }
    (OUT/'summary.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2))


if __name__=='__main__':
    main()
