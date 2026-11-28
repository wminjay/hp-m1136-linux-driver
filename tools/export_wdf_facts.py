#!/usr/bin/env python3
"""Extract literal/interface facts from the acquired WDF PE; never execute it."""
import hashlib
import json
from pathlib import Path
import struct
import pefile

ROOT = Path(__file__).resolve().parents[1]


def main():
    path = ROOT/'extracted/catalog/x32/WdfCoInstaller01009.dll'
    pe = pefile.PE(str(path)); base = pe.OPTIONAL_HEADER.ImageBase
    expected = {0x02005a00:'%s',0x02005a58:'00%s',0x02005a64:'0%s',
                0x020061d0:'wdf',0x020061d8:'000',0x02003650:'%s%s%s',
                0x02006100:'\\system32\\drivers\\'}
    facts = {}
    for address,text in expected.items():
        raw = pe.get_data(address-base,200)
        end = next(i for i in range(0,len(raw)-1,2) if raw[i:i+2]==b'\0\0')
        actual = raw[:end].decode('utf-16le')
        assert actual==text,(hex(address),actual,text)
        facts[hex(address)] = actual
    imports = {i.address:i.name.decode() for d in pe.DIRECTORY_ENTRY_IMPORT for i in d.imports if i.name}
    selected = {}
    for address,name in ((0x020011a0,'_ultow'),(0x020010e8,'GetWindowsDirectoryW'),(0x020010fc,'GetLastError')):
        assert imports[address]==name,(hex(address),imports.get(address))
        selected[hex(address)] = name
    version = struct.unpack('<III',pe.get_data(0x02010000-base,12))
    assert version==(1,9,7600)
    result = {'source':str(path.relative_to(ROOT)), 'source_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),
              'module_version_dwords':version,'version_string_uses':'major and minor only; not build',
              'utf16_literals':facts,'import_slots':selected,
              'evidence_level':'PE literal/import facts plus separately reviewed assembly; not runtime equivalence'}
    target = ROOT/'analysis/reimplementation/wdf-facts.json'
    target.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2))


if __name__=='__main__':
    main()
