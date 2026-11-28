"""Acquire EWS packet templates and pin original functions; audit current PEs."""
from pathlib import Path
import csv,hashlib,importlib.util,json,re,sys
import pefile,capstone
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2];sys.path.insert(0,str(ROOT))
def sha(b):return hashlib.sha256(b).hexdigest()
def original():
    records=[];templates={}
    exported={'GetPage','GetResource','SendResource','SendResourceString','PostPage','PushLedmButtonA','PushLedmButtonW',
              'OpenEWS_W','OpenEWSPort_W','CloseEWS','ReadEWS','WriteEWS','WriteReadEWS','WriteReadEWS2'}
    for arch,folder,base in (('x86','drv32',0x10000000),('x64','drv64',0x180000000)):
        path=ROOT/'extracted'/folder/'mvhlewsi.dll';blob=path.read_bytes();pe=pefile.PE(data=blob)
        assert pe.OPTIONAL_HEADER.ImageBase==base
        directory=ROOT/'analysis/full-driver/decompiled'/('mvhlewsi.dll-'+('14c-75d3973d1e' if arch=='x86' else '8664-9990260ebe'))
        sizes={int(r['address'],16)-base:int(r['bytes']) for r in csv.DictReader((directory/'functions.tsv').open(),delimiter='\t')}
        md=capstone.Cs(capstone.CS_ARCH_X86,capstone.CS_MODE_32 if arch=='x86' else capstone.CS_MODE_64);functions=[]
        for e in pe.DIRECTORY_ENTRY_EXPORT.symbols:
            if not e.name or e.name.decode() not in exported:continue
            code=pe.get_data(e.address,sizes[e.address]);name=arch+'-'+e.name.decode()+'.asm'
            (HERE/name).write_text(''.join(f'{i.address:x}\t{i.bytes.hex()}\t{i.mnemonic}\t{i.op_str}\n' for i in md.disasm(code,base+e.address)))
            functions.append(dict(name=e.name.decode(),ordinal=e.ordinal,rva=e.address,bytes=len(code),sha256=sha(code),disassembly=name))
        candidates=[(m.start(),m.group()[:-1]) for m in re.finditer(rb'[\x09\x0a\x0d\x20-\x7e]{8,}\x00',blob)]
        get=next((o,b) for o,b in candidates if b.startswith(b'GET %s HTTP/1.1\r\nCONTENT-LENGTH: 0'))
        post=next((o,b) for o,b in candidates if b.startswith(b'%s %s HTTP/1.1\r\nCONTENT-LENGTH: %u'))
        button=next((o,b) for o,b in candidates if b.startswith(b'<?xml version="1.0" encoding="UTF-8" ?>\r\n<controlPanel') and b'<button>%s</button>' in b)
        path_control=next((o,b) for o,b in candidates if b==b'/dev/controlPanel.xml')
        generated=dict(serial=get[1]%(b'/DevMgmt/ConsumableConfigDyn.xml',b''),
            cancel=post[1]%(b'POST',path_control[1],len(button[1]%b'cancel'),b'')+(button[1]%b'cancel'))
        templates[arch]=generated
        records.append(dict(arch=arch,path=str(path.relative_to(ROOT)),bytes=len(blob),sha256=sha(blob),
            decompiler_sha256=sha((directory/'pseudocode.c').read_bytes()),functions=functions,
            templates={n:dict(file_offset=o,rva=pe.get_rva_from_offset(o),bytes=len(b),sha256=sha(b)) for n,(o,b) in (
                ('get',get),('send',post),('button',button),('control_path',path_control))}))
    assert templates['x86']==templates['x64']
    packets={}
    for operation,b in templates['x64'].items():
        path=ROOT/'analysis/focused/fixtures'/('status-ews-'+operation+'-request.bin')
        if path.exists():assert path.read_bytes()==b
        else:path.write_bytes(b)
        packets[operation]=dict(path=str(path.relative_to(ROOT)),bytes=len(b),sha256=sha(b))
    sm=[]
    for arch,folder,base,version in (('x86','drv32',0x400000,'14c-6473eb186a'),('x64','drv64',0x140000000,'8664-3a157509c3')):
        path=ROOT/'extracted'/folder/'HPM1210SM.exe';blob=path.read_bytes();pe=pefile.PE(data=blob)
        directory=ROOT/'analysis/full-driver/decompiled'/('HPM1210SM.exe-'+version)
        source=(directory/'pseudocode.c').read_text()
        sizes={int(r['address'],16)-base:int(r['bytes']) for r in csv.DictReader((directory/'functions.tsv').open(),delimiter='\t')}
        blocks={int(m[1],16)-base:m.group() for m in re.finditer(r'/\* Address: ([0-9a-f]+) Name:.*?(?=/\* Address:|\Z)',source,re.S)}
        selected={rva for rva,b in blocks.items() if any(t in b for t in ('//ccdyn:ConsumableInfo/dd:SerialNumber','EWSIntf::get_page','EWSIntf::push_button'))}
        selected.add(0x8970 if arch=='x86' else 0xd3f0)
        if arch=='x64':selected.update((0x22650,0x3cfe0,0x411a0,0x40e10))
        md=capstone.Cs(capstone.CS_ARCH_X86,capstone.CS_MODE_32 if arch=='x86' else capstone.CS_MODE_64);functions=[]
        for rva in sorted(selected):
            b=pe.get_data(rva,sizes[rva]);name=f'{arch}-SM-{rva:x}.asm'
            (HERE/name).write_text(''.join(f'{i.address:x}\t{i.bytes.hex()}\t{i.mnemonic}\t{i.op_str}\n' for i in md.disasm(b,base+rva)))
            functions.append(dict(rva=rva,bytes=len(b),sha256=sha(b),disassembly=name))
        sm.append(dict(arch=arch,path=str(path.relative_to(ROOT)),sha256=sha(blob),functions=functions))
    result=dict(result='original-EWS-packets-and-status-effects-statically-pinned',libraries=records,status_programs=sm,
        code_blocks=sum(len(r['functions']) for r in records+sm),packets=packets,initial_path='/DevMgmt/ConsumableConfigDyn.xml',
        serial_xpath='//ccdyn:ConsumableInfo/dd:SerialNumber',cancel_path='/dev/controlPanel.xml',button='cancel',
        button_case='original PushLedmButtonA calls _strlwr_s_l',cancel_HTTP_success=[200,202],
        decimal_conversion='signed 32-bit strtol base10; no digits is zero; overflow saturates to INT32_MIN/MAX',
        original_executions=0,Windows_channel_binding=False,driver_complete=False)
    (HERE/'original-contract.json').write_text(json.dumps(result,indent=2)+'\n');return result
def windows():
    spec=importlib.util.spec_from_file_location('prior_status_audit',HERE.parent/'status-controller/audit.py')
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);module.HERE=HERE
    return module.windows()
if __name__=='__main__':
    a=original();b=windows();print(json.dumps(dict(original_code_blocks=a['code_blocks'],packets=a['packets'],
        artifacts=[dict(arch=r['arch'],name=r['name'],bytes=r['bytes'],unwind=r['unwind_entries'],coverage=len(r['coverage'])) for r in b['artifacts']])))
