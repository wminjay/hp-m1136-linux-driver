"""Static STI hardware initialization evidence; does not execute a PE."""
from pathlib import Path
import hashlib,json,re
import capstone,pefile
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
previous=json.loads((HERE.parent/'wia-init/original-contract.json').read_text())
regions={
    'x86':[(0x5650,0x5820,'sti-initialize'),(0x2be0,0x2cc0,'registry-config'),(0x3eb0,0x3f40,'registry-yes'),(0x3a00,0x3a60,'attach-port'),(0x3a60,0x3ad0,'close-events'),(0x7d70,0x7e00,'feeder-predicate')],
    'x64':[(0x65f0,0x6810,'sti-initialize'),(0x3790,0x3960,'registry-config'),(0x4640,0x46d0,'attach-port'),(0x46d0,0x4770,'close-events')],
}
checks={
    'x86':[(0x5698,'6819000200'),(0x5731,'8b4128'),(0x5737,'6804010000'),(0x574d,'6804000040'),(0x5756,'68000000c0'),(0x5783,'0d00000780'),(0x57f8,'b805400080'),(0x57ff,'b857000780'),(0x7dc5,'80bd4009000000')],
    'x64':[(0x6639,'41b919000200'),(0x66f5,'41b804010000'),(0x66fe,'41ff5350'),(0x671a,'ba000000c0'),(0x671f,'c744242804000040'),(0x6755,'81cb00000780'),(0x67dd,'b805400080'),(0x67e4,'bb57000780')],
}
source=''.join((ROOT/'driver_reimplementation/native'/name).read_text() for name in ('wia_hardware.c','wia_hardware_win32.c'))
strings=sorted(set(re.findall(r'u"([^"\n]+)"',source)))
# C escape sequences in the functional path literal represent single separators.
strings=[text.replace('\\\\','\\') for text in strings]
contract=dict(originals={},device_control_port_slot=10,port_capacity_units=260,storage_capacity_units=260,
    registry_subkey='DeviceData',registry_access='0x20019',registry_values=['StoragePath','ADF','ScrollFeederOnly','Resolutions'],
    boolean_contract='REG_SZ, byte count >1, case-insensitive Yes; other values false',
    resolution_contract='REG_SZ, split on space/comma, up to20 wcstoul(base0) 32-bit unsigned values; original query input byte count is uninitialized',
    create_file=dict(access='0xc0000000',share=0,creation=3,flags='0x40000004'),
    events=dict(count=3,manual_reset=False,initial_state=False,name=None),
    errors=dict(invalid='0x80070057',port='propagate',open='GetLastError OR 0x80070000',second_registry_open='0x80004005'),
    first_registry_open_failure='ignored; no storage fallback',version='ignored',
    feeder_source='ADF boolean, not ScrollFeederOnly; original object byte at x86 offset0x940',
    original_executions=0,physical_scan_executed=False)
for arch,functions in regions.items():
    facts={k:v for k,v in previous['originals'][arch].items() if k in ('path','sha256','strings','string_tables')}
    raw=(ROOT/facts['path']).read_bytes();assert hashlib.sha256(raw).hexdigest()==facts['sha256'];p=pefile.PE(data=raw)
    decoder=capstone.Cs(capstone.CS_ARCH_X86,capstone.CS_MODE_32 if arch=='x86' else capstone.CS_MODE_64);decoder.skipdata=True
    facts['functions']=[];facts['functional_strings']={};facts['instruction_checks']=[]
    for start,end,label in functions:
        data=p.get_data(start,end-start);name=f'{arch}-{start:x}-{label}.asm'
        listing=''.join(f'{i.address:08x}\t{i.bytes.hex()}\t{i.mnemonic}\t{i.op_str}\n' for i in decoder.disasm(data,p.OPTIONAL_HEADER.ImageBase+start))
        with (HERE/name).open('x') as stream:stream.write(listing)
        facts['functions'].append(dict(rva=hex(start),bytes=end-start,path=name,code_sha256=hashlib.sha256(data).hexdigest()))
    for text in strings+['Yes']:
        at=raw.find(text.encode('utf-16le')+b'\0\0');assert at>=0,(arch,text);facts['functional_strings'][text]=hex(p.get_rva_from_offset(at))
    for rva,expected in checks[arch]:
        data=bytes.fromhex(expected);assert p.get_data(rva,len(data))==data;facts['instruction_checks'].append(dict(rva=hex(rva),bytes=expected))
    contract['originals'][arch]=facts
with (HERE/'original-contract.json').open('x') as stream:json.dump(contract,stream,indent=2,ensure_ascii=False);stream.write('\n')
print(json.dumps(dict(originals=2,functions=sum(map(len,regions.values())),instruction_checks=sum(map(len,checks.values())),strings_per_original=len(strings)+1,original_executions=0)))
