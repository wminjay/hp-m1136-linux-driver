"""Static EndDoc original contracts and partial PE ABI/unwind evidence."""
from pathlib import Path
import csv,hashlib,importlib.util,json,struct
import capstone,pefile
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
spec=importlib.util.spec_from_file_location('unwind',HERE.parent/'windows-unwind/audit.py');helpers=importlib.util.module_from_spec(spec);spec.loader.exec_module(helpers)
def sha(b):return hashlib.sha256(b).hexdigest()
def save(n,v):(HERE/n).write_text(json.dumps(v,indent=2)+'\n')
def originals():
    records=[]
    for arch,folder,version,targets in (
        ('x86','drv32','14c-f6ada9fbe1',[0x34c0,0x3a30,0x64b0,0x6600,0x6680,0x7760,0x7a50,0x7d30,0xb3e0]),
        ('x64','drv64','8664-45b4c73421',[0x4740,0x4910,0x4ad0,0x4cf0,0x5310,0x9b50,0x9c20,0x9e20,0xa1e0,0xb840,0xbac0,0xbdb0,0xc0a0,0xc280,0x119b0])):
        path=ROOT/'extracted'/folder/'HPM1210LM.dll';blob=path.read_bytes();pe=pefile.PE(data=blob);base=pe.OPTIONAL_HEADER.ImageBase
        source=ROOT/'analysis/full-driver/decompiled'/('HPM1210LM.dll-'+version)/'functions.tsv';sizes={int(r['address'],16)-base:int(r['bytes']) for r in csv.DictReader(source.open(),delimiter='\t')};starts=set(sizes)|set(targets)
        dis=capstone.Cs(capstone.CS_ARCH_X86,capstone.CS_MODE_32 if arch=='x86' else capstone.CS_MODE_64);functions=[]
        for rva in targets:
            length=sizes.get(rva) or min(x for x in starts if x>rva)-rva;code=pe.get_data(rva,length);name=f'{arch}-{rva:x}.asm'
            (HERE/name).write_text(''.join(f'{i.address:x}\t{i.bytes.hex()}\t{i.mnemonic}\t{i.op_str}\n' for i in dis.disasm(code,base+rva)))
            functions.append(dict(rva=rva,bytes=len(code),sha256=sha(code),disassembly=name,span_kind='recovered-function' if rva in sizes else 'next-known-entry-span'))
        strings=[]
        literals=(b'@PJL EOJ\n',b'@PJL EOJ NAME = "%d"\n',b'@PJL USTATUSOFF\n',b'@PJL ECHO SYNCEND%X',b'@PJL SET LANG=%s\n',b'RecentChange',b'Tsunami41')
        for literal in literals:
            offset=blob.find(literal);assert offset>=0;strings.append(dict(bytes=literal.hex(),file_offset=offset,rva=pe.get_rva_from_offset(offset)))
        constants=[]
        # Language table is recorded separately on x64; x86 uses helper ab70.
        if arch=='x64':
            table_rva=0x516d0
            for i in range(16):
                rva=table_rva+i*16;data=pe.get_data(rva,16);lang=struct.unpack_from('<H',data)[0];target=struct.unpack_from('<Q',data,8)[0]-base;word=pe.get_string_at_rva(target)
                constants.append(dict(rva=rva,bytes=data.hex(),language_id=lang,name_rva=target,name=word.decode('ascii')))
        records.append(dict(arch=arch,path=str(path.relative_to(ROOT)),bytes=len(blob),sha256=sha(blob),functions=functions,strings=strings,constants=constants,executed=False))
    result=dict(originals=records,code_blocks=sum(len(r['functions']) for r in records),original_executions=0,contract=dict(EOJ_named_kind=1,offline_status_mask=32,offline_only_legacy_platform=True,deleting_status_mask=4,normal_wait_ms=5000,named_wait_ms=500,optional_suffix_null_distinct=True,delayed_named_hook_success=True,hook_success_named_upper_result=0,sync_end_token_uppercase_hex=True,RecentChange_reset_if_nonzero=True,system_lifecycle_services_implemented=False),driver_complete=False);save('original-contract.json',result);return result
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
            imports=helpers.imports(pe);exports=helpers.exports(pe);assert set(imports)=={'KERNEL32.dll'} and sum(map(len,imports.values()))==(8 if dll else 7)
            if dll:
                assert not pe.OPTIONAL_HEADER.AddressOfEntryPoint
                assert {k:v['ordinal'] for k,v in exports.items()}=={'M1136LM'+n:i for i,n in enumerate(('Open','Start','Write','Read','End','Close','Data','StreamBegin','StreamWrite','StreamRead','Prefix','EndConfigure','Finish','EOJ'),1)}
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
    result=dict(result='four-provisional-end-PEs-statically-checked',artifacts=records,original_monitor_exports=False,pe_executions=0,driver_complete=False);save('windows-audit.json',result);return result
if __name__=='__main__':
    a=originals();b=windows();print(json.dumps(dict(code_blocks=a['code_blocks'],artifacts=[dict(arch=r['arch'],name=r['name'],bytes=r['bytes'],unwind=r['unwind_entries'],targets=r['x64_initial_targets'],coverage=len(r['coverage'])) for r in b['artifacts']])))
