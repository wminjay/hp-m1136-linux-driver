"""Structural PE/ABI audit only; never execute or install a kernel binary."""
from pathlib import Path
import hashlib
import json
import re
import struct
import sys
from collections import Counter
import capstone
import pefile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def audit(work):
    path = work / 'm1136_ews_candidate.sys'
    blob = path.read_bytes()
    pe = pefile.PE(data=blob)
    result = json.loads((work / 'build-result.json').read_text())
    assert result['binary'] == dict(bytes=len(blob), sha256=hashlib.sha256(blob).hexdigest())
    assert result['source_sha256'] == hashlib.sha256((work / 'ews.c').read_bytes()).hexdigest()
    assert all(c['wait'] == 0 for c in result['commands'])
    assert not (work / 'analyze.stderr').read_bytes()
    assert pe.FILE_HEADER.Machine == 0x8664
    o = pe.OPTIONAL_HEADER
    assert o.Subsystem == 1 and o.MajorSubsystemVersion == o.MajorOperatingSystemVersion == 10
    assert o.CheckSum and o.CheckSum == pe.generate_checksum()
    assert o.DATA_DIRECTORY[5].Size and not o.DATA_DIRECTORY[4].Size  # relocation, unsigned
    assert o.DllCharacteristics & 0x160 == 0x160  # ASLR, high entropy, NX
    assert not any(s.Characteristics & 0xa0000000 == 0xa0000000 for s in pe.sections)
    imports = {d.dll.decode(): [i.name.decode() for i in d.imports] for d in pe.DIRECTORY_ENTRY_IMPORT}
    assert set(imports) == {'ntoskrnl.exe', 'WDFLDR.SYS'}
    assert set(imports['WDFLDR.SYS']) == {'WdfLdrQueryInterface', 'WdfVersionBind',
        'WdfVersionBindClass', 'WdfVersionUnbind', 'WdfVersionUnbindClass'}
    m = (work / 'driver.map').read_text()
    def symbol(name):
        match = re.search(r'^\s+\S+\s+' + re.escape(name) + r'\s+([0-9a-fA-F]{16})\s', m, re.M)
        assert match, name
        return int(match[1], 16) - o.ImageBase
    bind = pe.get_data(symbol('WdfBindInfo'), 48)
    assert struct.unpack_from('<I', bind)[0] == 48
    assert struct.unpack_from('<4I', bind, 16) == (1, 15, 0, 444)
    assert struct.unpack_from('<Q', bind, 32)[0] == o.ImageBase + symbol('WdfFunctions_01015')
    assert o.AddressOfEntryPoint == symbol('FxDriverEntry')
    cookie = pe.DIRECTORY_ENTRY_LOAD_CONFIG.struct.SecurityCookie
    assert cookie == o.ImageBase + symbol('__security_cookie')
    unwind = [(e.struct.BeginAddress, e.struct.EndAddress) for e in pe.DIRECTORY_ENTRY_EXCEPTION]
    assert unwind == sorted(unwind)
    assert all(a < b <= o.SizeOfImage for a, b in unwind)
    for e in pe.DIRECTORY_ENTRY_EXCEPTION:
        assert e.unwindinfo.Version in (1, 2)
    functions = {n: int(a, 16) - o.ImageBase for n, a in re.findall(
        r'^\s+\S+\s+(Ews\S+|DriverEntry)\s+([0-9a-fA-F]{16})\s+ews.obj', m, re.M)}
    covered, leaves = {}, {}
    decoder = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_64)
    for name, rva in functions.items():
        if any(a <= rva < b for a, b in unwind):
            assert next(e.unwindinfo.Version for e in pe.DIRECTORY_ENTRY_EXCEPTION
                        if e.struct.BeginAddress <= rva < e.struct.EndAddress) == 1
            covered[name] = rva
            continue
        instructions = []
        for ins in decoder.disasm(pe.get_data(rva, 64), o.ImageBase + rva):
            if name == 'EwsControlStop' and ins.mnemonic == 'ret' and not instructions:
                instructions.append('ret')
                break
            assert ins.mnemonic in ('mov', 'xor', 'jmp'), (name, ins.mnemonic, ins.op_str)
            assert all(reg not in ins.op_str for reg in ('rsp', 'rbp', 'rbx', 'rsi', 'rdi', 'r12', 'r13', 'r14', 'r15'))
            instructions.append(ins.mnemonic + ' ' + ins.op_str)
            if ins.mnemonic == 'jmp': break
        else: raise AssertionError('No leaf tail jump: ' + name)
        leaves[name] = dict(rva=rva, instructions=instructions)
    assert set(leaves) == {'EwsRead', 'EwsWrite', 'EwsStop', 'EwsControlStop'}
    return dict(result='structural-only-not-kernel-validation', binary=result['binary'],
                imports=imports, checksum=o.CheckSum, kmdf=[1, 15, 0], function_count=444,
                unwind_records=len(unwind), unwind_versions=dict(Counter(e.unwindinfo.Version for e in pe.DIRECTORY_ENTRY_EXCEPTION)),
                covered_source_functions=covered, leaf_source_functions=leaves,
                kernel_loads=0, windows_executions=0, usb_transfers=0, signed=False, driver_complete=False)


if __name__ == '__main__':
    work = Path(sys.argv[1]).resolve()
    data = audit(work)
    (work / 'structural-audit.json').write_text(json.dumps(data, indent=2) + '\n')
    print(json.dumps(data))
