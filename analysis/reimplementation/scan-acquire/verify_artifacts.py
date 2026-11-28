"""Static checks and existing-run source verification; does not execute a PE."""
from pathlib import Path
import hashlib
import json
import capstone
import pefile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    work = HERE/'windows-x86-20261126-c'
    build = json.loads((work/'build-result.json').read_text())
    for name, pin in build['sources'].items():
        assert sha(work/name) == sha(ROOT/'driver_reimplementation/native'/name) == pin
    host = json.loads((HERE/'validation-final/result.json').read_text())
    assert host['exit_code'] == 0 and host['python_tests'] == 7
    for name, pin in host['sources'].items():
        assert sha(ROOT/name) == pin
    pi_dir = HERE/'pi-validation/20261126-125518-c03241'
    pi = json.loads((pi_dir/'ssh.stdout').read_text())
    assert json.loads((pi_dir/'ssh-result.json').read_text())['ssh_wait'] == 0
    assert pi['pointer_bytes'] == 4 and pi['core_groups'] == 12 and pi['bound_scenarios'] == 6
    assert len(pi['commands']) == 9 and all(r['wait'] == 0 for r in pi['commands'])
    for name, pin in pi['source_pins'].items():
        assert sha(ROOT/name) == pin
    binary = work/'m1136_twain_capture_partial.ds'
    assert sha(binary) == build['sha256']
    pe = pefile.PE(str(binary))
    assert pe.FILE_HEADER.Machine == 0x14c and pe.OPTIONAL_HEADER.Magic == 0x10b
    exports = [(s.name.decode(), s.ordinal) for s in pe.DIRECTORY_ENTRY_EXPORT.symbols]
    assert exports == [('DS_Entry', 1)]
    imports = {d.dll.decode(): [i.name.decode() for i in d.imports] for d in pe.DIRECTORY_ENTRY_IMPORT}
    assert set(imports) == {'KERNEL32.dll', 'USER32.dll', 'SETUPAPI.dll'}
    assert {'ReadFile', 'WriteFile', 'GetOverlappedResult', 'CancelIo', 'GetTickCount', 'HeapAlloc', 'HeapFree'}.issubset(imports['KERNEL32.dll'])
    assert set(imports['USER32.dll']) == {'IsWindow', 'PostMessageW'}
    assert not any(s.Characteristics & 0xa0000000 == 0xa0000000 for s in pe.sections)
    assert pe.OPTIONAL_HEADER.AddressOfEntryPoint == 0
    assert pe.OPTIONAL_HEADER.DATA_DIRECTORY[9].Size == pe.OPTIONAL_HEADER.DATA_DIRECTORY[13].Size == 0
    symbol = pe.DIRECTORY_ENTRY_EXPORT.symbols[0]
    decoder = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)
    prefix = []
    for instruction in decoder.disasm(pe.get_data(symbol.address, 2048), pe.OPTIONAL_HEADER.ImageBase+symbol.address):
        prefix.append(f'{instruction.address:08x} {instruction.mnemonic} {instruction.op_str}')
        if instruction.mnemonic.startswith('ret'):
            assert instruction.mnemonic == 'ret' and instruction.op_str == '0x14'
            break
    else:
        raise AssertionError('Missing stdcall entry epilogue')
    (work/'DS_Entry-prefix.asm').write_text('\n'.join(prefix)+'\n')
    result = dict(result='bound-ds-static-and-current-source-checks-passed', bytes=binary.stat().st_size,
                  sha256=sha(binary), exports=exports, imports=imports, entry_epilogue='ret 0x14',
                  host_sources_match=True, pi_sources_match=True, build_sources_match=True,
                  writable_executable_sections=0, tls_bytes=0, delay_import_bytes=0,
                  acquisition_callback_connected=True, pe_executions=0, physical_scan_executed=False,
                  driver_complete=False)
    (work/'static-verification.json').write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps({k: result[k] for k in ('result', 'bytes', 'sha256', 'pe_executions', 'physical_scan_executed')}))


if __name__ == '__main__':
    main()
