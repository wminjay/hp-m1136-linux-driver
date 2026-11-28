#!/usr/bin/env python3
"""Extract interface facts for the offline implementation, not vendor code.

Selectors are transcribed from the reviewed loader control flow. Binding names,
ordinals and destination slots were separately checked against PE instructions.
GetLoadedLibraries has observable omissions; do not silently repair them.
"""
import hashlib
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
REC = ROOT/'analysis/full-driver/recovery-20261104'
# Original order; (DLL stem, primary selector, secondary selector or zero).
SELECTORS = [
    ('LTKRN',1,0), ('LTDIS',2,0), ('LTFIL',4,0),
    ('LTIMGCOR',8,1), ('LTIMGCLR',8,2), ('LTIMGSFX',8,4), ('LTIMGEFX',8,8),
    ('LTEFX',0x10,0),
    ('LTDLGCLR',0x4000000,0x20), ('LTDLGEFX',0x4000000,2),
    ('LTDLGFILE',0x4000000,4), ('LTDLGIMG',0x4000000,8),
    ('LTDLGIMGDOC',0x4000000,0x10), ('LTDLGIMGEFX',0x4000000,1),
    ('LTDLGKRN',0x4000000,0x40), ('LTDLGWEB',0x4000000,0x80),
    ('LTTWN',0x40,0), ('LTSCR',0x80,0), ('LTANN',0x100,0),
    ('LTNET',0x400,0), ('LTWEB',0x1000000,0), ('LTTMB',0x1000,0),
    ('LTLST',0x2000,0), ('LVKRN',0x4000,0), ('LVDLG',0x8000,0),
    ('LTBAR',0x10000,0), ('LTAUT',0x40000,0), ('LTCON',0x80000,0),
    ('LTTLB',0x400000,0), ('LTPNT',0x100000,0), ('LTPDG',0x800000,0),
    ('LTSGM',0x2000000,0), ('LTZMV',0x8000000,0), ('LTIMGOPT',0x10000000,0),
    ('LCMRC',0x20000000,0), ('LTIVW',0x40000000,0), ('LTCLR',0x80000000,0),
    ('LTNTF',0x200000,0),
]


def main():
    data = json.loads((REC/'loader-bindings.json').read_text())
    source = (REC/'final-ltwvc/pseudocode.c').read_text()
    verification = json.loads((REC/'loader-verification.json').read_text())
    assert verification['passed']
    specs = []
    assert len(data['libraries'])==len(SELECTORS)==38
    for index, (dll, (stem, primary, secondary)) in enumerate(zip(data['libraries'],SELECTORS)):
        assert dll['name']==stem+'15U.DLL'
        call = int(dll['call_address'],16)
        next_call = int(data['libraries'][index+1]['call_address'],16) if index+1<38 else 0x1007ca18
        bindings = [s for s in data['symbols'] if call < int(s['call_address'],16) < next_call]
        assert bindings
        prefix = source[:source.index('L"'+dll['name']+'"')]
        counter, handle = re.findall(r'\(DAT_([0-9a-f]+) = DAT_\1 \+ 1, (m_h\w+) ==',prefix)[-1]
        specs.append({
            'name':dll['name'],'handle_slot':handle,'counter_address':'0x'+counter,
            'primary_mask':primary,'secondary_mask':secondary,
            'reported_mask':0 if stem in ('LTIMGEFX','LTNTF') else primary,
            'load_call_address':dll['call_address'],
            'present_in_acquired_package':bool(dll['present_paths']),
            'bindings':[{'slot':s['decompiled_destination'],
                         'source_handle':s['decompiled_module_handle'],
                         'export':s['ordinal'] if s['ordinal'] is not None else s['name']}
                        for s in bindings],
        })
    assert sum(len(s['bindings']) for s in specs)==1603
    result = {
        'schema':1,
        'source_sha256':hashlib.sha256((ROOT/'extracted/support/Ltwvc15u.dll').read_bytes()).hexdigest(),
        'binding_evidence_sha256':hashlib.sha256((REC/'loader-bindings.json').read_bytes()).hexdigest(),
        'load_entry':'0x10074db0','report_entry':'0x1007f770',
        'report_only_handles':{'m_hLDKrnDll':0x20000},
        'libraries':specs,
    }
    target = ROOT/'driver_reimplementation/data/loader_manifest.json'
    target.parent.mkdir(parents=True,exist_ok=True)
    target.write_text(json.dumps(result,indent=2)+'\n')
    print(f'{target}: {len(specs)} libraries, 1603 bindings; interface data only')


if __name__=='__main__':
    main()
