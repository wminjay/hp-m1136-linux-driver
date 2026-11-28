#!/usr/bin/env python3
"""Static PE/resource inventory. Never load or execute a vendor binary."""
from pathlib import Path
import collections
import hashlib
import json
import re
import pefile

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'analysis/full-driver'
OUT.mkdir(parents=True, exist_ok=True)


def decode(value):
    return value.decode('utf-8', errors='replace') if isinstance(value, bytes) else str(value)


def safe(value):
    return re.sub(r'[^A-Za-z0-9_.-]', '_', str(value))[:150]


def role(name, company):
    n = name.lower()
    if 'lead' in company.lower() or n.startswith(('lt', 'lf')):
        return 'shared-image-library'
    if n.startswith('wdfcoinstaller'):
        return 'microsoft-framework-installer'
    if n.endswith('.ds') or 'wia' in n or 'imgflt' in n:
        return 'scan'
    if n.startswith(('mvusb', 'mvhl')):
        return 'usb-or-ews-transport'
    if 'fax' in n or 'fps' in n:
        return 'fax-family-not-m1136'
    return 'print-ui-status-or-support'


def rank(path):
    s = str(path).lower()
    return (0 if '/drv32/' in s else 1 if '/x32/' in s else 2 if '/english/' in s else 3 if '/drv64/' in s else 4 if '/x64/' in s else 5, s)


records = []
by_code = collections.defaultdict(list)
for path in sorted((ROOT / 'extracted').rglob('*')):
    if not path.is_file():
        continue
    with path.open('rb') as stream:
        if stream.read(2) != b'MZ':
            continue
    data = path.read_bytes()
    try:
        pe = pefile.PE(data=data)
    except pefile.PEFormatError as exc:
        records.append({'path': str(path.relative_to(ROOT)), 'error': str(exc)})
        continue
    version = {}
    for group in getattr(pe, 'FileInfo', []):
        for info in group:
            for table in getattr(info, 'StringTable', []):
                version.update({decode(k): decode(v) for k, v in table.entries.items()})
    imports = []
    for desc in getattr(pe, 'DIRECTORY_ENTRY_IMPORT', []):
        imports.append({'dll': decode(desc.dll), 'symbols': [decode(s.name) if s.name else '#'+str(s.ordinal) for s in desc.imports]})
    exports = [{'name': decode(s.name) if s.name else '#'+str(s.ordinal), 'rva': hex(s.address)}
               for s in getattr(getattr(pe, 'DIRECTORY_ENTRY_EXPORT', None), 'symbols', [])]
    executable = [s for s in pe.sections if s.Characteristics & 0x20000000 and s.SizeOfRawData]
    digest = hashlib.sha256()
    digest.update(str(pe.OPTIONAL_HEADER.ImageBase).encode())
    digest.update(json.dumps(imports, sort_keys=True).encode())
    for s in executable:
        digest.update(str(s.VirtualAddress).encode())
        digest.update(s.get_data())
    item = {'path': str(path.relative_to(ROOT)), 'name': path.name, 'size': len(data),
            'sha256': hashlib.sha256(data).hexdigest(), 'machine': hex(pe.FILE_HEADER.Machine),
            'image_base': hex(pe.OPTIONAL_HEADER.ImageBase), 'version': version,
            'code_sha256': digest.hexdigest() if executable else None,
            'executable_bytes': sum(s.SizeOfRawData for s in executable),
            'imports': imports, 'exports': exports,
            'role_hint': role(path.name, version.get('CompanyName', ''))}
    records.append(item)
    if executable:
        by_code[(path.name.lower(), item['machine'], item['code_sha256'])].append(item)
    pe.close()

modules = []
for key, variants in by_code.items():
    variants.sort(key=lambda r: rank(ROOT / r['path']))
    chosen = dict(variants[0])
    chosen['id'] = safe(chosen['name']) + '-' + chosen['machine'][2:] + '-' + chosen['sha256'][:10]
    chosen['equivalent_code_variants'] = [r['path'] for r in variants]
    modules.append(chosen)
priority = {'print-ui-status-or-support': 0, 'usb-or-ews-transport': 1, 'scan': 2,
            'fax-family-not-m1136': 3, 'shared-image-library': 4, 'microsoft-framework-installer': 5}
modules.sort(key=lambda r: (0 if r['name'].lower() == 'hpm1210lm.dll' and r['machine']=='0x14c' else 1,
                            priority[r['role_hint']], r['machine'] != '0x14c', r['name'].lower()))
(OUT / 'inventory.json').write_text(json.dumps(records, ensure_ascii=False, indent=2))
(OUT / 'modules.json').write_text(json.dumps(modules, ensure_ascii=False, indent=2))

# All strings of each selected code variant, with offsets for later xref work.
for item in modules:
    data = (ROOT / item['path']).read_bytes()
    dest = OUT / 'modules' / item['id']
    dest.mkdir(parents=True, exist_ok=True)
    (dest / 'pe.json').write_text(json.dumps(item, ensure_ascii=False, indent=2))
    strings = [(m.start(), 'ascii', m[0].decode('ascii')) for m in re.finditer(rb'[\x20-\x7e]{5,}', data)]
    strings += [(m.start(), 'utf16le', m[0].decode('utf-16le')) for m in re.finditer(rb'(?:[\x20-\x7e]\x00){5,}', data)]
    (dest / 'strings.tsv').write_text('offset\tencoding\ttext\n' + ''.join(f'{off:#x}\t{enc}\t{text}\n' for off,enc,text in sorted(strings)))
    # Named XML resources contain the UI's full declarative behavior; preserve them.
    pe = pefile.PE(data=data)
    def resources(node, parts):
        for entry in node.entries:
            name = str(entry.name) if entry.name is not None else str(entry.id)
            path = parts + [name]
            if hasattr(entry, 'directory'):
                resources(entry.directory, path)
            elif hasattr(entry, 'data'):
                s = entry.data.struct
                blob = pe.get_data(s.OffsetToData, s.Size)
                # Export every resource, not just the ones whose names are known.
                target = dest / 'resources' / (safe('_'.join(path))+'.bin')
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(blob)
    if hasattr(pe, 'DIRECTORY_ENTRY_RESOURCE'):
        resources(pe.DIRECTORY_ENTRY_RESOURCE, [])
    pe.close()

summary = {'pe_paths': len(records), 'unique_pe_sha256': len({r.get('sha256') for r in records if 'sha256' in r}),
           'code_groups': len(modules), 'resource_only_paths': sum(r.get('executable_bytes') == 0 for r in records),
           'roles': dict(collections.Counter(m['role_hint'] for m in modules)),
           'note': 'Code groups use basename, architecture, image base, imports and exact executable-section bytes; language resources may still differ.'}
(OUT / 'summary.json').write_text(json.dumps(summary, indent=2))
lines = ['# 驱动包静态模块清单', '', '仅包含已取得的 2012 年驱动 CAB；用途分类是静态提示，不等于功能验证。', '',
         '```json', json.dumps(summary, ensure_ascii=False, indent=2), '```', '',
         '| 模块 | 架构 | 用途提示 | 代码字节数 | 同代码文件数 | 描述 |', '|---|---|---|---:|---:|---|']
for m in modules:
    lines.append(f"| `{m['name']}` | {m['machine']} | {m['role_hint']} | {m['executable_bytes']} | {len(m['equivalent_code_variants'])} | {m['version'].get('FileDescription', '').replace('|', '/')} |")
lines += ['', '## 限制', '', '- 同代码变体仅反编译一份；全部原文件及其版本/导入/导出记录保留在 inventory.json。',
          '- shared-image-library 为第三方共享图像库；fax-family 项可能只用于 M1210 家族其他型号，不代表 M1136 有传真。',
          '- 自动生成的代码、字符串与用途提示不能替代人工协议确认，也不能直接编译成可用 Linux 驱动。']
(OUT / 'MODULES.md').write_text('\n'.join(lines)+'\n')
print(json.dumps(summary, indent=2))
