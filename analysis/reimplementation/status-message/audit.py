"""Pin original status message code and statically audit the four independent PEs."""
from pathlib import Path
import csv,hashlib,importlib.util,json,struct,sys
import capstone,pefile
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2];sys.path.insert(0,str(ROOT))
from tools.build_status_message_win32 import EXPORTS
spec=importlib.util.spec_from_file_location('unwind',HERE.parent/'windows-unwind/audit.py')
helpers=importlib.util.module_from_spec(spec);spec.loader.exec_module(helpers)
_integer_volatile=helpers.is_volatile
helpers.is_volatile=lambda name:_integer_volatile(name) or name in {f'xmm{i}' for i in range(6)}
def sha(blob):return hashlib.sha256(blob).hexdigest()
def save(name,value):(HERE/name).write_text(json.dumps(value,indent=2)+'\n')
def originals():
    records=[]
    labels=('configuration','outgoing-constructor','request-listener','incoming-constructor','magic-predicate',
            'available-bytes','ANSI-getter','report-field','UTF16-getter','DWORD-getter','bounded-capacity',
            'read-exact','discard','frame-loop','property-decoder')
    for arch,folder,version,expected,targets,magic in (
        ('x86','drv32','14c-6473eb186a','6473eb186a1402bb771ddea0459886a6bb195ed37ae307d42ca272aa274b10c1',
         (0x1e100,0x1ea00,0x1eb40,0x22530,0x22660,0x22710,0x22730,0x22780,0x227e0,0x22830,0x22870,0x22920,0x22a80,0x22b90,0x22d30),0x45110),
        ('x64','drv64','8664-3a157509c3','3a157509c3117809895124b9952d7da5ee1a174add1b025b430e981920b031c9',
         (0x2e540,0x2f840,0x2f990,0x35740,0x358c0,0x358d0,0x358f0,0x35960,0x359f0,0x35a60,0x35ac0,0x35c80,0x35f50,0x36140,0x36550),0x65dc0)):
        path=ROOT/'extracted'/folder/'HPM1210SM.exe';blob=path.read_bytes();assert sha(blob)==expected
        pe=pefile.PE(data=blob);base=pe.OPTIONAL_HEADER.ImageBase;assert pe.get_data(magic,4)==b'ZLMS'
        directory=ROOT/'analysis/full-driver/decompiled'/('HPM1210SM.exe-'+version)
        sizes={int(r['address'],16)-base:int(r['bytes']) for r in csv.DictReader((directory/'functions.tsv').open(),delimiter='\t')}
        md=capstone.Cs(capstone.CS_ARCH_X86,capstone.CS_MODE_32 if arch=='x86' else capstone.CS_MODE_64);functions=[]
        for label,rva in zip(labels,targets):
            code=pe.get_data(rva,sizes[rva]);name=f'{arch}-{rva:x}.asm'
            (HERE/name).write_text(''.join(f'{i.address:x}\t{i.bytes.hex()}\t{i.mnemonic}\t{i.op_str}\n' for i in md.disasm(code,base+rva)))
            functions.append(dict(label=label,rva=rva,bytes=len(code),sha256=sha(code),disassembly=name))
        records.append(dict(arch=arch,path=str(path.relative_to(ROOT)),bytes=len(blob),sha256=sha(blob),functions=functions,
                            magic_rva=magic,decompiler_sha256=sha((directory/'pseudocode.c').read_bytes())))
    result=dict(result='original-status-message-static-contract-pinned',originals=records,code_blocks=30,
        header_DWORDs=['0x534d4c5a','category','subcode','printer_id','payload_bytes'],header_bytes=20,payload_prefix_limit=0x100000,
        filtering='consume and discard entire declared payload before filtering printer_id',
        properties={'0/0':'ACP portName, printerName','0/1':'UTF16LE portName, printerName','0/2':'DWORD jobID, ACP docName',
                    '0/3':'DWORD jobID, UTF16LE docName','0/4':'DWORD jobID','0/5':'DWORD severity, DWORD status',
                    '1/*':'oemMessages and stored oembufferSize','2/3':'DWORD status','2/11':'SerialNumber decimal blackSN',
                    '2/18':'DISPLAY quoted mediaType; quote search offsets 0..10, value at most 80 bytes, empty UNKNOWN'},
        unknown_properties='category and subcode plus raw payload retained; no invented jobID on category2 job events',
        incoming_message_GUID='4ad54a4f-7906-4c40-bb19-03b778a08d4c',outgoing_message_GUID='5db8ad6d-4d3c-4f33-bd1d-bafb50401e7b',
        original_request_reserved_word='DWORD offset12 not initialized before 20-byte WriteFile in either architecture',
        differences=['request reserved DWORD explicitly zero, not process stack bytes',
                     'typed configuration and C callbacks; original CLI parser/C++ zeno bus/GUI not implemented',
                     'overlapped I/O, finite configurable cancellation and owned buffers replace synchronous I/O',
                     'read client requests FILE_WRITE_ATTRIBUTES and requires successful message-read mode',
                     'zero-progress read and partial EOF fail; unknown I/O keeps its original objects until settled',
                     'unterminated/odd strings bounded; original under-read/OOB and report-field NULL write not reproduced',
                     'invalid serial decimal leaves property absent; numeric overflow defined modulo32',
                     'ANSI text retained as encoded bytes; no claim of original ACP-to-wide property conversion',
                     'provisional C request result means confirmed full write; original C++ listener returns false regardless'],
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
            assert set(imports)=={'KERNEL32.dll'} and sum(map(len,imports.values()))==(20 if dll else 18)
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
    result=dict(result='four-status-message-PEs-statically-checked',artifacts=records,pe_executions=0,driver_complete=False)
    save('windows-audit.json',result);return result
if __name__=='__main__':
    a=originals();b=windows()
    print(json.dumps(dict(code_blocks=a['code_blocks'],artifacts=[dict(arch=r['arch'],name=r['name'],bytes=r['bytes'],unwind=r['unwind_entries'],targets=r['x64_initial_targets'],coverage=len(r['coverage'])) for r in b['artifacts']])))
