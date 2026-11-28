"""Pin original USB EWS discovery/locking/IOCTL contracts and audit current PEs."""
from pathlib import Path
import csv,hashlib,importlib.util,inspect,json,re,sys
import capstone,pefile
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2];sys.path.insert(0,str(ROOT))
def sha(b):return hashlib.sha256(b).hexdigest()
def original():
    records=[];guids=[]
    for arch,folder,version,upper_version,kernel_version in (
        ('x86','drv32','14c-51f8610a56','14c-75d3973d1e','14c-b64244d273'),
        ('x64','drv64','8664-0a140cc35f','8664-9990260ebe','8664-0e6dfdd66c')):
        lower=ROOT/'extracted/catalog'/('x32' if arch=='x86' else 'x64')/'mvusbews.dll'
        for kind,path,package in (('bulk',lower,'mvusbews.dll-'+version),
            ('upper',ROOT/'extracted'/folder/'mvhlewsi.dll','mvhlewsi.dll-'+upper_version),
            ('kernel',lower.with_suffix('.sys'),'mvusbews.sys-'+kernel_version)):
            blob=path.read_bytes();pe=pefile.PE(data=blob);base=pe.OPTIONAL_HEADER.ImageBase
            directory=ROOT/'analysis/full-driver/decompiled'/package;source=(directory/'pseudocode.c').read_text()
            sizes={int(r['address'],16)-base:int(r['bytes']) for r in csv.DictReader((directory/'functions.tsv').open(),delimiter='\t')}
            blocks={int(m[1],16)-base:m.group() for m in re.finditer(r'/\* Address: ([0-9a-f]+) Name:.*?(?=/\* Address:|\Z)',source,re.S)}
            selected=set()
            if kind=='bulk':
                names={'OpenBulk','CloseBulk','ReadBulk','WriteBulk','GetTimeout','SetTimeout','GetLastStatus'}
                selected|={e.address for e in pe.DIRECTORY_ENTRY_EXPORT.symbols if e.name and e.name.decode() in names}
                selected|={r for r,b in blocks.items() if 'SetupDiGetClassDevsA' in b and 'PortName' in b}
                m=re.search(r'SetupDiGetClassDevsA\(\(GUID \*\)&DAT_([0-9a-f]+)',source);assert m
                rva=int(m[1],16)-base;guid=pe.get_data(rva,16);guids.append(guid)
            elif kind=='upper':
                names={'OpenEWS_W','OpenEWSPort_W','CloseEWS'}
                selected|={e.address for e in pe.DIRECTORY_ENTRY_EXPORT.symbols if e.name and e.name.decode() in names}
                selected|={r for r,b in blocks.items() if any(t in b for t in ('{11EF4920-F691-470b-AD55-DEFF58739895}', '"_mutex"','L"mvusbews.dll"'))}
            else:
                selected|={r for r,b in blocks.items() if '0x22a008' in b or ('10000' in b and ('0x34)' in b or '0x54)' in b))}
            assert selected
            md=capstone.Cs(capstone.CS_ARCH_X86,capstone.CS_MODE_32 if arch=='x86' else capstone.CS_MODE_64);functions=[]
            for rva in sorted(selected):
                code=pe.get_data(rva,sizes[rva]);name=f'{arch}-{kind}-{rva:x}.asm'
                (HERE/name).write_text(''.join(f'{i.address:x}\t{i.bytes.hex()}\t{i.mnemonic}\t{i.op_str}\n' for i in md.disasm(code,base+rva)))
                functions.append(dict(rva=rva,bytes=len(code),sha256=sha(code),disassembly=name))
            records.append(dict(arch=arch,kind=kind,path=str(path.relative_to(ROOT)),sha256=sha(blob),
                decompiler_sha256=sha((directory/'pseudocode.c').read_bytes()),functions=functions))
    assert len(guids)==2 and guids[0]==guids[1]==bytes.fromhex('3db4f44c344895459d599f1feb68b4d1')
    result=dict(result='original-native-EWS-discovery-and-lifetime-statically-pinned',originals=records,
        code_blocks=sum(len(r['functions']) for r in records),interface_GUID='4cf4b43d-4834-4595-9d59-9f1feb68b4d1',
        topology='EWS devnode parent -> sibling function -> first grandchild -> hardware PortName',
        outer_mutex='Global\\{11EF4920-F691-470b-AD55-DEFF58739895}_PORT_mutex',
        bulk_mutex='Global\\'+r'interface DevicePath with first four characters removed',
        device_open=dict(access=0xc0000000,share=1,creation=3,flags=0),
        get_timeout=dict(ioctl=0x22600c,input_bytes=4,output_bytes=4,selectors=[0,1,2,3]),
        set_timeout=dict(ioctl=0x22a008,input_bytes=8,output_bytes=0,all_selector=3),
        differences=['direct GetPrinterW2 for the specified local USB single-port queue instead of all-printer enumeration',
            'Unicode SetupAPI/configuration-manager calls and bounded validated strings/buffers',
            'unique matching EWS interface required; incomplete/ambiguous topology fails before command I/O',
            '5000ms default waits instead of original 90000ms outer wait and lower SetOpenTimeout5000 multiplied by1000',
            'abandoned mutex owns a lock to release but does not authorize device command I/O',
            'snapshot/restore all three driver timeout selectors; failed cleanup or pending results quarantine original state',
            'compatible kernel provider required; its implementation/installation and Windows/physical validation remain open'],
        original_executions=0,pe_executions=0,driver_complete=False)
    (HERE/'original-contract.json').write_text(json.dumps(result,indent=2)+'\n');return result
def windows():
    spec=importlib.util.spec_from_file_location('old_status_audit',HERE.parent/'status-controller/audit.py')
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    namespace=dict(vars(module));namespace['HERE']=HERE
    namespace['save']=lambda name,value:(HERE/name).write_text(json.dumps(value,indent=2)+'\n')
    source=inspect.getsource(module.windows)
    old="{'KERNEL32.dll':28,'USER32.dll':12,'ADVAPI32.dll':5,'WINSPOOL.DRV':4}"
    new="{'KERNEL32.dll':31,'USER32.dll':12,'ADVAPI32.dll':5,'WINSPOOL.DRV':5,'SETUPAPI.dll':7,'CFGMGR32.dll':4}"
    assert old in source;source=source.replace(old,new)
    old="{'KERNEL32.dll':31,'USER32.dll':17,'ADVAPI32.dll':5,'WINSPOOL.DRV':4}"
    new="{'KERNEL32.dll':34,'USER32.dll':17,'ADVAPI32.dll':5,'WINSPOOL.DRV':5,'SETUPAPI.dll':7,'CFGMGR32.dll':4}"
    assert old in source;source=source.replace(old,new)
    source=source.replace('SDK_layout_offsets_per_architecture=26','SDK_layout_offsets_per_architecture=39').replace('SDK_sizes_per_architecture=4','SDK_sizes_per_architecture=8')
    exec(compile(source,__file__,'exec'),namespace);return namespace['windows']()
if __name__=='__main__':
    a=original();b=windows();print(json.dumps(dict(original_code_blocks=a['code_blocks'],
        artifacts=[dict(arch=r['arch'],name=r['name'],bytes=r['bytes'],unwind=r['unwind_entries'],coverage=len(r['coverage'])) for r in b['artifacts']])))
