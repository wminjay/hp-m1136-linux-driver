"""Save static contract evidence from acquired originals; never execute them."""
from pathlib import Path
import hashlib
import json
import re
import struct
import uuid
import capstone
import pefile

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
baseline=json.loads((HERE.parent/'wia-tree/original-contract.json').read_text())
regions={
    'x86':[(0x7130,0x735b,'dispatcher'),(0x8f30,0x9090,'root'),(0x9090,0xa450,'image'),(0xa450,0xa950,'file'),(0xaa30,0xace0,'extension'),(0xb530,0xb5f0,'range'),(0xb5f0,0xb6f0,'long-list'),(0xb8e0,0xbac0,'guid-list'),(0xbac0,0xbcf0,'publish')],
    'x64':[(0x8940,0x8cb0,'dispatcher'),(0xac90,0xb180,'root'),(0xb180,0xce20,'image'),(0xce20,0xd710,'file'),(0xe430,0xe570,'range'),(0xe570,0xe6f0,'long-list'),(0xe8c0,0xeab0,'guid-list')],
}
frames=[[36,27,222,167],[36,221,222,167],[37,418,222,167],[37,614,221,172]]
frame_bytes=struct.pack('<16i',*(v for row in frames for v in row))
guids={'root':'f193526f-59b8-4a26-9888-e16e4f97ce10','film':'fcf65be7-3ce3-4473-af85-f5d37d21b68a'}
instruction_checks={
    'x86':[(0x71d3,'3bc7'),(0x71d5,'7c52'),(0x7332,'81ea57000780'),(0x733f,'81c20b002180'),
           (0x90de,'391db4060110'),(0x8fd6,'6a02'),(0x8ff1,'6a03'),(0x900c,'686cd20010'),
           (0x9beb,'8b7c2444'),(0x9c26,'8bfd'),(0x9c2d,'b813180000'),
           (0xbc18,'b90a000000'),(0xbc30,'8344241428'),(0xbc5b,'e8c2020000'),(0xbc72,'e857020000')],
    'x64':[(0x89fd,'0f88b7000000'),(0x8a15,'0f889f000000'),(0x8c74,'b801002180'),
           (0x8c79,'b90b002180'),(0x8c7e,'81fb57000780'),(0x8c84,'0f44c1'),
           (0xb1d8,'48393dd1b80000'),(0xb20d,'ff5020')],
}
contract=dict(originals={},property_counts=dict(root=4,flatbed=38,feeder=44,film_frame=38,film_unrecognized_name=39,file=10,folder=9,storage=4,derived_file=1,derived_folder=2),
    film_frames=frames,guids=guids,publish_order=['wiasSetItemPropNames','wiasWriteMultiple','wiasSetItemPropAttribs'],
    firmware='N/A',default_resolution=dict(flatbed=75,feeder=300,film=75),default_datatype=3,default_depth=24,
    error_mapping=dict(invalid_argument='0x8021000b',other_failure='0x80210001',success='unchanged'),
    initial_private_context_failure='ignored; zero category produces S_OK without publishing',
    initial_derived_guid_read_failure='ignored; zero category produces S_OK without publishing',
    scan_builder_item_type_failure='ignored',flatbed_supports_child_flag_read='requires S_OK and folder bit',
    filename_extension='last global dot only when its index is positive; uppercase with CharUpperBuffW; NULL filename uses UNDEFINED',
    deskew_maxima='current width and height, including film frame extents',
    buffer_size=0x100000,flags_parameter='ignored',scan_module_guard='DLL module captured at attach, not a hardware SDK handle',
    observed_by='static original instructions and data; no original/runtime differential execution',original_executions=0)
texts=sorted(set(re.findall(r'u"([^"\n]+)"',(ROOT/'driver_reimplementation/native/wia_init.c').read_text())))
for arch,functions in regions.items():
    facts={k:v for k,v in baseline['originals'][arch].items() if k in ('path','sha256','strings','string_tables')}
    raw=(ROOT/facts['path']).read_bytes();assert hashlib.sha256(raw).hexdigest()==facts['sha256']
    pe=pefile.PE(data=raw);mode=capstone.CS_MODE_32 if arch=='x86' else capstone.CS_MODE_64
    decoder=capstone.Cs(capstone.CS_ARCH_X86,mode);decoder.skipdata=True;facts['functions']=[]
    for start,end,label in functions:
        code=pe.get_data(start,end-start);name=f'{arch}-{start:x}-{label}.asm'
        listing=''.join(f'{i.address:08x}\t{i.bytes.hex()}\t{i.mnemonic}\t{i.op_str}\n' for i in decoder.disasm(code,pe.OPTIONAL_HEADER.ImageBase+start))
        with (HERE/name).open('x') as stream:stream.write(listing)
        facts['functions'].append(dict(rva=hex(start),bytes=end-start,path=name,code_sha256=hashlib.sha256(code).hexdigest()))
    facts['functional_strings']={}
    for text in texts:
        at=raw.find(text.encode('utf-16le')+b'\0\0');assert at>=0,(arch,text)
        facts['functional_strings'][text]=hex(pe.get_rva_from_offset(at))
    facts['guid_data']={}
    for name,text in guids.items():
        data=uuid.UUID(text).bytes_le;at=raw.find(data);assert at>=0
        facts['guid_data'][name]=dict(rva=hex(pe.get_rva_from_offset(at)),bytes=data.hex())
    at=raw.find(frame_bytes);assert at>=0;facts['frame_data']=dict(rva=hex(pe.get_rva_from_offset(at)),bytes=frame_bytes.hex())
    facts['instruction_checks']=[]
    for rva,expected in instruction_checks[arch]:
        value=bytes.fromhex(expected);assert pe.get_data(rva,len(value))==value
        facts['instruction_checks'].append(dict(rva=hex(rva),bytes=expected))
    contract['originals'][arch]=facts
with (HERE/'original-contract.json').open('x') as stream:json.dump(contract,stream,indent=2,ensure_ascii=False);stream.write('\n')
print(json.dumps(dict(originals=2,functions=sum(map(len,regions.values())),functional_strings_per_original=len(texts),frame_tables=2,original_executions=0)))
