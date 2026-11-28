"""Pin original status message code and statically audit the four independent PEs."""
from pathlib import Path
import csv,hashlib,importlib.util,json,struct,sys
import capstone,pefile
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2];sys.path.insert(0,str(ROOT))
from tools.build_status_gui_win32 import EXPORTS
spec=importlib.util.spec_from_file_location('unwind',HERE.parent/'windows-unwind/audit.py')
helpers=importlib.util.module_from_spec(spec);spec.loader.exec_module(helpers)
_integer_volatile=helpers.is_volatile
helpers.is_volatile=lambda name:_integer_volatile(name) or name in {f'xmm{i}' for i in range(6)}
# The generated v4 record codec is a larger true leaf. Retain all existing
# stack/nonvolatile/CALL/CFG checks while extending the bounded search window.
import inspect
_leaf_source=inspect.getsource(helpers.leaf_paths).replace('rva+512','rva+65536').replace('len(seen) <= 128','len(seen) <= 4096')
_leaf_namespace=dict(vars(helpers));_leaf_namespace['is_volatile']=helpers.is_volatile
exec(compile(_leaf_source,__file__,'exec'),_leaf_namespace)
helpers.leaf_paths=_leaf_namespace['leaf_paths']
def sha(blob):return hashlib.sha256(blob).hexdigest()
def save(name,value):(HERE/name).write_text(json.dumps(value,indent=2)+'\n')
def originals():
    import re
    records=[]
    for arch,folder,version in (('x86','drv32','14c-6473eb186a'),('x64','drv64','8664-3a157509c3')):
        path=ROOT/'extracted'/folder/'HPM1210SM.exe';blob=path.read_bytes();pe=pefile.PE(data=blob);base=pe.OPTIONAL_HEADER.ImageBase
        directory=ROOT/'analysis/full-driver/decompiled'/('HPM1210SM.exe-'+version);source=(directory/'pseudocode.c').read_text()
        sizes={int(r['address'],16)-base:int(r['bytes']) for r in csv.DictReader((directory/'functions.tsv').open(),delimiter='\t')}
        blocks={int(m[1],16)-base:m.group() for m in re.finditer(r'/\* Address: ([0-9a-f]+) Name:.*?(?=/\* Address:|\Z)',source,re.S)}
        targets={rva for rva,body in blocks.items() if 'CartData' in body or 'CurrCart' in body}
        slots={}
        if arch=='x64':
            targets|={0xd3f0,0x4dc0,0x8370,0x85c0,0x7b90,0x8dc0,0x9030,0xa640,0xeb10}
            slots={hex(o):pe.get_qword_at_rva(0x61e98+o)-base for o in range(0xe0,0x1f0,8)};targets.update(slots.values())
        else:targets|={0x8970,0x4160,0x9880}
        md=capstone.Cs(capstone.CS_ARCH_X86,capstone.CS_MODE_32 if arch=='x86' else capstone.CS_MODE_64);functions=[]
        for rva in sorted(targets):
            code=pe.get_data(rva,sizes[rva]);name=f'{arch}-{rva:x}.asm'
            (HERE/name).write_text(''.join(f'{i.address:x}\t{i.bytes.hex()}\t{i.mnemonic}\t{i.op_str}\n' for i in md.disasm(code,base+rva)))
            functions.append(dict(rva=rva,bytes=len(code),sha256=sha(code),disassembly=name))
        records.append(dict(arch=arch,path=str(path.relative_to(ROOT)),bytes=len(blob),sha256=sha(blob),functions=functions,
                            decompiler_sha256=sha((directory/'pseudocode.c').read_bytes()),x64_controller_slots=slots))
    result=dict(result='original-alert-controller-and-cartridge-static-contract-pinned',originals=records,
        code_blocks=sum(len(r['functions']) for r in records),
        mask=dict(default=7,errors_bit=1,information_bit=2,warnings_bit=4,all_disabled='mask&7 == 0',information_filter='status==0x283c',errors_filter='signed status>0x28a2'),
        status_setting='only a valid zero disables category2; initialize and EndDoc category0 still processed',
        initialization='category0 subcode0/1 updates printer/port and AlertMask; category0 subcode4 marks ending and closes automatic dialogs',
        duplicates='one dialog per type, not one per status',history=dict(version=4,records=5,record_bytes=56,total_bytes=280,
            fields=dict(id=0,first=8,due0=16,flags=[24,28,32,36],due1=40,due2=48),replacement='first id0 slot, else oldest first timestamp',
            cooldown_seconds=dict(type4=1209600,type30=1209600,type31=630720000),once_flags=dict(type6=0,type7=1,type8=2,type29=2,type25='any flag prevents; set flag3')),
        differences=['independent English text windows, not original resources/bitmaps, retail links, localization or all button actions',
                     'no default EWS initial serial query or cancel-button implementation; missing_effects records missing hooks',
                     'validated DWORD and registry type/size, exact 280-byte history; operational failures stop affected controller work',
                     'spooler handles use PRINTER_ACCESS_ADMINISTER for settings writes; no automatic elevation',
                     'settings partial success is retained and reported; no false saved result',
                     'WM_NCDESTROY confirms release; unknown destruction quarantines the view and callback state',
                     'corrected raw CLI splitter selected by standalone application',
                     'EOF is not fabricated as EndDoc; existing dialogs remain until dismissal',
                     'original C++ ABI, monitor launcher, physical/Windows validation remain open'],
        original_executions=0,GUI='partial independent text UI',launcher=False,driver_complete=False)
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
            pe=pefile.PE(data=blob);dll=name.endswith('.dll');application=name=='m1136-status.exe'
            assert pe.FILE_HEADER.Machine==(0x14c if arch=='x86' else 0x8664)
            assert not pe.OPTIONAL_HEADER.DATA_DIRECTORY[9].Size and not pe.OPTIONAL_HEADER.DATA_DIRECTORY[13].Size
            assert pe.OPTIONAL_HEADER.DllCharacteristics&0x140==0x140
            assert not any(s.Characteristics&0xa0000000==0xa0000000 for s in pe.sections)
            imports=helpers.imports(pe);exports=helpers.exports(pe)
            assert {k:len(v) for k,v in imports.items()}==({'KERNEL32.dll':28,'USER32.dll':12,'ADVAPI32.dll':5,'WINSPOOL.DRV':4} if dll else {'KERNEL32.dll':31,'USER32.dll':17,'ADVAPI32.dll':5,'WINSPOOL.DRV':4} if application else {'KERNEL32.dll':19,'USER32.dll':1})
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
                        try:instructions,tails=helpers.leaf_paths(pe,target,starts)
                        except AssertionError:
                            print(json.dumps(dict(artifact=name,arch=arch,target=hex(target),origins=origins.get(target,[]),next_start=hex(min([t for t in starts if t>target],default=0)))))
                            raise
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
    result=dict(result='six-status-GUI-PEs-statically-checked',artifacts=records,SDK_layout_offsets_per_architecture=26,SDK_sizes_per_architecture=4,pe_executions=0,driver_complete=False)
    save('windows-audit.json',result);return result
if __name__=='__main__':
    a=originals();b=windows()
    print(json.dumps(dict(code_blocks=a['code_blocks'],artifacts=[dict(arch=r['arch'],name=r['name'],bytes=r['bytes'],unwind=r['unwind_entries'],targets=r['x64_initial_targets'],coverage=len(r['coverage'])) for r in b['artifacts']])))
