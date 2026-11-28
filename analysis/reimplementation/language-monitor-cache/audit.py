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
        ('x86','drv32','14c-f6ada9fbe1',[0x89c0,0x8a80,0x9080,0x9260,0x9350,0x9480,0x9840,0x9c50,0x9ce0,0x9d20,0xa130,0xa4b0,0xa520,0xa560,0xa690]),
        ('x64','drv64','8664-45b4c73421',[0xdd20,0xddf0,0xdec0,0xe020,0xe730,0xe960,0xea80,0xebf0,0xeec0,0xf330,0xf7b0,0xf850,0xf8c0,0xfd30,0x101a0,0x10550,0x105f0,0x10660,0x107f0,0x13350])):
        path=ROOT/'extracted'/folder/'HPM1210LM.dll';blob=path.read_bytes();pe=pefile.PE(data=blob);base=pe.OPTIONAL_HEADER.ImageBase
        source=ROOT/'analysis/full-driver/decompiled'/('HPM1210LM.dll-'+version)/'functions.tsv';sizes={int(r['address'],16)-base:int(r['bytes']) for r in csv.DictReader(source.open(),delimiter='\t')};starts=set(sizes)|set(targets)
        dis=capstone.Cs(capstone.CS_ARCH_X86,capstone.CS_MODE_32 if arch=='x86' else capstone.CS_MODE_64);functions=[]
        for rva in targets:
            length=sizes.get(rva) or min(x for x in starts if x>rva)-rva;code=pe.get_data(rva,length);name=f'{arch}-{rva:x}.asm'
            (HERE/name).write_text(''.join(f'{i.address:x}\t{i.bytes.hex()}\t{i.mnemonic}\t{i.op_str}\n' for i in dis.disasm(code,base+rva)))
            functions.append(dict(rva=rva,bytes=len(code),sha256=sha(code),disassembly=name,span_kind='recovered-function' if rva in sizes else 'next-known-entry-span'))
        strings=[]
        literals=(b'UTEnc',b'Table Rock',b'MARSLOGEND',b'GetPrinterDriverDirectoryW')
        for literal in literals:
            offset=blob.find(literal);assert offset>=0;strings.append(dict(bytes=literal.hex(),file_offset=offset,rva=pe.get_rva_from_offset(offset)))
        constants=[]
        for label,rva,length in [('P',0x22430 if arch=='x86' else 0x5ea40,72),('S',0x22478 if arch=='x86' else 0x5ea90,4096),('port_filter',0x1f9c8 if arch=='x86' else 0x556c0,36)]:
            data=pe.get_data(rva,length);constants.append(dict(name=label,rva=rva,bytes=data.hex(),sha256=sha(data)))

        wanted={'OpenPrinterA','ClosePrinter','GetPrinterA','EnumJobsA','SetJobA','SetPrinterA','SetPrinterDataA','GetPrinterDataA'}
        static_spooler_imports={d.dll.decode():[x.name.decode() for x in d.imports if x.name and x.name.decode() in wanted] for d in pe.DIRECTORY_ENTRY_IMPORT if any(x.name and x.name.decode() in wanted for x in d.imports)}
        assert set(static_spooler_imports)=={'WINSPOOL.DRV'} and set(static_spooler_imports['WINSPOOL.DRV'])==wanted
        records.append(dict(arch=arch,path=str(path.relative_to(ROOT)),bytes=len(blob),sha256=sha(blob),functions=functions,strings=strings,constants=constants,static_spooler_imports=static_spooler_imports,executed=False))
    result=dict(originals=records,code_blocks=sum(len(r['functions']) for r in records),original_executions=0,contract=dict(cache_modes=[1,2,3],UTEnc_zero_means=3,UTEnc_invalid_means=0,legacy_chunk_bytes=2048,legacy_workspace_bytes=4096,legacy_logical_block=8,legacy_physical_stride=16,legacy_second_word_offset=8,v2_length_prefix_bytes=4,v2_little_endian=True,v2_padding_original_uninitialized=True,v2_padding_new_zeroed=True,cache_storage_owner_implemented=True,native_IPC_broker_implemented=False,original_files_overwritten_in_place=True,new_staged_files_and_old_backup=True),driver_complete=False);save('original-contract.json',result);return result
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
            imports=helpers.imports(pe);exports=helpers.exports(pe);assert set(imports)==({'KERNEL32.dll','MSVCRT.dll'} if dll else {'KERNEL32.dll'}) and sum(map(len,imports.values()))==(39 if dll else 7)
            if dll:assert imports['MSVCRT.dll']==['rand','strtod']
            if dll:
                assert not pe.OPTIONAL_HEADER.AddressOfEntryPoint
                assert {k:v['ordinal'] for k,v in exports.items()}=={'M1136LM'+n:i for i,n in enumerate(('Open','Start','Write','Read','End','Close','Data','StreamBegin','StreamWrite','StreamRead','Prefix','EndConfigure','Finish','EOJ','SystemPortInit','SystemPortClose','SystemConfigure','SystemDetach','SystemComplete','ReplyInit','ReplyFrame','ReplyBatch','ReplyRun','ReplyStatus','ReplyDuplex','ReplyProperties','WorkerInit','WorkerStart','WorkerJoin','WorkerStop','WorkerBind','WorkerUnbind','WorkerFinish','WorkerSnapshot','WorkerClose','CacheMode','CacheName','CacheKey','CacheBlock','CacheSize','CacheEncode','CacheDecode','CacheInit','CacheStore','CacheWorkerInit','CacheReleaseWorker','CacheClose'),1)}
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
    result=dict(result='four-provisional-cache-PEs-statically-checked',artifacts=records,original_monitor_exports=False,pe_executions=0,driver_complete=False);save('windows-audit.json',result);return result
if __name__=='__main__':
    a=originals();b=windows();print(json.dumps(dict(code_blocks=a['code_blocks'],artifacts=[dict(arch=r['arch'],name=r['name'],bytes=r['bytes'],unwind=r['unwind_entries'],targets=r['x64_initial_targets'],coverage=len(r['coverage'])) for r in b['artifacts']])))
