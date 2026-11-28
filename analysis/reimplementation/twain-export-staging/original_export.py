"""Original DS info/memory export ordering; resident vectors, explicit SDK/OS fixtures."""
from pathlib import Path
import json,struct,sys
sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'scan-pending-transfers'))
from original_entry import Entry
from unicorn import x86_const as X

class Export(Entry):
    def hook(self,m,a,n,c):
        if self.mode=='images':
            if a in (0x1001e510,0x1001e3b0):self.events.append('peek' if a==0x1001e510 else 'pop')
            if a==0x10027300:
                self.events.append('worker');m.mem_write(0x1007dbcc,struct.pack('<H',self.worker_cc));self.returned();return
            if a==0x10020ed0:self.events.append('transfer');self.returned(6);return
            if a==0x100245f0:
                self.events.append('info');m.mem_write(0x1007db98,self.info);self.returned();return
            if a in (0x100243a0,0x1001a920,0x10022290):self.returned();return
            if a in self.imports and self.imports[a][1]=='MultiByteToWideChar':self.returned(0,24);return
        super().hook(m,a,n,c)
    def observe(self,dat,state,count,active,length,present,worker_cc=0,cancel=0):
        self.initialize();self.events=[];self.released=[];self.boundaries={};self.settled=True;self.worker_cc=worker_cc
        m=self.mu;self.info=bytes(range(42))
        for a,v,n in ((0x1007da10,42,4),(0x1007a550,state,4),(0x1007ecf0,0x20020000+4*count,4),
                (0x1007e004,count,4),(0x1007dde4,1,1),(0x1007dde5,1,1),(0x1007dde2,cancel,1),
                (0x1007dbcf,0,1),(0x1007dff8,0,4),(0x1007ecf8,0x2005f000 if active else 0,4),
                (0x1007ecfc,0,4),(0x1007a61c,1,4),(0x1007dff3,1,1),(0x1007dbcc,0,2)):
            m.mem_write(a,v.to_bytes(n,'little'))
        m.mem_write(0x20020000,struct.pack('<'+'I'*count,*[0x20050000+i*0x1000 for i in range(count)]))
        m.mem_write(0x20011000,struct.pack('<I',42)+bytes(152));m.mem_write(0x1007db98,self.info)
        m.mem_write(0x20011ff0,b'\xa5'*80)
        raw=bytearray(b'\xa5'*42);struct.pack_into('<III',raw,26,8,length,0x20070000 if present else 0)
        if dat==0x103:m.mem_write(0x20012000,bytes(raw))
        self.reset();sp=0x20008000;m.mem_write(sp,struct.pack('<6I',0x30000000,0x20011000,2,dat,1,0x20012000));m.reg_write(X.UC_X86_REG_ESP,sp)
        registers=(X.UC_X86_REG_EBX,X.UC_X86_REG_EBP,X.UC_X86_REG_ESI,X.UC_X86_REG_EDI)
        for i,r in enumerate(registers):m.reg_write(r,0x51515150+i)
        try:m.emu_start(0x1001f1c0,0x30000000,count=300000,timeout=2000000)
        except Exception as e:raise AssertionError((dat,state,count,active,length,present,worker_cc,list(self.trace))) from e
        assert m.reg_read(X.UC_X86_REG_EIP)==0x30000000 and m.reg_read(X.UC_X86_REG_ESP)==sp+24
        assert all(m.reg_read(r)==0x51515150+i for i,r in enumerate(registers))
        assert bytes(m.mem_read(0x20011ff0,16))==b'\xa5'*16 and bytes(m.mem_read(0x2001202a,16))==b'\xa5'*16
        return dict(dat=dat,state=state,queued=count,active=active,length=length,present=present,worker_condition=worker_cc,cancel=cancel,
            return_code=m.reg_read(X.UC_X86_REG_EAX)&65535,condition=int.from_bytes(m.mem_read(0x1007dbcc,2),'little'),
            next_state=int.from_bytes(m.mem_read(0x1007a550,4),'little'),remaining=self.state()[0],
            active_after=int.from_bytes(m.mem_read(0x1007ecf8,4),'little'),events=self.events[:],released=self.released[:])

def main():
    model=Export();rows=[]
    for state in (3,4,5,6,7,8):
        for count in (0,1,3):
            for active in (0,1):
                rows.append(model.observe(0x101,state,count,active,16384,1))
                for length in (0,16383,16384,0x7fffffff,0x80000000):
                    for present in (0,1):rows.append(model.observe(0x103,state,count,active,length,present))
    for cc in (2,5):rows.append(model.observe(0x103,6,3,0,16384,1,cc))
    for state in (3,4,5,6,7,8):
        for length,present in ((0,0),(0x80000000,1)):rows.append(model.observe(0x103,state,3,0,length,present,cancel=1))
    for r in rows:
        if r['cancel']:assert r['return_code']==3 and not r['condition'] and not r['events'] and r['remaining']==r['queued']
        elif r['dat']==0x101:assert 'pop' not in r['events'] and r['remaining']==r['queued']
        elif not r['present'] or r['length']<16384 or r['length']>0x7fffffff:
            assert r['return_code']==1 and r['condition']==10 and not r['events'] and r['remaining']==r['queued']
        if r['worker_condition']:assert r['events']==['peek','worker'] and r['remaining']==3 and not r['active_after']
    result=dict(result='PASS-original-info-peek-and-memory-validation-before-pop',DS_sha256=model.sha,cases=len(rows),
                actual_DS_export_dispatch_info_memory_and_vector_instructions=True,
                SDK_information_fill_worker_pixels_transfer_MFC_OS_are_fixtures=True,Windows_execution=False,USB_opened=False,rows=rows)
    (HERE/'original-export.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({k:v for k,v in result.items() if k!='rows'}))
if __name__=='__main__':main()
