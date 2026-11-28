#!/usr/bin/env python3
"""Static selected-instruction/source checks; never executes vendor code."""
import hashlib
import json
from pathlib import Path
import capstone
import pefile

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'analysis/reimplementation/scan-transport'
PE=ROOT/'extracted/catalog/x32/m1130wia2.dll'
SOURCE=ROOT/'analysis/reference-source/hplip-3.22.10+dfsg0/io/hpmud/musb.c'


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    assert hashlib.sha256(PE.read_bytes()).hexdigest()=='84932a8593a78433b6e5abff40d1638b856d045de5612c657a71d589d0cab50b'
    pe=pefile.PE(str(PE)); base=pe.OPTIONAL_HEADER.ImageBase
    decoder=capstone.Cs(capstone.CS_ARCH_X86,capstone.CS_MODE_32)
    instructions={}
    for name,a,z in [('wia-read',0x10003b80,0x10003cb0),('wia-write',0x10003cb0,0x10003da0)]:
        items=list(decoder.disasm(pe.get_data(a-base,z-a),a))
        instructions.update({i.address:(i.mnemonic,i.op_str) for i in items})
        (OUT/(name+'.asm')).write_text('\n'.join(f'{i.address:08x}\t{i.bytes.hex()}\t{i.mnemonic}\t{i.op_str}' for i in items)+'\n')
    expected={
        0x10003bc7:('call','dword ptr [0x1000d01c]'),
        0x10003bdb:('cmp','eax, 0x3e5'),
        0x10003bf0:('call','dword ptr [0x1000d018]'),
        0x10003c14:('call','dword ptr [0x1000d074]'),
        0x10003c22:('cmp','eax, 0x3e4'),
        0x10003c2f:('push','1'),
        0x10003c3c:('call','dword ptr [0x1000d074]'),
        0x10003cf1:('call','dword ptr [0x1000d010]'),
        0x10003d05:('cmp','eax, 0x3e5'),
        0x10003d14:('push','0x7530'),
        0x10003d1a:('call','dword ptr [0x1000d018]'),
        0x10003d3a:('call','dword ptr [0x1000d074]'),
        0x10003d48:('cmp','eax, 0x3e4'),
        0x10003d55:('push','1'),
        0x10003d62:('call','dword ptr [0x1000d074]'),
    }
    for address,wanted in expected.items(): assert instructions[address]==wanted,hex(address)
    imports={i.address:i.name.decode() for d in pe.DIRECTORY_ENTRY_IMPORT for i in d.imports if i.name}
    apis={0x1000d01c:'ReadFile',0x1000d010:'WriteFile',0x1000d018:'WaitForSingleObject',0x1000d074:'GetOverlappedResult'}
    for address,name in apis.items(): assert imports[address]==name
    source=SOURCE.read_text()
    snippets=[
        ('bulk wrapper returns count without return code','libusb_bulk_transfer(dev, ep, (unsigned char*)bytes, size, &actual_len, timeout);\n    return actual_len ;'),
        ('worker long native write','pfd->write_size, 72*3600*1000)'),
        ('timed-out writer may remain active','len = -ETIMEDOUT;     /* write timeout, let client know */'),
        ('zero-byte read is not EOF','bulk_read can return zero byte packet(s)'),
        ('raw writer continues suffix','size-=len;\n        total+=len;\n        *bytes_wrote+=len;'),
        ('raw writer rejects zero progress','if(len == 0 && size > 0)'),
        ('zero requested timeout mapped to positive','usec = 1000;       /* minmum timeout is 1ms'),
        ('scan composite interface class','case HPMUD_MARVELL_SCAN_CHANNEL:\n            fd = FD_ff_ff_ff;'),
        ('native claim can detach','detach(pfd->hd, pfd->interface);'),
        ('native release cancels writer','pthread_cancel(pfd->tid);    /* kill outstanding write */'),
        ('local release and handle close','libusb_release_interface(pfd->hd, pfd->interface);\n    libusb_close(pfd->hd);'),
    ]
    checks=[]
    for label,text in snippets:
        assert text in source,label
        checks.append({'label':label,'line':source[:source.index(text)].count('\n')+1,'exact_text':text})
    (OUT/'hplip-transport-source.txt').write_text('\n'.join(f"{c['line']}: {c['label']}\n{c['exact_text']}\n" for c in checks))
    report={'scope':'selected static facts, not full control-flow or native equivalence proof',
            'source_sha256':{str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in (PE,SOURCE)},
            'selected_instructions':{hex(k):list(v) for k,v in expected.items()},
            'verified_imports':{hex(k):v for k,v in apis.items()},'hplip_source_checks':checks,
            'vendor_executed':False,'hardware_contacted':False}
    (OUT/'transport-evidence.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2))


if __name__=='__main__': main()
