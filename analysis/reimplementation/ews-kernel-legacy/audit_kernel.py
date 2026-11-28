"""SPDX-License-Identifier: MIT. Structural audit; never load a driver."""
from pathlib import Path
import hashlib
import json
import re
import struct
import sys
import capstone
import pefile

CALLBACK_BYTES = dict(EwsRequestCleanup=4, EwsCaller=8, EwsFileCreate=12,
    EwsFileCleanup=4, EwsWaitCanceled=8, EwsInterrupt=16, EwsReaderFailed=12,
    EwsPrepare=12, EwsRelease=8, EwsD0Entry=8, EwsD0Exit=8,
    EwsTransferComplete=16, EwsRead=12, EwsWrite=12, EwsStop=12,
    EwsControlStop=12, EwsMaintenance=4, EwsControl=20, EwsAdd=8,
    DriverEntry=8, EwsSignal=8, EwsTransfer=16)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def audit(work):
    manifest = json.loads((work/'build-result.json').read_text())
    x86 = manifest['architecture'] == 'x86'
    legacy = manifest['minimum_windows'] == '7'
    minor = 9 if legacy else 15
    functions = 396 if legacy else 444
    path = work/'m1136_ews_candidate.sys'
    blob = path.read_bytes()
    assert manifest['binary'] == dict(bytes=len(blob), sha256=sha(path))
    assert manifest['source_sha256'] == sha(work/'ews.c')
    assert all(row['wait'] == 0 for row in manifest['commands'])
    assert not (work/'analyze.stderr').read_bytes()
    for name, pin in manifest['inputs'].items():
        assert sha(Path(name)) == pin, name
    pe = pefile.PE(data=blob)
    opt = pe.OPTIONAL_HEADER
    assert pe.FILE_HEADER.Machine == (0x14c if x86 else 0x8664)
    assert opt.Magic == (0x10b if x86 else 0x20b) and opt.Subsystem == 1
    assert (opt.MajorSubsystemVersion, opt.MinorSubsystemVersion) == ((6, 1) if legacy else (10, 0))
    assert (opt.MajorOperatingSystemVersion, opt.MinorOperatingSystemVersion) == ((6, 1) if legacy else (10, 0))
    assert opt.CheckSum == pe.generate_checksum() and opt.CheckSum != 0
    assert opt.DATA_DIRECTORY[5].Size and not opt.DATA_DIRECTORY[4].Size
    assert opt.DllCharacteristics & 0x140 == 0x140
    assert not any(s.Characteristics & 0xa0000000 == 0xa0000000 for s in pe.sections)
    assert not getattr(pe, 'DIRECTORY_ENTRY_DELAY_IMPORT', None)
    imports = {d.dll.decode(): [i.name.decode() for i in d.imports] for d in pe.DIRECTORY_ENTRY_IMPORT}
    assert set(imports) == ({'ntoskrnl.exe', 'WDFLDR.SYS', 'HAL.dll'} if x86 else {'ntoskrnl.exe', 'WDFLDR.SYS'})
    if x86:
        assert imports['HAL.dll'] == ['KeGetCurrentIrql']
        assert 'IoIs32bitProcess' not in imports['ntoskrnl.exe']
    else:
        assert 'IoIs32bitProcess' in imports['ntoskrnl.exe']
    wdf_imports = {'WdfVersionBind', 'WdfVersionUnbind', 'WdfVersionBindClass', 'WdfVersionUnbindClass'}
    if manifest['kit_version'] == '10.0.26100.0':
        wdf_imports.add('WdfLdrQueryInterface')
    assert set(imports['WDFLDR.SYS']) == wdf_imports
    symbols = {name: int(address, 16)-opt.ImageBase for name, address in re.findall(
        r'^\s+\S+\s+(\S+)\s+([0-9A-Fa-f]{16})\s', (work/'driver.map').read_text(), re.M)}
    bind_symbol = '_WdfBindInfo' if x86 else 'WdfBindInfo'
    bind = pe.get_data(symbols[bind_symbol], 32 if x86 else 48)
    assert struct.unpack_from('<I', bind)[0] == (32 if x86 else 48)
    version = struct.unpack_from('<4I', bind, 8 if x86 else 16)
    assert version == (1, minor, 7600 if legacy else 0, functions)
    pointer = struct.unpack_from('<I' if x86 else '<Q', bind, 24 if x86 else 32)[0]
    table = ('_WdfFunctions' if x86 else 'WdfFunctions') + ('' if legacy else '_01015')
    assert pointer == opt.ImageBase + symbols[table]
    entry = '_FxDriverEntry@8' if x86 else 'FxDriverEntry'
    assert opt.AddressOfEntryPoint == symbols[entry]
    config = pe.DIRECTORY_ENTRY_LOAD_CONFIG.struct
    assert config.SecurityCookie == opt.ImageBase + symbols['___security_cookie' if x86 else '__security_cookie']
    decoder = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32 if x86 else capstone.CS_MODE_64)
    entry_instructions = list(decoder.disasm(pe.get_data(opt.AddressOfEntryPoint, 128),
                                           opt.ImageBase+opt.AddressOfEntryPoint))
    initializer = symbols['___security_init_cookie' if x86 else '__security_init_cookie']+opt.ImageBase
    cookie_calls = [i.address for i in entry_instructions if i.mnemonic == 'call' and i.op_str == hex(initializer)]
    assert cookie_calls, 'Framework entry must initialize the GS cookie'
    source = {}
    code_symbols = sorted({rva for rva in symbols.values() if any(
        s.Characteristics & 0x20000000 and s.VirtualAddress <= rva < s.VirtualAddress+s.Misc_VirtualSize
        for s in pe.sections)})
    unwind = getattr(pe, 'DIRECTORY_ENTRY_EXCEPTION', [])
    ranges = [(e.struct.BeginAddress, e.struct.EndAddress) for e in unwind]
    assert ranges == sorted(ranges) and all(a < b <= opt.SizeOfImage for a, b in ranges)
    for name, args in CALLBACK_BYTES.items():
        decorated = '_'+name+'@'+str(args) if x86 else name
        assert decorated in symbols, decorated
        at = symbols[decorated]
        end = next((v for v in code_symbols if v > at), opt.SizeOfImage)
        instructions = list(decoder.disasm(pe.get_data(at, min(end-at, 8192)), opt.ImageBase+at))
        assert instructions
        if x86:
            returns = [i.op_str for i in instructions if i.mnemonic == 'ret']
            assert all(int(n, 0) == args for n in returns), (name, returns)
            source[name] = dict(rva=at, decorated=decorated, observed_ret_immediates=returns)
        else:
            records = [e for e in unwind if e.struct.BeginAddress <= at < e.struct.EndAddress]
            if records:
                assert len(records) == 1 and records[0].unwindinfo.Version == 1
                source[name] = dict(rva=at, unwind=1)
            else:
                assert name in ('EwsRead', 'EwsWrite', 'EwsStop', 'EwsControlStop')
                leaf = []
                for instruction in instructions:
                    assert instruction.mnemonic in ('mov', 'xor', 'jmp', 'ret')
                    assert all(reg not in instruction.op_str for reg in ('rsp', 'rbp', 'rbx', 'rsi', 'rdi', 'r12', 'r13', 'r14', 'r15'))
                    leaf.append(instruction.mnemonic+' '+instruction.op_str)
                    if instruction.mnemonic in ('jmp', 'ret'):
                        break
                else:
                    raise AssertionError('Unbounded leaf: '+name)
                source[name] = dict(rva=at, leaf=leaf)
    if x86:
        assert opt.DllCharacteristics & 0x400  # NO_SEH; no exception handlers
        assert not config.SEHandlerCount and not config.SEHandlerTable
    else:
        assert opt.DllCharacteristics & 0x20
    inf = (work/'m1136ews.inf').read_text()
    decoration = ('NTx86' if x86 else 'NTamd64') + ('.6.1' if legacy else '.10.0')
    assert '[Models.'+decoration+']' in inf and 'Models,'+decoration in inf
    assert 'KmdfLibraryVersion=1.'+str(minor)+'\n' in inf
    assert 'USB\\VID_03F0&PID_042A&MI_01' in inf
    assert manifest['inf']['sha256'] == sha(work/'m1136ews.inf')
    return dict(result='PASS-structural-only-not-kernel-runtime', architecture=manifest['architecture'],
        minimum_windows=manifest['minimum_windows'], binary=manifest['binary'], kmdf=list(version[:3]),
        function_count=functions, imports=imports, callbacks=source, unwind_records=len(unwind),
        compiled_headers=manifest['compiled_headers'], inf_decoration=decoration,
        framework_entry_cookie_init_calls=cookie_calls,
        x86_NO_SEH=bool(opt.DllCharacteristics & 0x400), signed=False,
        kernel_loads=0, Windows_executions=0, USB_transfers=0, driver_complete=False)


if __name__ == '__main__':
    work = Path(sys.argv[1]).resolve()
    result = audit(work)
    (work/'structural-audit.json').write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps({k: v for k, v in result.items() if k not in ('callbacks', 'imports')}))
