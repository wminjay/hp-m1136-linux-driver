"""Pin this native-transfer revision and inspect PE metadata without executing it."""
from pathlib import Path
import hashlib
import json
import capstone
import pefile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def inspect(directory, name, allowed):
    build = json.loads((directory/'build-result.json').read_text())
    for filename, pin in build['sources'].items():
        assert sha(directory/filename) == sha(ROOT/'driver_reimplementation/native'/filename) == pin
    path = directory/name
    assert sha(path) == build['sha256']
    pe = pefile.PE(str(path))
    assert pe.FILE_HEADER.Machine == 0x14c and pe.OPTIONAL_HEADER.Magic == 0x10b
    assert pe.FILE_HEADER.Characteristics & 0x2000
    exports = [(symbol.name.decode(), symbol.ordinal) for symbol in pe.DIRECTORY_ENTRY_EXPORT.symbols]
    assert exports == [('DS_Entry', 1)]
    assert not any(section.Characteristics & 0xa0000000 == 0xa0000000 for section in pe.sections)
    assert pe.OPTIONAL_HEADER.AddressOfEntryPoint == 0
    assert pe.OPTIONAL_HEADER.DATA_DIRECTORY[9].Size == pe.OPTIONAL_HEADER.DATA_DIRECTORY[13].Size == 0
    imports = {item.dll.decode(): [function.name.decode() for function in item.imports] for item in pe.DIRECTORY_ENTRY_IMPORT}
    assert set(imports) == allowed
    symbol = pe.DIRECTORY_ENTRY_EXPORT.symbols[0]
    decoder = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)
    lines = []
    for instruction in decoder.disasm(pe.get_data(symbol.address, 2048), pe.OPTIONAL_HEADER.ImageBase+symbol.address):
        lines.append(f'{instruction.address:08x} {instruction.mnemonic} {instruction.op_str}')
        if instruction.mnemonic.startswith('ret'):
            assert instruction.mnemonic == 'ret' and instruction.op_str == '0x14'
            break
    else:
        raise AssertionError('Missing stdcall epilogue')
    (directory/'DS_Entry-prefix.asm').write_text('\n'.join(lines)+'\n')
    result = dict(result='current-source-x86-pe-static-checks-passed', bytes=path.stat().st_size, sha256=sha(path),
                  exports=exports, imports=imports, entry_epilogue='ret 0x14', source_pins_match=True,
                  tls_bytes=0, delay_import_bytes=0, writable_executable_sections=0, automatic_entry=0,
                  pe_executions=0, physical_scan_executed=False, driver_complete=False)
    (directory/'static-verification.json').write_text(json.dumps(result, indent=2)+'\n')
    return result


def main():
    host_dir = HERE/'validation-20261126-142623'
    host = json.loads((host_dir/'result.json').read_text())
    assert host['exit_code'] == 0 and host['python_tests'] == 15
    for name, pin in host['sources'].items():
        assert sha(ROOT/name) == pin
    pi_dirs = []
    for candidate in (HERE/'pi-validation').iterdir():
        if not (candidate/'ssh-result.json').is_file():
            continue
        parsed = json.loads((candidate/'ssh.stdout').read_text())
        if all(sha(ROOT/name) == pin for name, pin in parsed['source_pins'].items()):
            pi_dirs.append(candidate)
    assert len(pi_dirs) == 1
    pi_dir = pi_dirs[0]
    pi = json.loads((pi_dir/'ssh.stdout').read_text())
    assert json.loads((pi_dir/'ssh-result.json').read_text())['ssh_wait'] == 0
    assert (pi['native_groups'], pi['settings_groups'], pi['legacy_groups'], pi['file_scenarios'], pi['bound_scenarios'], pi['pointer_bytes']) == (12, 12, 12, 15, 14, 4)
    assert len(pi['commands']) == 37 and all(row['wait'] == 0 for row in pi['commands'])
    for name, pin in pi['source_pins'].items():
        assert sha(ROOT/name) == pin
    assert json.loads((HERE/'header-oracle/result.json').read_text())['exit_code'] == 0
    bound = inspect(HERE/'windows-x86', 'm1136_twain_capture_partial.ds', {'KERNEL32.dll', 'USER32.dll', 'SETUPAPI.dll'})
    fixed = inspect(HERE/'unbound-x86', 'm1136_twain_partial.ds', {'KERNEL32.dll', 'USER32.dll'})
    build = json.loads((HERE/'unbound-x86/build-result.json').read_text())
    assert sha(HERE/'unbound-x86/test-twain-x86.exe') == build['client']['sha256']
    assert (HERE/'unbound-x86/test_twain_windows.c').read_bytes() == (ROOT/'test_twain_windows.c').read_bytes()
    result = dict(result='file-transfer-host-pi-source-pins-and-pe-checks-passed', host=str(host_dir.relative_to(HERE)),
                  pi=str(pi_dir.relative_to(HERE)), host_sources_match=True, pi_sources_match=True,
                  bound_bytes=bound['bytes'], bound_sha256=bound['sha256'], fixed_bytes=fixed['bytes'], fixed_sha256=fixed['sha256'],
                  pe_executions=0, physical_scan_executed=False, driver_complete=False)
    (HERE/'revision-verification.json').write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps(result))


if __name__ == '__main__':
    main()
