"""Extract selected MSI data tables and CAB members; do not run MSI actions.

Only the fixed kit's two-byte string-reference format is supported. Column
widths come from _Columns; file lengths and MSI MD5 records are checked before
publishing header/library data. This is not a general MSI installer.
"""
from pathlib import Path
import hashlib
import json
import struct
import subprocess
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[3]
KIT = ROOT/'toolchain/windows-driver-lab/wdk-19041.5738'
SEVEN = ROOT/'toolchain/windows-driver-lab/7zip-26.06/7zz'
NS = {'b': 'http://schemas.microsoft.com/wix/2008/Burn'}


def table(directory, name, widths):
    raw = (directory/('!'+name)).read_bytes()
    assert len(raw) % sum(widths) == 0, name
    rows = len(raw)//sum(widths)
    columns, offset = [], 0
    for width in widths:
        columns.append([int.from_bytes(raw[offset+i*width:offset+(i+1)*width], 'little')
                        for i in range(rows)])
        offset += rows*width
    return list(zip(*columns))


def database(directory):
    pool = (directory/'!_StringPool').read_bytes()
    data = (directory/'!_StringData').read_bytes()
    codepage, flags = struct.unpack_from('<HH', pool)
    assert flags == 0 and len(pool) % 4 == 0
    strings, offset = [''], 0
    for at in range(4, len(pool), 4):
        length, refs = struct.unpack_from('<HH', pool, at)
        assert length or not refs, 'Unsupported extended string entry'
        strings.append(data[offset:offset+length].decode('utf8' if codepage == 65001 else 'cp'+str(codepage)))
        offset += length
    assert offset == len(data)
    schemas = {}
    for table_id, number, name_id, kind in table(directory, '_Columns', [2]*4):
        schemas.setdefault(strings[table_id], []).append((number-0x8000, strings[name_id], kind-0x8000))

    def rows(name):
        schema = sorted(schemas[name])
        widths = [2 if kind & 0x800 else kind & 0xff for _, _, kind in schema]
        assert all(width in (2, 4) for width in widths)
        result = []
        for values in table(directory, name, widths):
            row = {}
            for (_, column, kind), width, value in zip(schema, widths, values):
                row[column] = strings[value] if kind & 0x800 else (None if value == 0 else value ^ (1 << (8*width-1)))
            result.append(row)
        return result
    return rows


def extract(source, target, members=()):
    args = [str(SEVEN), 'x', '-y', '-o'+str(target), str(source), *members]
    result = subprocess.run(args, capture_output=True, timeout=60)
    assert result.returncode in (0, 1), result.stderr.decode(errors='replace')
    # CAB trailing Authenticode data can be reported as an archive warning.
    assert b'Everything is Ok' in result.stdout
    return dict(argv=args, wait=result.returncode, stdout_sha256=hashlib.sha256(result.stdout).hexdigest(),
                stderr_sha256=hashlib.sha256(result.stderr).hexdigest())


def main():
    receipts = json.loads((KIT/'payload-receipts.json').read_text())
    payload_by_id = {e.attrib['Id']: e.attrib for e in ET.fromstring((KIT/'bootstrap/0').read_bytes()).findall('b:Payload', NS)}
    packages = {e.attrib['Id']: e for e in ET.fromstring((KIT/'bootstrap/0').read_bytes()).findall('.//b:MsiPackage', NS)}
    destination = KIT/'c'
    destination.mkdir(mode=0o700)
    records, commands = [], []
    for package_id in receipts['selected_packages']:
        package = packages[package_id]
        msi_name = payload_by_id[package_id]['FilePath'].split('\\')[-1]
        tables = KIT/'msi-tables'/package_id
        commands.append(extract(KIT/'payloads'/msi_name, tables,
                                ['!File', '!Component', '!Directory', '!MsiFileHash', '!_StringPool', '!_StringData', '!_Columns']))
        rows = database(tables)
        directories = {r['Directory']: r for r in rows('Directory')}
        components = {r['Component']: r for r in rows('Component')}
        hashes = {r['File_']: r for r in rows('MsiFileHash')}

        def parts(key, seen=()):
            assert key not in seen
            if key == 'KitsRoot':
                return []
            row = directories[key]
            assert row['Directory_Parent'], row
            name = row['DefaultDir'].split(':')[0].split('|')[-1]
            assert name and name not in ('..', '/') and '/' not in name and '\\' not in name
            return parts(row['Directory_Parent'], (*seen, key)) + ([] if name == '.' else [name])

        archives = []
        for ref in package.findall('b:PayloadRef', NS):
            name = payload_by_id[ref.attrib['Id']]['FilePath'].split('\\')[-1]
            if name.endswith('.cab'):
                target = KIT/'cab-members'/Path(name).stem
                commands.append(extract(KIT/'payloads'/name, target))
                archives.append(target)
        for row in rows('File'):
            relative = parts(components[row['Component_']]['Directory_'])
            if not relative or relative[0].lower() not in ('include', 'lib'):
                continue
            name = row['FileName'].split('|')[-1]
            assert name and '/' not in name and '\\' not in name and name not in ('.', '..')
            relative.append(name)
            matches = [p/row['File'] for p in archives if (p/row['File']).is_file()]
            assert len(matches) == 1, (msi_name, row['File'], matches)
            data = matches[0].read_bytes()
            assert len(data) == row['FileSize'], name
            expected_md5 = None
            if row['File'] in hashes:
                h = hashes[row['File']]
                expected_md5 = struct.pack('<4I', *(h['HashPart'+str(i)] for i in range(1, 5))).hex()
                assert hashlib.md5(data).hexdigest() == expected_md5, name
            path = destination.joinpath(*relative)
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open('xb') as stream:
                stream.write(data)
            records.append(dict(path=str(path.relative_to(destination)), bytes=len(data),
                                sha256=hashlib.sha256(data).hexdigest(), msi=msi_name,
                                member=row['File'], cabinet=matches[0].parent.name+'.cab', msi_md5=expected_md5))
    result = dict(result='data-only-headers-and-libraries-extracted', files=records,
                  commands=commands, executed_installers=0)
    (KIT/'extracted-inputs.json').write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps(dict(files=len(records), bytes=sum(r['bytes'] for r in records), executed_installers=0)))


if __name__ == '__main__':
    main()
