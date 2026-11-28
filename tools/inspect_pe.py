from pathlib import Path
import sys, json
import pefile
root=Path(__file__).resolve().parents[1]
for name in sys.argv[1:]:
    p=Path(name)
    pe=pefile.PE(str(p))
    out=[f'File: {p}', f'ImageBase: {pe.OPTIONAL_HEADER.ImageBase:#x}',f'Machine: {pe.FILE_HEADER.Machine:#x}']
    for section in pe.sections:
        out.append(f'Section {section.Name!r} RVA={section.VirtualAddress:#x} file={section.PointerToRawData:#x} size={section.SizeOfRawData:#x}')
    for group in getattr(pe,'FileInfo',[]):
        for info in group:
            for table in getattr(info,'StringTable',[]):
                out.append('Version: '+str(table.entries))
    out.append('\nIMPORTS:')
    for desc in getattr(pe,'DIRECTORY_ENTRY_IMPORT',[]):
        out.append(desc.dll.decode(errors='replace'))
        for sym in desc.imports:
            out.append(f'  {sym.address:#x}: {sym.name!r} ordinal={sym.ordinal}')
    out.append('\nEXPORTS:')
    for sym in getattr(getattr(pe,'DIRECTORY_ENTRY_EXPORT',None),'symbols',[]):
        out.append(f'  {pe.OPTIONAL_HEADER.ImageBase+sym.address:#x}: {sym.name!r} ordinal={sym.ordinal}')
    (root/'analysis'/f'{p.parent.name}-{p.name}-pe.txt').write_text('\n'.join(out))
    if hasattr(pe,'DIRECTORY_ENTRY_RESOURCE'):
        dest=root/'analysis/resources'/p.parent.name/p.name
        dest.mkdir(parents=True,exist_ok=True)
        def walk(node,parts):
            for entry in node.entries:
                key=str(entry.name) if entry.name is not None else str(entry.id)
                if hasattr(entry,'directory'): walk(entry.directory,parts+[key])
                elif hasattr(entry,'data'):
                    s=entry.data.struct
                    data=pe.get_data(s.OffsetToData,s.Size)
                    fname='_'.join(parts+[key]).replace('/','_').replace('\\','_')
                    (dest/(fname+'.bin')).write_bytes(data)
        walk(pe.DIRECTORY_ENTRY_RESOURCE,[])
