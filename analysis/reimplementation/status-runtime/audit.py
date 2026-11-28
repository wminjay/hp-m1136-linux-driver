"""Pin original status message code and statically audit the four independent PEs."""
from pathlib import Path
import csv,hashlib,importlib.util,json,struct,sys
import capstone,pefile
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2];sys.path.insert(0,str(ROOT))
from tools.build_status_runtime_win32 import EXPORTS
spec=importlib.util.spec_from_file_location('unwind',HERE.parent/'windows-unwind/audit.py')
helpers=importlib.util.module_from_spec(spec);spec.loader.exec_module(helpers)
_integer_volatile=helpers.is_volatile
helpers.is_volatile=lambda name:_integer_volatile(name) or name in {f'xmm{i}' for i in range(6)}
def sha(blob):return hashlib.sha256(blob).hexdigest()
def save(name,value):(HERE/name).write_text(json.dumps(value,indent=2)+'\n')
def originals():
    records=[]
    for arch,folder,version,targets in (
        ('x86','drv32','14c-6473eb186a',(0x1e100,0x1ec20,0x1b910,0x3c40)),
        ('x64','drv64','8664-3a157509c3',(0x2e540,0x2fb90,0x267a0,0x4610,0x25d00,0x25dd0,0x300d0,0x247a0,0x37200))):
        path=ROOT/'extracted'/folder/'HPM1210SM.exe';blob=path.read_bytes();pe=pefile.PE(data=blob);base=pe.OPTIONAL_HEADER.ImageBase
        directory=ROOT/'analysis/full-driver/decompiled'/('HPM1210SM.exe-'+version)
        sizes={int(r['address'],16)-base:int(r['bytes']) for r in csv.DictReader((directory/'functions.tsv').open(),delimiter='\t')}
        md=capstone.Cs(capstone.CS_ARCH_X86,capstone.CS_MODE_32 if arch=='x86' else capstone.CS_MODE_64);functions=[]
        for rva in targets:
            code=pe.get_data(rva,sizes[rva]);name=f'{arch}-{rva:x}.asm'
            (HERE/name).write_text(''.join(f'{i.address:x}\t{i.bytes.hex()}\t{i.mnemonic}\t{i.op_str}\n' for i in md.disasm(code,base+rva)))
            functions.append(dict(rva=rva,bytes=len(code),sha256=sha(code),disassembly=name))
        record=dict(arch=arch,path=str(path.relative_to(ROOT)),bytes=len(blob),sha256=sha(blob),functions=functions,
                    decompiler_sha256=sha((directory/'pseudocode.c').read_bytes()))
        if arch=='x64':
            slots={offset:pe.get_qword_at_rva(0x66128+offset)-base for offset in (0x48,0x50,0x58,0xa8)}
            assert slots=={0x48:0x25dd0,0x50:0x25d00,0x58:0x300d0,0xa8:0x2e540}
            record['manager_vtable']=dict(rva=0x66128,slots=slots)
        records.append(record)
    result=dict(result='original-status-configuration-static-contract-pinned',originals=records,code_blocks=13,
        grammar='case-sensitive, first equals; ignore empty tokens and empty key; flags are ordinary empty properties; empty values retained',
        specials={'inputPipe':'copy up to 255 UTF16 units into original global 256-unit buffer','printerid':'scan signed decimal into DWORD, failed conversion keeps previous value'},
        raw_splitter='literal space only, no quotes; original passes absolute delimiter index as substring count, clamped to remainder',
        example=dict(line='inputPipe=in outputPipe=out printerid=123',original_outputPipe='out printerid=12',corrected_outputPipe='out',printerid=123),
        differences=['owned copied frames and a bounded lease queue replace borrowed C++ bus properties',
                     'typed C interfaces are independent, not original C++ ABI',
                     'corrected raw split mode explicitly selectable, original end-index behavior remains available',
                     'numeric overflow defined modulo32, invalid conversion preserves previous value',
                     '128 property / 256 argument / 32767 UTF16-unit bounds; oversized inputPipe rejected without CRT termination',
                     'receiver and events are cooperatively stopped and joined; no forced thread termination',
                     'GUI, controller/dialog policy, original startup executable and monitor launcher still open'],
        original_executions=0,GUI=False,launcher=False,driver_complete=False)
    save('original-contract.json',result);return result
def windows():
    records=[]
    for arch in ('x86','x64'):
        directory=HERE/('windows-'+arch);build=json.loads((directory/'build-result.json').read_text())
        assert all(c['wait']==0 for c in build['commands'])
        for name,pin in build['sources'].items():
            path=ROOT/name if name.startswith('test_') else ROOT/'driver_reimplementation/native'/name
            assert sha(path.read_bytes())==pin,name
        for name,fact in build['artifacts'].items():
            blob=(directory/name).read_bytes();assert sha(blob)==fact['sha256'] and len(blob)==fact['bytes']
            pe=pefile.PE(data=blob);dll=name.endswith('.dll')
            assert pe.FILE_HEADER.Machine==(0x14c if arch=='x86' else 0x8664)
            assert not pe.OPTIONAL_HEADER.DATA_DIRECTORY[9].Size and not pe.OPTIONAL_HEADER.DATA_DIRECTORY[13].Size
            assert pe.OPTIONAL_HEADER.DllCharacteristics&0x140==0x140
            assert not any(s.Characteristics&0xa0000000==0xa0000000 for s in pe.sections)
            imports=helpers.imports(pe);exports=helpers.exports(pe)
            assert set(imports)=={'KERNEL32.dll'} and sum(map(len,imports.values()))==(26 if dll else 18)
            assert not any(n.startswith(('Terminate','VirtualProtect','VirtualAlloc')) for ns in imports.values() for n in ns)
            if dll:
                assert not pe.OPTIONAL_HEADER.AddressOfEntryPoint
                assert {n:f['ordinal'] for n,f in exports.items()}=={e[0]:i for i,e in enumerate(EXPORTS,1)}
            else:assert not exports and pe.OPTIONAL_HEADER.AddressOfEntryPoint
            entries=getattr(pe,'DIRECTORY_ENTRY_EXCEPTION',[]);targets={v['rva'] for v in exports.values()};origins={};coverage=[]
            if pe.OPTIONAL_HEADER.AddressOfEntryPoint:targets.add(pe.OPTIONAL_HEADER.AddressOfEntryPoint)
            if arch=='x64':
                assert entries and pe.OPTIONAL_HEADER.DllCharacteristics&0x20
                for section in pe.sections:
                    if section.Characteristics&0x20000000:continue
                    data=section.get_data()
                    for at in range(0,len(data)-7,8):
                        rva=struct.unpack_from('<Q',data,at)[0]-pe.OPTIONAL_HEADER.ImageBase;s=pe.get_section_by_rva(rva)
                        if s and s.Characteristics&0x20000000:targets.add(rva);origins.setdefault(rva,[]).append(section.VirtualAddress+at)
                md=capstone.Cs(capstone.CS_ARCH_X86,capstone.CS_MODE_64);md.detail=True
                for section in pe.sections:
                    if not section.Characteristics&0x20000000:continue
                    for ins in md.disasm(section.get_data(),section.VirtualAddress):
                        if ins.mnemonic!='lea':continue
                        for op in ins.operands:
                            if op.type==capstone.x86.X86_OP_MEM and op.mem.base==capstone.x86.X86_REG_RIP:
                                rva=ins.address+ins.size+op.mem.disp;s=pe.get_section_by_rva(rva)
                                if s and s.Characteristics&0x20000000:targets.add(rva);origins.setdefault(rva,[]).append(ins.address)
                starts=targets|{e.struct.BeginAddress for e in entries};pending=list(targets);seen=set()
                while pending:
                    target=pending.pop()
                    if target in seen:continue
                    seen.add(target)
                    if any(e.struct.BeginAddress<=target<e.struct.EndAddress for e in entries):
                        coverage.append(dict(rva=target,classification='unwind-table',origins=origins.get(target,[])))
                    else:
                        instructions,tails=helpers.leaf_paths(pe,target,starts)
                        coverage.append(dict(rva=target,classification='leaf',instructions=instructions,tail_targets=sorted(tails),origins=origins.get(target,[])))
                        starts|=tails;pending.extend(tails)
                previous=0
                for e in entries:
                    assert previous<=e.struct.BeginAddress<e.struct.EndAddress and e.unwindinfo.Version==1 and e.unwindinfo.Flags==0
                    assert e.struct.BeginAddress+e.unwindinfo.SizeOfProlog<=e.struct.EndAddress
                    s=pe.get_section_by_rva(e.struct.UnwindData);assert s and not s.Characteristics&0x80000000
                    previous=e.struct.EndAddress
            records.append(dict(arch=arch,name=name,**fact,imports=imports,exports=exports,unwind_entries=len(entries),
                                x64_initial_targets=len(targets) if arch=='x64' else 0,coverage=sorted(coverage,key=lambda x:x['rva']),pe_executions=0))
    result=dict(result='four-status-runtime-PEs-statically-checked',artifacts=records,pe_executions=0,driver_complete=False)
    save('windows-audit.json',result);return result
if __name__=='__main__':
    a=originals();b=windows()
    print(json.dumps(dict(code_blocks=a['code_blocks'],artifacts=[dict(arch=r['arch'],name=r['name'],bytes=r['bytes'],unwind=r['unwind_entries'],targets=r['x64_initial_targets'],coverage=len(r['coverage'])) for r in b['artifacts']])))
