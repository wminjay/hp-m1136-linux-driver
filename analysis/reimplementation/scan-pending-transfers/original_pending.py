"""Execute original PendingXfers consumers with resident image/worker fixtures.

No OS or SDK allocator execution. Original queue erase/flush, StopScan,
ResetScan and active-image retirement instructions execute. UI, scanner reset,
CString/edit-list clear, thread shutdown and SDK/CRT destructors are fixtures.
"""
from pathlib import Path
import importlib.util,json,struct,sys
sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'scan-image-list'))
from original_images import Images
from inspect_pending import Pending
from unicorn import x86_const as X

class Consumers(Images):
    def hook(self,m,a,n,c):
        if self.mode=='images':
            if a in (0x100228b0,0x10028300,0x1000b680,0x10022de0,0x10022320,0x10002fe0,0x100083f0):
                self.boundaries[hex(a)]=self.boundaries.get(hex(a),0)+1
                self.returned(pop=4 if a==0x1000b680 else 0);return
            if a==0x1001c4c0:
                self.boundaries[hex(a)]=self.boundaries.get(hex(a),0)+1
                self.settled=True;m.mem_write(0x1007dbcf,b'\0');self.returned();return
            if a in self.imports and self.imports[a][1]=='WaitForSingleObject':
                self.returned(0 if self.settled else 258,8);return
        super().hook(m,a,n,c)

    def consumer(self,op,state,count,cancel,receiving,active,live):
        self.initialize();self.boundaries={};self.released=[];self.settled=not live;m=self.mu
        tokens=[0x20050000+i*0x1000 for i in range(count)]
        m.mem_write(0x20020000,struct.pack('<'+'I'*count,*tokens))
        for address,value,size in ((0x1007ecf0,0x20020000+4*count,4),(0x1007e004,count,4),
                (0x1007a550,state,4),(0x1007dde2,cancel,1),(0x1007e000,receiving,1),
                (0x1007dde4,1,1),(0x1007ecf8,0x2005f000 if active else 0,4),
                (0x1007dbcf,live,1),(0x1007dff8,0x4444 if live else 0,4),(0x1007dbcc,0,2)):
            m.mem_write(address,value.to_bytes(size,'little'))
        m.mem_write(0x20011ff0,b'\xa5'*54)
        m.mem_write(0x20011000,struct.pack('<4I',0,0,0,0x20012000))
        # Initial Count0 tests ordinary caller behavior at invalid states.
        m.mem_write(0x20012000,bytes(2))
        try:rc=self.run(0x1001e9a0 if op=='ENDXFER' else 0x1001ec20,(0x20011000,))&65535
        except Exception as e:raise AssertionError((op,state,count,cancel,receiving,active,live,list(self.trace),hex(m.reg_read(X.UC_X86_REG_EIP)))) from e
        out=bytes(m.mem_read(0x20012000,6))
        assert out[2:]==b'\xa5'*4 and m.mem_read(0x20011ff0,16)==b'\xa5'*16 and m.mem_read(0x20012006,32)==b'\xa5'*32
        queued,_,items=self.state()
        return dict(op=op,state=state,queued=count,cancel=cancel,receiving=receiving,
            active=active,live=live,return_code=rc,condition=int.from_bytes(m.mem_read(0x1007dbcc,2),'little'),
            output_count=int.from_bytes(out[:2],'little'),output_eoj=out[2:].hex(),
            next_state=int.from_bytes(m.mem_read(0x1007a550,4),'little'),remaining=queued,
            items=items,released=self.released,active_after=int.from_bytes(m.mem_read(0x1007ecf8,4),'little'),
            unknown_flag_after=m.mem_read(0x1007dde4,1)[0],boundaries=self.boundaries)

def main():
    o=Consumers();rows=[o.consumer(op,state,count,cancel,receiving,active,live)
        for op in ('ENDXFER','RESET') for state in (4,5,6,7) for count in (0,1,3)
        for cancel,receiving in ((0,0),(0,1),(1,0)) for active in (0,1) for live in (0,1)]
    p=Pending();gets=[p.get(state,count,flag,thread,arrival)
        for state in (3,4,5,6,7,8) for count in (0,1,3) for flag in (0,1)
        for thread,arrival in ((0,False),(1,False),(2,False),(2,True))]
    result=dict(result='PASS-original-pending-consumer-instructions-with-explicit-fixtures',
        DS_sha256=o.sha,consumer_cases=len(rows),GET_cases=len(gets),rows=rows,GET=gets,
        EOJ_unchanged=True,actual_StopScan_ResetScan_queue_and_active_retirement=True,
        Windows_execution=False,USB_opened=False,driver_complete=False)
    (HERE/'original-reference.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({k:v for k,v in result.items() if k not in ('rows','GET')},indent=2))
if __name__=='__main__':main()
