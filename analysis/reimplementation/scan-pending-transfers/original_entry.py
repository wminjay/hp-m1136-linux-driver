"""Probe original DS_Entry dispatch beyond the ordinary pending-state subset.

MFC module-state get/constructor and symbolic trace helpers are fixtures.
The actual export, DAT dispatcher and pending consumers execute. These cases
are evidence for remaining compatibility work, not current core acceptance.
"""
from pathlib import Path
import json,struct
from original_pending import Consumers
from unicorn import x86_const as X
HERE=Path(__file__).resolve().parent
class Entry(Consumers):
    def hook(self,m,a,n,c):
        if self.mode=='images':
            if a==0x1002b21a:self.returned(0x20040000);return
            if a==0x100325d7:
                m.mem_write(m.reg_read(X.UC_X86_REG_ECX),bytes(8));self.returned(pop=4);return
            if a in (0x10028740,0x100285b0,0x10028560,0x100283c0):self.returned();return
        super().hook(m,a,n,c)
    def entry(self,msg,state,count,flag,input_count):
        self.initialize();self.boundaries={};self.released=[];self.settled=True;m=self.mu
        for a,v,n in ((0x1007da10,42,4),(0x1007a550,state,4),(0x1007ecf0,0x20020000+4*count,4),(0x1007e004,count,4),(0x1007dde4,flag,1),(0x1007dbcf,0,1),(0x1007dff8,0,4),(0x1007ecf8,0,4),(0x1007dde2,0,1),(0x1007e000,0,1),(0x1007dbcc,0,2)):
            m.mem_write(a,v.to_bytes(n,'little'))
        m.mem_write(0x20020000,struct.pack('<'+'I'*count,*[0x20050000+i*0x1000 for i in range(count)]))
        m.mem_write(0x20011000,struct.pack('<I',42)+bytes(152));m.mem_write(0x20011ff0,b'\xa5'*54);m.mem_write(0x20012000,struct.pack('<H',input_count))
        self.reset();sp=0x20008000;m.mem_write(sp,struct.pack('<6I',0x30000000,0x20011000,1,5,msg,0x20012000));m.reg_write(X.UC_X86_REG_ESP,sp)
        saved=(X.UC_X86_REG_EBX,X.UC_X86_REG_EBP,X.UC_X86_REG_ESI,X.UC_X86_REG_EDI)
        for i,r in enumerate(saved):m.reg_write(r,0x51515150+i)
        try:m.emu_start(0x1001f1c0,0x30000000,count=300000,timeout=2000000)
        except Exception as e:raise AssertionError((msg,state,count,flag,input_count,list(self.trace))) from e
        assert m.reg_read(X.UC_X86_REG_EIP)==0x30000000 and m.reg_read(X.UC_X86_REG_ESP)==sp+24
        assert all(m.reg_read(r)==0x51515150+i for i,r in enumerate(saved))
        out=bytes(m.mem_read(0x20012000,6));assert out[2:]==b'\xa5'*4 and m.mem_read(0x20011ff0,16)==b'\xa5'*16 and m.mem_read(0x20012006,32)==b'\xa5'*32
        return dict(msg=msg,state=state,queued=count,flag=flag,input_count=input_count,return_code=m.reg_read(X.UC_X86_REG_EAX)&65535,condition=int.from_bytes(m.mem_read(0x1007dbcc,2),'little'),output_count=int.from_bytes(out[:2],'little'),next_state=int.from_bytes(m.mem_read(0x1007a550,4),'little'),EOJ=out[2:].hex(),released=self.released)
def main():
    o=Entry();rows=[o.entry(msg,state,count,flag,initial) for msg in (1,7,0x701) for state in (3,4,5,6,7,8) for count in (0,1,3) for flag in (0,1) for initial in (0,1)]
    result=dict(result='PASS-original-DS-Entry-pending-dispatch-observation-NOT-all-native-implemented',cases=len(rows),DS_sha256=o.sha,actual_export_and_dispatcher=True,MFC_module_state_and_logging_fixtures=True,rows=rows,driver_complete=False)
    (HERE/'original-entry-observation.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k!='rows'},indent=2))
if __name__=='__main__':main()
