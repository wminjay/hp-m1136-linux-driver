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

ROOT = Path(__file__).resolve().parents[1]
NATIVE = ROOT/'driver_reimplementation/native'
DLL = 'm1136_wia2_com_partial.dll'
HARDWARE = r'USB\VID_03F0&PID_042A&MI_02'


def pin(data):
    return dict(bytes=len(data), sha256=hashlib.sha256(data).hexdigest())


def class_identity(header):
    text = re.search(r'^#define WC_CLASS_ID "([^"]+)"$', header, re.M)
    fields = re.search(r'^#define WC_CLASS_INITIALIZER (.+)$', header, re.M)
    if not text or not fields:
        raise ValueError('Missing WIA class identity')
    identity = uuid.UUID(text[1])
    numbers = [int(s, 16) for s in re.findall(r'0x[0-9a-fA-F]+', fields[1])]
    expected = [identity.fields[0], identity.fields[1], identity.fields[2], *identity.bytes[8:]]
    if numbers != expected:
        raise ValueError('WIA string and C initializer disagree')
    if str(identity) == '73611158-2eb8-42cc-9f6d-32e27f15f5c9':
        raise ValueError('Independent package must not register the vendor COM class')
    return '{'+str(identity).upper()+'}'


def tokens(text):
    return [v.strip() for v in next(csv.reader([text], skipinitialspace=True, strict=True))]


def validate_inf(text, identity):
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
                'scrollfeederonly': ['No'], 'resolutions': ['75, 100, 150, 200, 300, 600, 1200']}:
            raise ValueError('Incorrect flatbed device data')
        registration = [tokens(line) for line in sections['scan.registration']]
        if registration != [
            ['HKR', '', 'HardwareConfig', '0x00010001', '4'],
            ['HKR', '', 'CreateFileName', '', 'AUTO'],
            ['HKR', '', 'USDClass', '', identity], ['HKR', '', 'CLSID', '', identity],
            ['HKCR', 'CLSID\\'+identity, '', '', '%Device%'],
            ['HKCR', 'CLSID\\'+identity+'\\InProcServer32', '', '0x00020000',
             '%%SystemRoot%%\\System32\\'+DLL],
            ['HKCR', 'CLSID\\'+identity+'\\InProcServer32', 'ThreadingModel', '', 'Both']]:
            raise ValueError('COM registration, class, path or registry target mismatch')
        require('DestinationDirs', 'Scan.Files', ['11'])
        if sections['scan.files'] != [DLL]:
            raise ValueError('Unexpected copy file')
        paths = {}
        for arch, folder in (('x86', 'x86'), ('amd64', 'x64')):
            if entries('SourceDisksFiles.'+arch) != {DLL: ['1', folder]}:
                raise ValueError('Source architecture path mismatch')
            paths[arch] = folder+'/'+DLL
        require('SourceDisksNames', '1', ['%Media%', '', '', ''])
        string_names = entries('Strings')
        if set(string_names) != {'provider', 'device', 'media'}:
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
                kernel_provider='Windows sti.inf/STI.USBSection', INF_WDK_verified=False)


def inspect_dll(data, arch, identity):
    import pefile
    pe = pefile.PE(data=data)
    if pe.FILE_HEADER.Machine != {'x86': 0x14c, 'x64': 0x8664}[arch]:
        raise ValueError('DLL architecture mismatch: '+arch)
    if not pe.FILE_HEADER.Characteristics & 0x2000:
        raise ValueError('Expected a DLL')
    exports = {s.name.decode(): s.ordinal for s in pe.DIRECTORY_ENTRY_EXPORT.symbols}
    if any(exports.get(k) != v for k, v in {'DllCanUnloadNow': 1, 'DllGetClassObject': 2,
            'DllRegisterServer': 4, 'DllUnregisterServer': 5}.items()):
        raise ValueError('Missing COM exports')
    if uuid.UUID(identity).bytes_le not in data:
        raise ValueError('Independent class ID absent from DLL')
    return dict(machine=pe.FILE_HEADER.Machine, exports=exports, **pin(data))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--x86-build', type=Path, required=True)
    parser.add_argument('--x64-build', type=Path, required=True)
    args = parser.parse_args()
    identity = class_identity((NATIVE/'wia_identity.h').read_text())
    inf = (NATIVE/'m1136wia.inf').read_bytes()
    declarations = validate_inf(inf.decode('utf-8'), identity)
    files = {'m1136wia.inf': inf, 'README.md': (ROOT/'driver_reimplementation/WINDOWS-SCANNER.md').read_bytes(),
             'COPYING': (ROOT/'driver_reimplementation/licenses/JBIG-GPL-2.0.txt').read_bytes()}
    artifacts = {}
    for arch, work in (('x86', args.x86_build), ('x64', args.x64_build)):
        result = json.loads((work/'build-result.json').read_text())
        if result['arch'] != arch or result['pe_executions'] != 0:
            raise ValueError('Incorrect cross-build receipt')
        for name, digest in result['sources'].items():
            source = ROOT/name if name == 'test_wia_com_windows.c' else NATIVE/name
            if hashlib.sha256((work/name).read_bytes()).hexdigest() != digest or source.read_bytes() != (work/name).read_bytes():
                raise ValueError('Stale or modified build source: '+name)
        data = (work/DLL).read_bytes()
        if pin(data) != result['artifacts'][DLL]:
            raise ValueError('DLL build receipt mismatch')
        artifacts[arch] = inspect_dll(data, arch, identity)
        files[arch+'/'+DLL] = data
    manifest = dict(result='unsigned-desktop-WIA-candidate-not-installed', declarations=declarations,
        files={n: pin(b) for n, b in files.items()}, DLLs=artifacts, catalog_present=False,
        signed=False, Windows_installs=0, Windows_uninstalls=0, driver_complete=False)
    files['PACKAGE.json'] = (json.dumps(manifest, indent=2)+'\n').encode()
    work = args.output.absolute()
    work.mkdir(mode=0o700, parents=False, exist_ok=False)
    for name, data in files.items():
        p = work/'candidate'/name
        p.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        p.write_bytes(data)
    archive = work/'m1136-wia-scanner-unsigned.zip'
    with zipfile.ZipFile(archive, 'x', compression=zipfile.ZIP_DEFLATED) as z:
        for name, data in sorted(files.items()):
            item = zipfile.ZipInfo(name, (2026, 11, 28, 0, 0, 0))
            item.compress_type = zipfile.ZIP_DEFLATED
            item.external_attr = 0o100644 << 16
            z.writestr(item, data)
    result = dict(**manifest, archive=str(archive), archive_pin=pin(archive.read_bytes()))
    (work/'result.json').write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps(dict(result=result['result'], archive=str(archive), archive_pin=result['archive_pin'])))


if __name__ == '__main__':
    main()
