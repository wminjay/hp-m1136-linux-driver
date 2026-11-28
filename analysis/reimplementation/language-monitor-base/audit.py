"""Pin original base monitor contracts and statically inspect provisional PEs."""
from pathlib import Path
import csv,hashlib,importlib.util,json,struct
import capstone,pefile
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
spec=importlib.util.spec_from_file_location('unwind_helpers',HERE.parent/'windows-unwind/audit.py');helpers=importlib.util.module_from_spec(spec);spec.loader.exec_module(helpers)
def sha(b):return hashlib.sha256(b).hexdigest()
def read(p):return json.loads(p.read_text())
def save(n,v):(HERE/n).write_text(json.dumps(v,indent=2)+'\n')
def originals():
    layouts={'x86':('drv32','14c-f6ada9fbe1',0x223c0,0x223fc,0x24550,[0x8670,0x8710,0x87c0,0x8810,0xa830]),'x64':('drv64','8664-45b4c73421',0x5e9c0,0x60ae0,0x60bf0,[0xcd50,0xcf90,0xd0a0,0x10a40])};records=[]
    for arch,(folder,version,public,private,overrides,extra) in layouts.items():
        path=ROOT/'extracted'/folder/'HPM1210LM.dll';blob=path.read_bytes();pe=pefile.PE(data=blob);base=pe.OPTIONAL_HEADER.ImageBase;width=4 if arch=='x86' else 8;word='I' if width==4 else 'Q'
        raw=pe.get_data(public,15*width);size=struct.unpack_from('<I',raw)[0];assert size==14*width
        slots=[v-base if v else 0 for v in struct.unpack_from('<'+14*word,raw,width)]
        internal=pe.get_data(private,13*width);legacy=[v-base if v else 0 for v in struct.unpack('<'+13*word,internal)]
        assert legacy[:9]==slots[:9] and legacy[9:]==[slots[10],slots[11],slots[12],slots[13]]
        live={i:rva for i,rva in enumerate(slots) if rva};assert set(live)=={2,3,4,5,6,7,12}
        replacement=[];at=overrides
        while True:
            b=pe.get_data(at,2*width);slot=struct.unpack_from('<I',b)[0]
            if not slot:break
            value=struct.unpack_from('<'+word,b,width)[0]-base;assert 1<=slot<=14;replacement.append(dict(slot=slot,rva=hex(value)));at+=2*width
        assert {r['slot'] for r in replacement}=={3,4,5,6,7,8,13}
        exports={e.name.decode():dict(ordinal=e.ordinal,rva=hex(e.address)) for e in pe.DIRECTORY_ENTRY_EXPORT.symbols};assert {n:v['ordinal'] for n,v in exports.items()}==dict(InitializeMonitorEx=1,InitializePrintMonitor=2)
        source=ROOT/'analysis/full-driver/decompiled'/('HPM1210LM.dll-'+version)/'functions.tsv';sizes={int(r['address'],16)-base:int(r['bytes']) for r in csv.DictReader(source.open(),delimiter='\t')}
        targets=set(live.values())|{int(e['rva'],16) for e in exports.values()}|set(extra);starts=set(sizes)|targets;functions=[]
        dis=capstone.Cs(capstone.CS_ARCH_X86,capstone.CS_MODE_32 if width==4 else capstone.CS_MODE_64)
        for rva in sorted(targets):
            kind='recovered-function' if rva in sizes else 'next-known-entry-span';length=sizes.get(rva) or min(v for v in starts if v>rva)-rva
            code=pe.get_data(rva,length);name=f'{arch}-{rva:x}.asm';(HERE/name).write_text(''.join(f'{i.address:x}\t{i.bytes.hex()}\t{i.mnemonic}\t{i.op_str}\n' for i in dis.disasm(code,base+rva)))
            functions.append(dict(rva=hex(rva),bytes=len(code),sha256=sha(code),span_kind=kind,disassembly=name))
        records.append(dict(arch=arch,path=str(path.relative_to(ROOT)),bytes=len(blob),sha256=sha(blob),exports=exports,public_table=dict(rva=hex(public),bytes=raw.hex(),advertised_monitor_size=size,prefix_slots=14,slots=[hex(v) if v else 0 for v in slots]),legacy_table=dict(rva=hex(private),bytes=internal.hex(),slots=[hex(v) if v else 0 for v in legacy]),overrides=dict(rva=hex(overrides),bytes=pe.get_data(overrides,at-overrides+2*width).hex(),entries=replacement),functions=functions,original_executed=False))
    result=dict(originals=records,original_executions=0,base_contract=dict(NT_source_data_slot=12,legacy_data_slot=11,NT_timeouts_cleared=True,NT_level1_output_file_cleared=True,DI_CHANNEL=1,end_set_job_command=7,end_ignores_lower_result=True),full_monitor_implemented=False)
    save('original-contract.json',result);return result
def pe_audit():
    records=[]
    for arch in ('x86','x64'):
        directory=HERE/('windows-'+arch);build=read(directory/'build-result.json');assert all(c['wait']==0 for c in build['commands'])
        for n,h in build['sources'].items():
            path=ROOT/n if n.startswith('test_') else ROOT/'driver_reimplementation/native'/n;assert sha(path.read_bytes())==h,n
        for name,fact in build['artifacts'].items():
            blob=(directory/name).read_bytes();assert len(blob)==fact['bytes'] and sha(blob)==fact['sha256'];pe=pefile.PE(data=blob);dll=name.endswith('.dll')
            assert pe.FILE_HEADER.Machine==(0x14c if arch=='x86' else 0x8664) and not pe.OPTIONAL_HEADER.DATA_DIRECTORY[9].Size and not pe.OPTIONAL_HEADER.DATA_DIRECTORY[13].Size
            assert not any(s.Characteristics&0xa0000000==0xa0000000 for s in pe.sections)
            imports=helpers.imports(pe);exports=helpers.exports(pe);assert set(imports)=={'KERNEL32.dll'} and sum(map(len,imports.values()))==(5 if dll else 7)
            if dll:
                assert not pe.OPTIONAL_HEADER.AddressOfEntryPoint
                assert {k:v['ordinal'] for k,v in exports.items()}=={'M1136LM'+n:i for i,n in enumerate(('Open','Start','Write','Read','End','Close','Data'),1)}
            entries=getattr(pe,'DIRECTORY_ENTRY_EXCEPTION',[]);targets={v['rva'] for v in exports.values()};origins={};coverage=[]
            if pe.OPTIONAL_HEADER.AddressOfEntryPoint:targets.add(pe.OPTIONAL_HEADER.AddressOfEntryPoint)
            if arch=='x64':
                for section in pe.sections:
                    if section.Characteristics&0x80000000 or section.Characteristics&0x20000000:continue
                    data=section.get_data()
                    for at in range(0,len(data)-7,8):
                        rva=struct.unpack_from('<Q',data,at)[0]-pe.OPTIONAL_HEADER.ImageBase;s=pe.get_section_by_rva(rva)
                        if s and s.Characteristics&0x20000000:targets.add(rva);origins.setdefault(rva,[]).append(section.VirtualAddress+at)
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
    result=dict(result='four-provisional-language-monitor-base-PEs-statically-checked',artifacts=records,original_monitor_exports=False,pe_executions=0,driver_complete=False);save('windows-audit.json',result);return result
def client_callbacks():
    # The probe stores callback addresses on its stack using RIP-relative LEA,
    # so scanning only read-only tables would miss these five function targets.
    path=HERE/'windows-x64/test-language-monitor.exe';blob=path.read_bytes();pe=pefile.PE(data=blob);origins={}
    md=capstone.Cs(capstone.CS_ARCH_X86,capstone.CS_MODE_64);md.detail=True
    for section in pe.sections:
        if not section.Characteristics&0x20000000:continue
        for ins in md.disasm(section.get_data(),section.VirtualAddress):
            if ins.mnemonic!='lea':continue
            for op in ins.operands:
                if op.type!=capstone.x86.X86_OP_MEM or op.mem.base!=capstone.x86.X86_REG_RIP:continue
                target=ins.address+ins.size+op.mem.disp;s=pe.get_section_by_rva(target)
                if s and s.Characteristics&0x20000000:origins.setdefault(target,[]).append(dict(rva=ins.address,bytes=ins.bytes.hex(),operands=ins.op_str))
    assert len(origins)==5,origins
    entries=pe.DIRECTORY_ENTRY_EXCEPTION;targets=set(origins)|{pe.OPTIONAL_HEADER.AddressOfEntryPoint};starts=targets|{e.struct.BeginAddress for e in entries};coverage=[];pending=list(targets);seen=set()
    while pending:
        target=pending.pop()
        if target in seen:continue
        seen.add(target)
        if any(e.struct.BeginAddress<=target<e.struct.EndAddress for e in entries):coverage.append(dict(rva=target,classification='unwind-table'))
        else:
            instructions,tails=helpers.leaf_paths(pe,target,starts);coverage.append(dict(rva=target,classification='leaf',instructions=instructions,tail_targets=sorted(tails)));starts|=tails;pending.extend(tails)
    result=dict(result='x64-probe-entry-and-five-stack-installed-callbacks-statically-checked',path=str(path.relative_to(ROOT)),sha256=sha(blob),callback_origins={hex(k):v for k,v in origins.items()},coverage=sorted(coverage,key=lambda x:x['rva']),pe_executions=0)
    save('client-callback-audit.json',result);return result
if __name__=='__main__':
    a=originals();b=pe_audit();c=client_callbacks();print(json.dumps(dict(original_blocks=sum(len(r['functions']) for r in a['originals']),artifacts=[dict(arch=r['arch'],name=r['name'],bytes=r['bytes'],unwind_entries=r['unwind_entries'],initial_targets=r['x64_initial_targets'],coverage=len(r['coverage'])) for r in b['artifacts']],probe_callback_targets=len(c['callback_origins']))))
