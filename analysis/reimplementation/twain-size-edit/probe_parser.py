"""Small actual original _wtof probe for the still-open Size text adapter."""
from pathlib import Path
import json,struct
from unicorn import x86_const as X
from original_size import Original
HERE=Path(__file__).resolve().parent
class Parser(Original):
    def hook(self,m,a,size,context):
        if self.mode=='parse':
            if a==0x300008a0:return # caller-owned fstp qword output instruction
            if a in (0x10046ae3,0x10046a0b):self.returned();return
        super().hook(m,a,size,context)
def main():
    o=Parser();m=o.mu;rows=[]
    for text in ('','abc','2.5','  +2.5junk','1e2','1e','0x10','nan','inf','1,5','-0','2.675','8.51000000000001'):
        o.reset();o.mode='parse';m.mem_write(0,struct.pack('<I',0xffffffff));m.mem_write(0x20022000,text.encode('utf-16-le')+bytes(2));m.mem_write(0x300008a0,b'\xdd\x1d'+struct.pack('<I',0x20031010));sp=0x20008000;m.mem_write(sp,struct.pack('<2I',0x300008a0,0x20022000));m.reg_write(X.UC_X86_REG_ESP,sp)
        m.emu_start(0x1003aeca,0x300008a6,count=2000000,timeout=1000000);assert m.reg_read(X.UC_X86_REG_EIP)==0x300008a6 and m.reg_read(X.UC_X86_REG_ESP)==sp+4
        raw=bytes(m.mem_read(0x20031010,8));rows.append(dict(text=text,bits=raw.hex(),value=struct.unpack('<d',raw)[0]))
    result=dict(status='OPEN-original-default-C-text-parser-research',original_sha256=o.sha,entry='0x1003aeca',cases=rows,x87_control_word='0x027f',original_CRT_executed=True,fixtures=['same explicit TLS/FLS, default C locale, last-error and lock fixture','caller-owned UTF16 input and fstp qword output'],independent_parser_implemented=False,full_text_parser_complete=False,Size_edit_UI_wired=False,Windows_execution=False,USB_opened=False,driver_complete=False)
    (HERE/'parser-followup.json').write_text(json.dumps(result,indent=2)+'\n');print('ACQUIRED13-original-wtof-prefix-and-exponent-probes; independent parser remains open')
if __name__=='__main__':main()
