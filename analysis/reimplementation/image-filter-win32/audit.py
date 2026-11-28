"""Static original-contract and replacement-PE checks; no Windows execution."""
from pathlib import Path
import csv,hashlib,importlib.util,json,struct
import capstone,pefile
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
spec=importlib.util.spec_from_file_location('unwind_helpers',HERE.parent/'windows-unwind/audit.py');helpers=importlib.util.module_from_spec(spec);spec.loader.exec_module(helpers)
def sha(b):return hashlib.sha256(b).hexdigest()
def read(p):return json.loads(p.read_text())
def save(name,value):(HERE/name).write_text(json.dumps(value,indent=2)+'\n')
def originals():
    records=[]
    layouts={'x86':('x32','14c-2268f37b5d',[0x1540,0x18c0,0x4cc0,0x4d50,0x4e00,0x4ec0,0x3920,0x3240],0x61a8,'d'),'x64':('x64','8664-24bb36e6c9',[0x1700,0x1b80,0x62c0,0x6360,0x6440,0x6530,0x48b0,0x3e80],0x8378,'f')}
    for arch,(path,folder,targets,constant,kind) in layouts.items():
        p=ROOT/'extracted/catalog'/path/'HPImgFlt.dll';blob=p.read_bytes();pe=pefile.PE(data=blob);base=pe.OPTIONAL_HEADER.ImageBase
        table=ROOT/'analysis/full-driver/decompiled'/('HPImgFlt.dll-'+folder)/'functions.tsv';sizes={int(r['address'],16)-base:int(r['bytes']) for r in csv.DictReader(table.open(),delimiter='\t')};functions=[]
        dis=capstone.Cs(capstone.CS_ARCH_X86,capstone.CS_MODE_32 if arch=='x86' else capstone.CS_MODE_64)
        for rva in targets:
            code=pe.get_data(rva,sizes[rva]);name=f'{arch}-{rva:x}.asm';(HERE/name).write_text(''.join(f'{i.address:x}\t{i.bytes.hex()}\t{i.mnemonic}\t{i.op_str}\n' for i in dis.disasm(code,base+rva)))
            functions.append(dict(rva=hex(rva),bytes=len(code),sha256=sha(code),disassembly=name))
        b=pe.get_data(constant,struct.calcsize(kind));value=struct.unpack('<'+kind,b)[0];assert value==10320609/262144
        records.append(dict(arch=arch,path=str(p.relative_to(ROOT)),bytes=len(blob),sha256=sha(blob),functions=functions,dpi_constant=dict(rva=hex(constant),kind=kind,bytes=b.hex(),value=value),original_executed=False))
    result=dict(originals=records,original_executions=0,RAW_output_quirks=dict(bmp_file_size=14,raw_bytes_per_line='width*3 despite BMP padding',raw_photometric_interp='biSizeImage',raw_data_type=6,payload='unchanged BGR bytes',input_copy='all remaining bytes, ignoring RAW stride/data offset'),property_apply=dict(id='0x11803',type=3,value=1,first_named_id='0x1002'))
    save('original-contract.json',result);return result
def pe_audit():
    records=[]
    for arch in ('x86','x64'):
        directory=HERE/('windows-'+arch+'-final');build=read(directory/'build-result.json');assert all(c['wait']==0 for c in build['commands'])
        for n,h in build['sources'].items():
            p=ROOT/n if n.startswith('test_') else ROOT/'driver_reimplementation/native'/n;assert sha(p.read_bytes())==h,n
        for name,fact in build['artifacts'].items():
            data=(directory/name).read_bytes();assert len(data)==fact['bytes'] and sha(data)==fact['sha256'];pe=pefile.PE(data=data);dll=name.endswith('.dll')
            assert pe.FILE_HEADER.Machine==(0x14c if arch=='x86' else 0x8664) and not pe.OPTIONAL_HEADER.DATA_DIRECTORY[9].Size and not pe.OPTIONAL_HEADER.DATA_DIRECTORY[13].Size
            assert not any(s.Characteristics&0xa0000000==0xa0000000 for s in pe.sections)
            imports=helpers.imports(pe);exports=helpers.exports(pe)
            assert set(imports)==({'GDIPLUS.dll','KERNEL32.dll','MSVCRT.dll','OLE32.dll','OLEAUT32.dll'} if dll else {'KERNEL32.dll'})
            assert sum(map(len,imports.values()))==(33 if dll else 6)
            if dll:
                assert not pe.OPTIONAL_HEADER.AddressOfEntryPoint
                assert {k:v['ordinal'] for k,v in exports.items()}==dict(DllCanUnloadNow=1,DllGetClassObject=2,DllRegisterServer=3,DllUnregisterServer=4)
            entries=getattr(pe,'DIRECTORY_ENTRY_EXCEPTION',[]);targets={v['rva'] for v in exports.values()};origins={}
            if pe.OPTIONAL_HEADER.AddressOfEntryPoint:targets.add(pe.OPTIONAL_HEADER.AddressOfEntryPoint)
            if arch=='x64':
                for section in pe.sections:
                    if section.Characteristics&0x80000000 or section.Characteristics&0x20000000:continue
                    raw=section.get_data()
                    for at in range(0,len(raw)-7,8):
                        pointer=struct.unpack_from('<Q',raw,at)[0];rva=pointer-pe.OPTIONAL_HEADER.ImageBase;s=pe.get_section_by_rva(rva)
                        if s and s.Characteristics&0x20000000:targets.add(rva);origins.setdefault(rva,[]).append(section.VirtualAddress+at)
                starts=targets|{e.struct.BeginAddress for e in entries};coverage=[];pending=list(targets);seen=set()
                while pending:
                    target=pending.pop()
                    if target in seen:continue
                    seen.add(target)
                    if any(e.struct.BeginAddress<=target<e.struct.EndAddress for e in entries):coverage.append(dict(rva=target,classification='unwind-table',pointer_origins=origins.get(target,[])))
                    else:
                        instructions,tails=helpers.leaf_paths(pe,target,starts);coverage.append(dict(rva=target,classification='leaf',instructions=instructions,tail_targets=sorted(tails),pointer_origins=origins.get(target,[])));starts|=tails;pending.extend(tails)
                previous=0
                for e in entries:
                    assert previous<=e.struct.BeginAddress<e.struct.EndAddress and e.unwindinfo.Version==1 and e.unwindinfo.Flags==0
                    section=pe.get_section_by_rva(e.struct.UnwindData);assert section and not section.Characteristics&0x80000000;previous=e.struct.EndAddress
            else:coverage=[]
            records.append(dict(arch=arch,name=name,**fact,imports=imports,exports=exports,unwind_entries=len(entries),x64_code_targets=len(targets) if arch=='x64' else 0,coverage=sorted(coverage,key=lambda x:x['rva']),pe_executions=0))
    result=dict(result='four-default-image-filter-PEs-statically-checked',artifacts=records,pe_executions=0,driver_complete=False);save('windows-audit.json',result);return result
if __name__=='__main__':
    original=originals();result=pe_audit();print(json.dumps(dict(original_functions=sum(len(r['functions']) for r in original['originals']),artifacts=[dict(arch=r['arch'],name=r['name'],bytes=r['bytes'],unwind_entries=r['unwind_entries'],code_targets=r['x64_code_targets']) for r in result['artifacts']])))
