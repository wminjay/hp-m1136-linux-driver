"""Static PE/source checks only. Does not load or execute Windows binaries."""
from pathlib import Path
import hashlib
import json
import capstone
import pefile

ROOT = Path(__file__).resolve().parents[3]
HERE = Path(__file__).resolve().parent
BUILD = HERE / 'windows-x86-20261126-c'


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def inspect(path, expected_dll):
    pe = pefile.PE(str(path))
    assert pe.FILE_HEADER.Machine == 0x14c
    assert pe.OPTIONAL_HEADER.Magic == 0x10b
    assert bool(pe.FILE_HEADER.Characteristics & 0x2000) == expected_dll
    assert not any(s.Characteristics & 0xa0000000 == 0xa0000000 for s in pe.sections)
    assert pe.OPTIONAL_HEADER.DATA_DIRECTORY[9].Size == 0  # TLS
    assert pe.OPTIONAL_HEADER.DATA_DIRECTORY[13].Size == 0  # delay imports
    imports = {d.dll.decode(): [i.name.decode() for i in d.imports]
               for d in pe.DIRECTORY_ENTRY_IMPORT}
    return pe, dict(bytes=path.stat().st_size, sha256=digest(path), machine='x86',
                    dll=expected_dll, imports=imports, writable_executable_sections=0,
                    tls_directory_bytes=0, delay_import_directory_bytes=0)


def main():
    build = json.loads((BUILD / 'build-result.json').read_text())
    for name, pin in build['sources'].items():
        assert digest(BUILD / name) == pin
        assert digest(ROOT / 'driver_reimplementation/native' / name) == pin
    assert (BUILD / 'test_twain_windows.c').read_bytes() == (ROOT / 'test_twain_windows.c').read_bytes()
    pi = json.loads((HERE / 'pi-validation/20261126-120242-728f0b/ssh.stdout').read_text())
    for name, pin in pi['source_pins'].items():
        assert digest(ROOT / name) == pin
    assert pi['compile_wait'] == pi['fixture_wait'] == 0 and pi['groups'] == 12
    product, ds = inspect(BUILD / 'm1136_twain_partial.ds', True)
    assert ds['sha256'] == build['sha256']
    assert ds['imports'] == {'KERNEL32.dll': ['GlobalAlloc', 'GlobalFree', 'GlobalLock', 'GlobalUnlock'],
                             'USER32.dll': ['PostMessageW']}
    exports = [(s.name.decode(), s.ordinal) for s in product.DIRECTORY_ENTRY_EXPORT.symbols]
    assert exports == [('DS_Entry', 1)]
    entry = product.DIRECTORY_ENTRY_EXPORT.symbols[0]
    decoder = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)
    prefix = []
    for instruction in decoder.disasm(product.get_data(entry.address, 512), product.OPTIONAL_HEADER.ImageBase + entry.address):
        prefix.append(f'{instruction.address:08x} {instruction.mnemonic} {instruction.op_str}')
        if instruction.mnemonic.startswith('ret'):
            assert instruction.mnemonic == 'ret' and instruction.op_str == '0x14'
            break
    else:
        raise AssertionError('No DS_Entry stdcall epilogue in inspected prefix')
    ds.update(exports=exports, entry_rva=entry.address, observed_entry_epilogue='ret 0x14')
    (BUILD / 'DS_Entry-prefix.asm').write_text('\n'.join(prefix) + '\n')
    _, client = inspect(BUILD / 'test-twain-x86.exe', False)
    assert client['sha256'] == build['client']['sha256']
    assert list(client['imports']) == ['KERNEL32.dll']
    original = ROOT / 'extracted/catalog/English/ScanDriver/M1130.ds'
    assert digest(original) == 'da1d5d74d3bde07df85f4fe6792520712b8414766aed06e982914663d4671253'
    vendor = pefile.PE(str(original))
    assert [(s.name.decode(), s.ordinal) for s in vendor.DIRECTORY_ENTRY_EXPORT.symbols] == exports
    symbol = vendor.DIRECTORY_ENTRY_EXPORT.symbols[0]
    returns = [i for i in decoder.disasm(vendor.get_data(symbol.address, 1858), vendor.OPTIONAL_HEADER.ImageBase + symbol.address)
               if i.mnemonic.startswith('ret')]
    assert len(returns) == 1 and returns[0].mnemonic == 'ret' and returns[0].op_str == '0x14'
    result = dict(result='static-pe-and-current-core-source-checks-passed', data_source=ds, client=client,
                  original=dict(sha256=digest(original), export_name='DS_Entry', ordinal=1,
                                function_bytes=1858, observed_epilogue='ret 0x14'),
                  pi_core_sources_match=True, build_sources_match=True,
                  physical_scan_backend_connected=False, pe_executions=0, driver_complete=False)
    (BUILD / 'static-verification.json').write_text(json.dumps(result, indent=2) + '\n')
    print(json.dumps(dict(result=result['result'], ds_sha256=ds['sha256'], client_sha256=client['sha256'], pe_executions=0)))


if __name__ == '__main__':
    main()
