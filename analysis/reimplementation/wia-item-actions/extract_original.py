"""Static WIA transfer entry/callback evidence from acquired original PEs."""
from pathlib import Path
import hashlib,json,uuid
import capstone,pefile
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
previous=json.loads((HERE.parent/'wia-hardware/original-contract.json').read_text())
regions={'x86':[(0x6cc0,0x7130,'acquire'),(0xaa00,0xaa30,'query-transfer-callback'),(0x5bb0,0x6b20,'stream-acquire'),(0x5a10,0x5bb0,'raw-header'),(0x4ca0,0x4e10,'image-geometry'),(0x7c30,0x7ca0,'write-properties'),(0x80a0,0x8180,'delete-item'),(0xa950,0xa990,'private-context'),(0xace0,0xad70,'notify-item-event')],'x64':[(0x83b0,0x8940,'acquire'),(0x69f0,0x6c20,'raw-header'),(0x6c20,0x8170,'stream-acquire'),(0x97c0,0x9830,'write-properties'),(0x9d50,0x9e90,'delete-item'),(0xdb50,0xdc10,'notify-item-event')]}
checks={'x86':[(0x6d99,'a802'),(0x6dbe,'c70100000000'),(0x6dd9,'c744243403180000'),(0x6e94,'6a09'),(0x7c6b,'8b5210'),(0x7c82,'c7411800000000'),(0x8138,'ff15a4d00010')],'x64':[(0x846e,'41f6c502'),(0x8478,'488b4e68'),(0x8495,'ff10'),(0x84fb,'41891e'),(0x8506,'c744247803180000'),(0x9809,'ff5020'),(0x981a,'c7412000000000'),(0x9826,'b857000780')]}
iid='a9d2ee89-2ce5-4ff0-8adb-c961d1d774ca';iid_bytes=uuid.UUID(iid).bytes_le
result=dict(originals={},callback_iid=iid,transfer_callback_offset=dict(x86=88,x64=104),callback_slots=dict(query=0,next_stream=3,send_message=4),stream_write_slot=4,
    read_multiple_ids=[0x1803,0x1804,0x1805,0x1806,0x1807,0x1808,0x1007,0x180a,0x180b],download_flag=2,upload_flag=4,
    device_error='unchanged for invalid/category/QI failure; cleared after successful callback query',
    original_executions=0,physical_scan_executed=False)
for arch,functions in regions.items():
    facts={k:v for k,v in previous['originals'][arch].items() if k in ('path','sha256','strings','string_tables')}
    raw=(ROOT/facts['path']).read_bytes();assert hashlib.sha256(raw).hexdigest()==facts['sha256'];p=pefile.PE(data=raw)
    d=capstone.Cs(capstone.CS_ARCH_X86,capstone.CS_MODE_32 if arch=='x86' else capstone.CS_MODE_64);d.skipdata=True;facts['functions']=[];facts['instruction_checks']=[];facts['functional_strings']={}
    for start,end,label in functions:
        data=p.get_data(start,end-start);name=f'{arch}-{start:x}-{label}.asm'
        text=''.join(f'{i.address:08x}\t{i.bytes.hex()}\t{i.mnemonic}\t{i.op_str}\n' for i in d.disasm(data,p.OPTIONAL_HEADER.ImageBase+start))
        with (HERE/name).open('x') as f:f.write(text)
        facts['functions'].append(dict(rva=hex(start),bytes=end-start,path=name,code_sha256=hashlib.sha256(data).hexdigest()))
    at=raw.find(iid_bytes);assert at>=0;facts['guid_data']={'transfer_callback':dict(rva=hex(p.get_rva_from_offset(at)),bytes=iid_bytes.hex())}
    for rva,expected in checks[arch]:
        b=bytes.fromhex(expected);assert p.get_data(rva,len(b))==b;facts['instruction_checks'].append(dict(rva=hex(rva),bytes=expected))
    tag_rva=0xd864 if arch=='x86' else 0x11ad4
    assert p.get_data(tag_rva,4)==b'WRAW';facts['raw_tag']=dict(rva=hex(tag_rva),bytes='57524157')
    for label,rva in [('item_deleted',0xd77c if arch=='x86' else 0x119e0),('file_category',0xd6cc if arch=='x86' else 0x11930)]:
        facts['guid_data'][label]=dict(rva=hex(rva),bytes=p.get_data(rva,16).hex())
    result['originals'][arch]=facts
with (HERE/'original-contract.json').open('x') as f:json.dump(result,f,indent=2);f.write('\n')
print('2 originals,15 function regions,15 selected instruction checks,6 GUID facts,2 WRAW tags; no execution')
