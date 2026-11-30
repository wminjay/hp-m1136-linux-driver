"""Assemble an unsigned WIA scanner candidate; never register or install it.

Checks this project's restricted desktop INF and cross-built DLLs. This is not
an INF grammar implementation, InfVerif replacement or signature validator.
"""
import argparse
import csv
import hashlib
import json
import re
import uuid
import zipfile
from pathlib import Path

if __package__:
    from .build_image_filter_com_win32 import SOURCES as FILTER_SOURCES
    from .build_wia_com_win32 import SOURCES as WIA_SOURCES
else:
    from build_image_filter_com_win32 import SOURCES as FILTER_SOURCES
    from build_wia_com_win32 import SOURCES as WIA_SOURCES

ROOT = Path(__file__).resolve().parents[1]
NATIVE = ROOT/'driver_reimplementation/native'
DLL = 'm1136_wia2_com_partial.dll'
FILTER_DLL = 'm1136_image_filter_partial.dll'
FILTER_HEADER = 'image_filter_identity.h'
UI_CLSID = '{00B742F5-6492-4CA3-89AB-533103ED2103}'
HARDWARE = r'USB\VID_03F0&PID_042A&MI_02'
SOURCE_SUPPORT = (
    'tools/build_wia_com_win32.py', 'tools/build_image_filter_com_win32.py',
    'tools/build_image_filter_win32.py', 'tools/package_wia_scanner.py',
    'driver_reimplementation/WINDOWS-SCANNER.md',
    'driver_reimplementation/licenses/JBIG-GPL-2.0.txt',
    'analysis/reimplementation/wia-installation/SOURCE.md',
)


def pin(data):
    return dict(bytes=len(data), sha256=hashlib.sha256(data).hexdigest())


def class_identity(header, prefix='WC_CLASS'):
    text = re.search(rf'^#define {prefix}_ID "([^"]+)"$', header, re.M)
    fields = re.search(rf'^#define {prefix}_INITIALIZER (.+)$', header, re.M)
    if not text or not fields:
        raise ValueError('Missing WIA class identity')
    identity = uuid.UUID(text[1])
    numbers = [int(s, 16) for s in re.findall(r'0x[0-9a-fA-F]+', fields[1])]
    expected = [identity.fields[0], identity.fields[1], identity.fields[2], *identity.bytes[8:]]
    if numbers != expected:
        raise ValueError('WIA string and C initializer disagree')
    if str(identity) in ('73611158-2eb8-42cc-9f6d-32e27f15f5c9',
                         'ae169625-6478-4a84-a425-71521609ec5b'):
        raise ValueError('Independent package must not register the vendor COM class')
    return '{'+str(identity).upper()+'}'


def tokens(text):
    return [v.strip() for v in next(csv.reader([text], skipinitialspace=True, strict=True))]


def validate_inf(text, identity, filter_identity):
    if len({identity, filter_identity, UI_CLSID}) != 3:
        raise ValueError('Minidriver, filter and UI identifiers must be distinct')
    sections = {}
    current = None
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith(';'):
            continue
        # The candidate intentionally has no inline comments or continuations.
        if line.startswith('[') and line.endswith(']'):
            current = line[1:-1].casefold()
            if current in sections:
                raise ValueError('Duplicate INF section '+current)
            sections[current] = []
        elif current is None:
            raise ValueError('INF data before section')
        else:
            sections[current].append(line)

    def entries(section):
        result = {}
        for line in sections[section.casefold()]:
            key, value = line.split('=', 1)
            key = key.strip().casefold()
            if key in result:
                raise ValueError('Duplicate directive '+key)
            result[key] = tokens(value)
        return result

    def require(section, key, wanted):
        if entries(section).get(key.casefold()) != wanted:
            raise ValueError(section+': invalid '+key)

    try:
        require('Version', 'Signature', ['$WINDOWS NT$'])
        require('Version', 'Class', ['Image'])
        require('Version', 'ClassGUID', ['{6BDD1FC6-810F-11D0-BEC7-08002BE2092F}'])
        require('Version', 'CatalogFile', ['m1136wia.cat'])
        require('Version', 'PnpLockdown', ['1'])
        require('Manufacturer', '%Provider%', ['Models', 'NTx86.10.0', 'NTamd64.10.0'])
        for arch in ('x86', 'amd64'):
            model = entries('Models.NT'+arch+'.10.0')
            if model != {'%device%': ['Scan.Install', HARDWARE]}:
                raise ValueError('Incorrect or extra hardware model')
        for section, needs in (('Scan.Install.NT', 'STI.USBSection'),
                               ('Scan.Install.NT.Services', 'STI.USBSection.Services')):
            require(section, 'Include', ['sti.inf'])
            require(section, 'Needs', [needs])
        for key, value in (('SubClass', 'StillImage'), ('DeviceType', '1'),
                ('DeviceSubType', '1'), ('Capabilities', '0x30'), ('PortSelect', 'NO'),
                ('DeviceData', 'Scan.DeviceData'), ('Events', 'Scan.Events'),
                ('AddReg', 'Scan.Registration'), ('CopyFiles', 'Scan.Files')):
            require('Scan.Install.NT', key, [value])
        if sections['scan.events']:
            raise ValueError('Unexpected event application')
        if entries('Scan.DeviceData') != {'server': ['Local'], 'adf': ['No'],
                'scrollfeederonly': ['No'], 'resolutions': ['75, 100, 150, 200, 300, 600, 1200'],
                'ui class id': [UI_CLSID]}:
            raise ValueError('Incorrect flatbed device data')
        registration = [tokens(line) for line in sections['scan.registration']]
        if registration != [
            ['HKR', '', 'HardwareConfig', '0x00010001', '4'],
            ['HKR', '', 'CreateFileName', '', 'AUTO'],
            ['HKR', '', 'USDClass', '', identity], ['HKR', '', 'CLSID', '', identity],
            ['HKCR', 'CLSID\\'+identity, '', '', '%Device%'],
            ['HKCR', 'CLSID\\'+identity+'\\InProcServer32', '', '0x00020000',
             '%%SystemRoot%%\\System32\\'+DLL],
            ['HKCR', 'CLSID\\'+identity+'\\InProcServer32', 'ThreadingModel', '', 'Both'],
            ['HKCR', 'CLSID\\'+UI_CLSID+'\\shellex\\ImageProcessingFilter\\'+filter_identity],
            ['HKCR', 'CLSID\\'+filter_identity, '', '', '%ImageFilter%'],
            ['HKCR', 'CLSID\\'+filter_identity+'\\InProcServer32', '', '0x00020000',
             '%%SystemRoot%%\\System32\\'+FILTER_DLL],
            ['HKCR', 'CLSID\\'+filter_identity+'\\InProcServer32', 'ThreadingModel', '', 'Apartment']]:
            raise ValueError('COM registration, class, path or registry target mismatch')
        require('DestinationDirs', 'Scan.Files', ['11'])
        if sections['scan.files'] != [DLL, FILTER_DLL]:
            raise ValueError('Unexpected copy file')
        paths, filter_paths = {}, {}
        for arch, folder in (('x86', 'x86'), ('amd64', 'x64')):
            if entries('SourceDisksFiles.'+arch) != {DLL: ['1', folder], FILTER_DLL: ['1', folder]}:
                raise ValueError('Source architecture path mismatch')
            paths[arch] = folder+'/'+DLL
            filter_paths[arch] = folder+'/'+FILTER_DLL
        require('SourceDisksNames', '1', ['%Media%', '', '', ''])
        string_names = entries('Strings')
        if set(string_names) != {'provider', 'device', 'media', 'imagefilter'}:
            raise ValueError('Incorrect INF strings')
        allowed = {'version', 'manufacturer', 'models.ntx86.10.0', 'models.ntamd64.10.0',
            'scan.install.nt', 'scan.install.nt.services', 'scan.devicedata', 'scan.events',
            'scan.registration', 'destinationdirs', 'sourcedisksnames',
            'sourcedisksfiles.x86', 'sourcedisksfiles.amd64', 'scan.files', 'strings'}
        if set(sections) != allowed:
            raise ValueError('Unexpected or missing INF sections')
    except (KeyError, csv.Error) as error:
        raise ValueError('Malformed candidate INF') from error
    return dict(CLSID=identity, hardware_id=HARDWARE, source_paths=paths,
                filter_CLSID=filter_identity, UI_CLSID=UI_CLSID, filter_source_paths=filter_paths,
                kernel_provider='Windows sti.inf/STI.USBSection', INF_WDK_verified=False)


def inspect_dll(data, arch, identity, *, image_filter=False):
    import pefile
    pe = pefile.PE(data=data)
    if pe.FILE_HEADER.Machine != {'x86': 0x14c, 'x64': 0x8664}[arch]:
        raise ValueError('DLL architecture mismatch: '+arch)
    if not pe.FILE_HEADER.Characteristics & 0x2000:
        raise ValueError('Expected a DLL')
    exports = {s.name.decode(): s.ordinal for s in pe.DIRECTORY_ENTRY_EXPORT.symbols}
    expected = {'DllCanUnloadNow': 1, 'DllGetClassObject': 2,
                'DllRegisterServer': 3 if image_filter else 4,
                'DllUnregisterServer': 4 if image_filter else 5}
    if any(exports.get(k) != v for k, v in expected.items()):
        raise ValueError('Missing COM exports')
    if uuid.UUID(identity).bytes_le not in data:
        raise ValueError('Independent class ID absent from DLL')
    return dict(machine=pe.FILE_HEADER.Machine, exports=exports, **pin(data))


def checked_build(work, arch, name, identity):
    result = json.loads((work/'build-result.json').read_text())
    image_filter = name == FILTER_DLL
    probe = 'test_image_filter_default_windows.c' if image_filter else 'test_wia_com_windows.c'
    sources = result['sources']
    expected_sources = FILTER_SOURCES if image_filter else WIA_SOURCES
    if (result['arch'] != arch or result['pe_executions'] != 0
            or sources.keys() != {*expected_sources, probe}):
        raise ValueError('Incorrect cross-build receipt for '+name)
    verified_sources = {}
    for source_name, digest in sources.items():
        if Path(source_name).name != source_name:
            raise ValueError('Invalid build source name: '+source_name)
        source = (ROOT if source_name == probe else NATIVE)/source_name
        staged = (work/source_name).read_bytes()
        if hashlib.sha256(staged).hexdigest() != digest or source.read_bytes() != staged:
            raise ValueError('Stale or modified build source: '+source_name)
        verified_sources[source.relative_to(ROOT).as_posix()] = staged
    data = (work/name).read_bytes()
    if pin(data) != result['artifacts'][name]:
        raise ValueError('DLL build receipt mismatch: '+name)
    return data, inspect_dll(data, arch, identity, image_filter=image_filter), verified_sources


def write_zip(archive, files):
    with zipfile.ZipFile(archive, 'x', compression=zipfile.ZIP_DEFLATED) as z:
        for name, data in sorted(files.items()):
            item = zipfile.ZipInfo(name, (2026, 11, 28, 0, 0, 0))
            item.compress_type = zipfile.ZIP_DEFLATED
            item.external_attr = 0o100644 << 16
            z.writestr(item, data)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--x86-build', type=Path, required=True)
    parser.add_argument('--x64-build', type=Path, required=True)
    parser.add_argument('--x86-filter-build', type=Path, required=True)
    parser.add_argument('--x64-filter-build', type=Path, required=True)
    parser.add_argument('--include-source', action='store_true', help='write a corresponding source ZIP')
    args = parser.parse_args()
    identity = class_identity((NATIVE/'wia_identity.h').read_text())
    filter_identity = class_identity((NATIVE/FILTER_HEADER).read_text(), 'IFC_SCAN_CLASS')
    inf = (NATIVE/'m1136wia.inf').read_bytes()
    declarations = validate_inf(inf.decode('utf-8'), identity, filter_identity)
    files = {'m1136wia.inf': inf, 'README.md': (ROOT/'driver_reimplementation/WINDOWS-SCANNER.md').read_bytes(),
             'COPYING': (ROOT/'driver_reimplementation/licenses/JBIG-GPL-2.0.txt').read_bytes()}
    artifacts, filters, source_files = {}, {}, {}
    for arch, work, filter_work in (('x86', args.x86_build, args.x86_filter_build),
                                    ('x64', args.x64_build, args.x64_filter_build)):
        data, artifacts[arch], sources = checked_build(work, arch, DLL, identity)
        files[arch+'/'+DLL] = data
        source_files.update(sources)
        data, filters[arch], sources = checked_build(filter_work, arch, FILTER_DLL, filter_identity)
        files[arch+'/'+FILTER_DLL] = data
        source_files.update(sources)
    manifest = dict(result='unsigned-desktop-WIA-candidate-not-installed', declarations=declarations,
        files={n: pin(b) for n, b in files.items()}, DLLs=artifacts, filter_DLLs=filters, catalog_present=False,
        signed=False, Windows_installs=0, Windows_uninstalls=0, driver_complete=False)
    files['PACKAGE.json'] = (json.dumps(manifest, indent=2)+'\n').encode()
    if args.include_source:
        source_files.update({name: (ROOT/name).read_bytes() for name in SOURCE_SUPPORT})
        inf_path = (NATIVE/'m1136wia.inf').relative_to(ROOT).as_posix()
        source_files[inf_path] = inf
        source_manifest = dict(schema='m1136-wia-source-v1', candidate_manifest_sha256=pin(files['PACKAGE.json'])['sha256'],
                               files={name: pin(data) for name, data in sorted(source_files.items())})
        source_files['SOURCE-MANIFEST.json'] = (json.dumps(source_manifest, indent=2)+'\n').encode()
    work = args.output.absolute()
    work.mkdir(mode=0o700, parents=False, exist_ok=False)
    for name, data in files.items():
        p = work/'candidate'/name
        p.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        p.write_bytes(data)
    archive = work/'m1136-wia-scanner-unsigned.zip'
    write_zip(archive, files)
    result = dict(**manifest, archive=str(archive), archive_pin=pin(archive.read_bytes()))
    if args.include_source:
        source_archive = work/'m1136-wia-scanner-source.zip'
        write_zip(source_archive, source_files)
        with zipfile.ZipFile(source_archive) as z:
            if z.namelist() != sorted(source_files) or any(z.read(name) != data for name, data in source_files.items()):
                raise RuntimeError('WIA source ZIP differs from its inputs')
        result['source_archive'] = dict(path=str(source_archive), **pin(source_archive.read_bytes()))
    (work/'result.json').write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps(dict(result=result['result'], archive=str(archive), archive_pin=result['archive_pin'])))


if __name__ == '__main__':
    main()
