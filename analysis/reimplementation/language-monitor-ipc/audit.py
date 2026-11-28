"""Pin original reply/reader contracts and audit provisional PEs without execution."""
from pathlib import Path
import csv,hashlib,importlib.util,json,struct
import capstone,pefile
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
spec=importlib.util.spec_from_file_location('unwind',HERE.parent/'windows-unwind/audit.py');helpers=importlib.util.module_from_spec(spec);spec.loader.exec_module(helpers)
# Microsoft x64 calling convention: XMM0 through XMM5 are volatile.
# Keep the older audit immutable; extend its conservative leaf register set here.
_integer_volatile=helpers.is_volatile
helpers.is_volatile=lambda name:_integer_volatile(name) or name in {f'xmm{i}' for i in range(6)}
def sha(b):return hashlib.sha256(b).hexdigest()
def save(n,v):(HERE/n).write_text(json.dumps(v,indent=2)+'\n')
def originals():
    records=[]
    for arch,folder,version,targets in (
        ('x86','drv32','14c-f6ada9fbe1',[0x3f70,0x4430,0x44d0,0x46b0,0x4b00,0x4bb0,0x4c00,0x4d50,0x4d70]),
        ('x64','drv64','8664-45b4c73421',[0x5b50,0x6850,0x6a80,0x6f40,0x7380,0x7480,0x7530,0x76f0,0x7720])):
        path=ROOT/'extracted'/folder/'HPM1210LM.dll';blob=path.read_bytes();pe=pefile.PE(data=blob);base=pe.OPTIONAL_HEADER.ImageBase
        source=ROOT/'analysis/full-driver/decompiled'/('HPM1210LM.dll-'+version)/'functions.tsv'
        sizes={int(r['address'],16)-base:int(r['bytes']) for r in csv.DictReader(source.open(),delimiter='\t')}
        starts=set(sizes)|set(targets)
        dis=capstone.Cs(capstone.CS_ARCH_X86,capstone.CS_MODE_32 if arch=='x86' else capstone.CS_MODE_64);functions=[]
        for rva in targets:
            length=sizes.get(rva) or min(x for x in starts if x>rva)-rva;code=pe.get_data(rva,length);name=f'{arch}-{rva:x}.asm'
            (HERE/name).write_text(''.join(f'{i.address:x}\t{i.bytes.hex()}\t{i.mnemonic}\t{i.op_str}\n' for i in dis.disasm(code,base+rva)))
            functions.append(dict(rva=rva,bytes=len(code),sha256=sha(code),disassembly=name))
        records.append(dict(arch=arch,path=str(path.relative_to(ROOT)),bytes=len(blob),sha256=sha(blob),functions=functions))
    result=dict(result='original-IPC-static-contract-pinned',artifacts=records,code_blocks=sum(len(r['functions']) for r in records),
        frame=dict(magic=0x534d4c5a,header_bytes=20,words=['magic','category','event','port_id','payload_bytes'],byte_order='little-endian',payload='separate named-pipe message'),
        pipe=dict(name='\\\\.\\pipe\\%s; required factory configuration',original_access=2,original_mode=6,original_instances=255,original_buffer_bytes=4096,original_timeout_ms=1000),
        differences=['explicit local-reader ACL instead of null DACL','overlapped cancellation and joined shutdown instead of TerminateThread','bounded write and cancellation waits','copy retained until completion known','header and payload serialized per recipient','short write drops recipient without message replay','any complete recipient counts as delivery instead of the original last-client result','owned broker instead of process-global refcount','255-client resource budget instead of unlimited pipe instances'],
        missing=['status server launch and request path','listener-close plugin','UI default backend','original factory and StartDoc','Windows execution'],original_executions=0,driver_complete=False)
    save('original-contract.json',result);return result
def windows():
    records=[]
    for arch in ('x86','x64'):
        directory=HERE/('windows-'+arch);build=json.loads((directory/'build-result.json').read_text());assert all(c['wait']==0 for c in build['commands'])
        for n,h in build['sources'].items():
            path=ROOT/n if n.startswith('test_') else ROOT/'driver_reimplementation/native'/n;assert sha(path.read_bytes())==h,n
        for name,fact in build['artifacts'].items():
            blob=(directory/name).read_bytes();assert len(blob)==fact['bytes'] and sha(blob)==fact['sha256'];pe=pefile.PE(data=blob);dll=name.endswith('.dll')
            assert pe.FILE_HEADER.Machine==(0x14c if arch=='x86' else 0x8664) and not pe.OPTIONAL_HEADER.DATA_DIRECTORY[9].Size and not pe.OPTIONAL_HEADER.DATA_DIRECTORY[13].Size
            assert not any(s.Characteristics&0xa0000000==0xa0000000 for s in pe.sections)
            imports=helpers.imports(pe);exports=helpers.exports(pe);assert set(imports)==({'KERNEL32.dll','MSVCRT.dll','ADVAPI32.dll'} if dll else {'KERNEL32.dll'}) and sum(map(len,imports.values()))==(45 if dll else 8)
            if dll:assert imports['MSVCRT.dll']==['rand','strtod']
            if dll:
                assert not pe.OPTIONAL_HEADER.AddressOfEntryPoint
                assert {k:v['ordinal'] for k,v in exports.items()}=={'M1136LM'+n:i for i,n in enumerate(('Open','Start','Write','Read','End','Close','Data','StreamBegin','StreamWrite','StreamRead','Prefix','EndConfigure','Finish','EOJ','SystemPortInit','SystemPortClose','SystemConfigure','SystemDetach','SystemComplete','ReplyInit','ReplyFrame','ReplyBatch','ReplyRun','ReplyStatus','ReplyDuplex','ReplyProperties','WorkerInit','WorkerStart','WorkerJoin','WorkerStop','WorkerBind','WorkerUnbind','WorkerFinish','WorkerSnapshot','WorkerClose','CacheMode','CacheName','CacheKey','CacheBlock','CacheSize','CacheEncode','CacheDecode','CacheInit','CacheStore','CacheWorkerInit','CacheReleaseWorker','CacheClose','IpcHeader','IpcInit','IpcNotify','IpcAttach','IpcRelease','IpcStop','IpcClose'),1)}
            entries=getattr(pe,'DIRECTORY_ENTRY_EXCEPTION',[]);targets={v['rva'] for v in exports.values()};origins={};coverage=[]
            if pe.OPTIONAL_HEADER.AddressOfEntryPoint:targets.add(pe.OPTIONAL_HEADER.AddressOfEntryPoint)
            if arch=='x64':
                for section in pe.sections:
                    if section.Characteristics&0x80000000 or section.Characteristics&0x20000000:continue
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
                    if any(e.struct.BeginAddress<=target<e.struct.EndAddress for e in entries):coverage.append(dict(rva=target,classification='unwind-table',origins=origins.get(target,[])))
                    else:
                        instructions,tails=helpers.leaf_paths(pe,target,starts);coverage.append(dict(rva=target,classification='leaf',instructions=instructions,tail_targets=sorted(tails),origins=origins.get(target,[])));starts|=tails;pending.extend(tails)
                previous=0
                for e in entries:
                    assert previous<=e.struct.BeginAddress<e.struct.EndAddress and e.unwindinfo.Version==1 and e.unwindinfo.Flags==0
                    s=pe.get_section_by_rva(e.struct.UnwindData);assert s and not s.Characteristics&0x80000000;previous=e.struct.EndAddress
            records.append(dict(arch=arch,name=name,**fact,imports=imports,exports=exports,unwind_entries=len(entries),x64_initial_targets=len(targets) if arch=='x64' else 0,coverage=sorted(coverage,key=lambda x:x['rva']),pe_executions=0))
    result=dict(result='four-provisional-IPC-PEs-statically-checked',artifacts=records,original_monitor_exports=False,pe_executions=0,driver_complete=False);save('windows-audit.json',result);return result
if __name__=='__main__':
    a=originals();b=windows();print(json.dumps(dict(code_blocks=a['code_blocks'],artifacts=[dict(arch=r['arch'],name=r['name'],bytes=r['bytes'],unwind=r['unwind_entries'],targets=r['x64_initial_targets'],coverage=len(r['coverage'])) for r in b['artifacts']])))
