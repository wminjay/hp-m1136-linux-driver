#!/usr/bin/env python3
"""Static scanner control/event evidence; never execute a vendor binary."""
import hashlib
import json
from pathlib import Path
import struct
import capstone as cs
import pefile
if __package__:
    from .inspect_scan_layout import elf_read
else:
    from inspect_scan_layout import elf_read

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'analysis/reimplementation/scan-session'


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    win=ROOT/'extracted/catalog/x32/m1130wia2.dll'
    plugin=ROOT/'analysis/focused/reference-binaries/bb_marvell-x86_64.so'
    pe=pefile.PE(str(win)); base=pe.OPTIONAL_HEADER.ImageBase; raw=plugin.read_bytes()
    decoded={}
    groups=[(cs.CS_MODE_32,lambda a,n:pe.get_data(a-base,n),[
        ('wia-control',0x100024d0,0x10002660),('wia-lock',0x10002d00,0x10002d30),
        ('wia-cancel',0x10002d80,0x10002e00),('wia-event-helpers',0x100034e0,0x100036e0),
        ('wia-acquire-prefix',0x10005bb0,0x10005c99),('wia-release-tail',0x10006ab7,0x10006b04)]),
        (cs.CS_MODE_64,lambda a,n:elf_read(raw,a,n),[
        ('plugin-start',0x2101,0x2728),('plugin-end',0x2cd1,0x2dea),
        ('plugin-release',0x1aa1,0x1b57),('plugin-messages',0x1750,0x1aa1)])]
    for mode,read,ranges in groups:
        decoder=cs.Cs(cs.CS_ARCH_X86,mode)
        for name,start,end in ranges:
            ins=list(decoder.disasm(read(start,end-start),start))
            assert sum(i.size for i in ins)==end-start,(name,'truncated instruction')
            decoded[name]={i.address:(i.mnemonic,i.op_str) for i in ins}
            (OUT/(name+'.asm')).write_text('\n'.join(f'{i.address:08x}\t{i.bytes.hex()}\t{i.mnemonic}\t{i.op_str}' for i in ins)+'\n')
    checks=[
        ('wia-control',0x10002567,'push','0x493e0'),
        ('wia-control',0x10002578,'push','0x15f90'),
        ('wia-lock',0x10002d10,'add','esi, 0x493e0'),
        ('wia-lock',0x10002d16,'push','0'),
        ('wia-lock',0x10002d18,'call','0x100024d0'),
        ('wia-lock',0x10002d27,'jb','0x10002d16'),
        ('wia-acquire-prefix',0x10005c80,'push','0x15'),
        ('wia-acquire-prefix',0x10005c82,'call','0x10002420'),
        ('wia-acquire-prefix',0x10005c87,'push','0xfa'),
        ('wia-acquire-prefix',0x10005c94,'call','0x10002d00'),
        ('wia-release-tail',0x10006ae6,'push','0x7d0'),
        ('wia-release-tail',0x10006aee,'cmp','ebx, 0x1e'),
        ('wia-event-helpers',0x100034fa,'mov','edx, 0x64'),
        ('wia-event-helpers',0x10003537,'mov','dword ptr [esi + 0x708], 7'),
        ('wia-event-helpers',0x10003541,'mov','dword ptr [edi], 1'),
        ('wia-event-helpers',0x10003552,'sub','eax, 1'),
        ('wia-event-helpers',0x10003557,'sub','eax, 5'),
        ('wia-event-helpers',0x1000356a,'mov','dword ptr [esi], 2'),
        ('wia-event-helpers',0x10003592,'sub','eax, 2'),
        ('wia-event-helpers',0x10003597,'sub','eax, 3'),
        ('wia-event-helpers',0x100035aa,'mov','dword ptr [esi], 3'),
        ('wia-event-helpers',0x10003676,'mov','dword ptr [esi], 0xa'),
        ('plugin-start',0x23a3,'mov','dword ptr [rsp + 0x14], 0x7000000'),
        ('plugin-start',0x244a,'mov','dword ptr [rsp + 0x14], 0x2000000'),
        ('plugin-end',0x2d5e,'mov','dword ptr [rsp + 0x14], 0x3000000'),
        ('plugin-end',0x2da6,'lea','edx, [rax - 3]'),
        ('plugin-end',0x2da9,'cmp','edx, 1'),
        ('plugin-end',0x2dac,'jbe','0x2cfb'),
        ('plugin-end',0x2cfe,'call','0x1aa1'),
        ('plugin-end',0x2d28,'mov','eax, 0'),
        ('plugin-release',0x1ad2,'mov','dword ptr [rsp + 0x14], 0x1000000'),
    ]
    for name,address,op,args in checks:
        assert decoded[name][address]==(op,args),(name,hex(address),decoded[name][address])
    names=[]
    for pointer in struct.unpack('<15I',pe.get_data(0x100100a8-base,60)):
        data=pe.get_data(pointer-base,128)
        end=next(i for i in range(0,len(data),2) if data[i:i+2]==b'\0\0')
        names.append(data[:end].decode('utf-16le'))
    assert names==['e_'+name for name in ('LockScanResource','ReleaseScanResource','StartScanJob',
        'CancelScanJob','AbortScanJob','ScanImageData','GetScanJobSettings','SetScanJobSettings',
        'SetDefaultScanJobSettings','StartJob','StartSheet','StartPage','EndJob','EndSheet','EndPage')]
    facts={'passed':True,'scope':'selected instruction/table checks plus manual call-chain review, not complete equivalence',
        'selected_instruction_checks':len(checks),'operation_names':dict(enumerate(names)),
        'windows_timeout_ms':{'lock_reply':300000,'ordinary_control_reply':90000},
        'windows_prepare_observed_not_implemented':['protocol reset 21','250 ms wait','lock retry loop','default 8','get settings 6'],
        'windows_release_retry_observed_not_implemented':{'attempt_bound':30,'sleep_ms':2000},
        'native_event_helper_states':{'start_job':[0,1],'start_sheet':[[1,6],2],
            'start_page':[[2,5],3],'image':{'3':4,'4':4,'9':9},'end_sheet':[[2,5],6],'end_job':[[1,6],10]},
        'native_event_caveat':'Some invalid helper states set error 7 but still advance; the new profile fails closed instead',
        'linux_cancel_ack_operations':[3,4],
        'linux_end_scan_caveat':'On error flag, protocol cleanup skipped; local states cleared and return 0 regardless. Not proof of released hardware.',
        'project_profile_intents_only':[0,7,2,3,1],
        'project_profile_exclusions':['device transport','reset/defaults','automatic retries','ADF/multi-page','Windows ABI'],
        'sources':{str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in (win,plugin)}}
    (OUT/'session-evidence.json').write_text(json.dumps(facts,indent=2)+'\n')
    print(json.dumps(facts,indent=2))


if __name__=='__main__':
    main()
