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
        ('x86','drv32','14c-f6ada9fbe1',[0x1010,0x11a0,0x1700,0x26f0,0x28b0,0x2ab0,0x34c0,0x3a30,0x4570,0x4610,0x7760,0x8900,0xa7d0,0xa830,0x4740,0x4940,0x49d0,0x4a60,0x4a90,0x3d80,0x3f10]),
        ('x64','drv64','8664-45b4c73421',[0x11a0,0x1330,0x1940,0x32b0,0x34e0,0x3990,0x4740,0x5310,0x6cb0,0x6d60,0xb840,0xda70,0x10980,0x10a40,0x10d50,0x11740,0x7910,0x7c00,0x7cd0,0x7d90,0x7e50,0x5900,0x5ae0])):
        path=ROOT/'extracted'/folder/'HPM1210LM.dll';blob=path.read_bytes();pe=pefile.PE(data=blob);base=pe.OPTIONAL_HEADER.ImageBase
        source=ROOT/'analysis/full-driver/decompiled'/('HPM1210LM.dll-'+version)/'functions.tsv'
        sizes={int(r['address'],16)-base:int(r['bytes']) for r in csv.DictReader(source.open(),delimiter='\t')}
        starts=set(sizes)|set(targets)
        dis=capstone.Cs(capstone.CS_ARCH_X86,capstone.CS_MODE_32 if arch=='x86' else capstone.CS_MODE_64);functions=[]
        for rva in targets:
            length=({0x4a60:0x22,0x4a90:0x63}.get(rva) if arch=='x86' else None) or sizes.get(rva) or min(x for x in starts if x>rva)-rva;code=pe.get_data(rva,length);name=f'{arch}-{rva:x}.asm'
            (HERE/name).write_text(''.join(f'{i.address:x}\t{i.bytes.hex()}\t{i.mnemonic}\t{i.op_str}\n' for i in dis.disasm(code,base+rva)))
            functions.append(dict(rva=rva,bytes=len(code),sha256=sha(code),disassembly=name))
        records.append(dict(arch=arch,path=str(path.relative_to(ROOT)),bytes=len(blob),sha256=sha(blob),functions=functions))
    tables=[]
    prior=json.loads((HERE.parent/'language-monitor-base/original-contract.json').read_text())
    for record in prior['originals']:
        arch=record['arch'];pe=pefile.PE(str(ROOT/'extracted'/('drv32' if arch=='x86' else 'drv64')/'HPM1210LM.dll'))
        row={'arch':arch}
        for key in ('public_table','legacy_table','overrides'):
            fact=record[key];rva=int(fact['rva'],16);data=bytes.fromhex(fact['bytes']);assert pe.get_data(rva,len(data))==data
            row[key]=fact
        tables.append(row)
    result=dict(result='original-HTTP-shared-and-factory-static-contract-pinned',artifacts=records,code_blocks=sum(len(r['functions']) for r in records),tables=tables,
        exported_names={'InitializeMonitorEx':1,'InitializePrintMonitor':2},legacy_slots=13,NT_slots=14,
        monitor_size_bytes={'x86':56,'x64':112},MONITOREX_bytes={'x86':60,'x64':120},
        kind3_counter={'StartDoc_increments':1,'EndDoc_completion_calls':2,'modeled_remaining':0xffffffff,'asserted_EOJ_hook_return':0,
                       'actual_original_Windows_reachability':'not executed', 'native_factory_policy':'consume once per admitted state; explicit deviation; raw mode still available'},
        differences=['NT-only implementation; Windows 5.x/ANSI not verified','broker created eagerly at upper OpenPortEx','resident module references and confirmed joined shutdown','queue rename rejected while using original port owner','document notification bounded to 2045 UTF16 units','factory lifecycle counts once per admitted state while preserving raw compatibility and all job controls','PJLPass/AppRequest use original forced-class3 dispatch; HTTP uses native mapping consumer','HTTP requires matching owner SIDs and bounded initial RW mapping extent','HTTP bindings use fresh unnamed state instead of carrying previous named-job state','HTTP failures block uncertain output; native stop has priority over simultaneous requests; unexpected peer exit fails1067','status-server executable and mapping producer not supplied'],
        original_executions=0,driver_complete=False)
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
            imports=helpers.imports(pe);exports=helpers.exports(pe);assert set(imports)==({'KERNEL32.dll','MSVCRT.dll','ADVAPI32.dll'} if dll else {'KERNEL32.dll'}) and sum(map(len,imports.values()))==(61 if dll else 7)
            if dll:assert imports['MSVCRT.dll']==['rand','strtod']
            if dll:
                assert not pe.OPTIONAL_HEADER.AddressOfEntryPoint
                assert {k:v['ordinal'] for k,v in exports.items()}=={'InitializeMonitorEx':1,'InitializePrintMonitor':2,'M1136LMFactorySnapshot':3}
            entries=getattr(pe,'DIRECTORY_ENTRY_EXCEPTION',[]);targets={v['rva'] for v in exports.values()};origins={};coverage=[]
            if pe.OPTIONAL_HEADER.AddressOfEntryPoint:targets.add(pe.OPTIONAL_HEADER.AddressOfEntryPoint)
            if arch=='x64':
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
                    if any(e.struct.BeginAddress<=target<e.struct.EndAddress for e in entries):coverage.append(dict(rva=target,classification='unwind-table',origins=origins.get(target,[])))
                    else:
                        instructions,tails=helpers.leaf_paths(pe,target,starts);coverage.append(dict(rva=target,classification='leaf',instructions=instructions,tail_targets=sorted(tails),origins=origins.get(target,[])));starts|=tails;pending.extend(tails)
                previous=0
                for e in entries:
                    assert previous<=e.struct.BeginAddress<e.struct.EndAddress and e.unwindinfo.Version==1 and e.unwindinfo.Flags==0
                    s=pe.get_section_by_rva(e.struct.UnwindData);assert s and not s.Characteristics&0x80000000;previous=e.struct.EndAddress
            records.append(dict(arch=arch,name=name,**fact,imports=imports,exports=exports,unwind_entries=len(entries),x64_initial_targets=len(targets) if arch=='x64' else 0,coverage=sorted(coverage,key=lambda x:x['rva']),pe_executions=0))
    result=dict(result='four-native-factory-PEs-statically-checked',artifacts=records,original_monitor_exports=True,pe_executions=0,driver_complete=False);save('windows-audit.json',result);return result
if __name__=='__main__':
    a=originals();b=windows();print(json.dumps(dict(code_blocks=a['code_blocks'],artifacts=[dict(arch=r['arch'],name=r['name'],bytes=r['bytes'],unwind=r['unwind_entries'],targets=r['x64_initial_targets'],coverage=len(r['coverage'])) for r in b['artifacts']])))
