"""Read the next queue-consumer contract from original PendingXfers GET.

Only preparation for the next integration step. It is not a production change
or complete transfer/worker test. Sleep/Wait/arrival are explicit fixtures.
"""
from pathlib import Path
import json,struct
from original_images import Images
from unicorn import x86_const as X
HERE=Path(__file__).resolve().parent
class Pending(Images):
    def hook(self,m,a,n,c):
        if self.mode=='images' and a in self.imports:
            name=self.imports[a][1]
            if name=='WaitForSingleObject':self.returned(0 if self.settled else 258,8);return
            if name=='Sleep':
                self.sleeps+=1
                if self.sleeps>=2:
                    self.settled=True;m.mem_write(0x1007dbcf,b'\0')
                    if self.arrival:
                        m.mem_write(0x20020000,struct.pack('<I',0x20050000));m.mem_write(0x1007ecf0,struct.pack('<I',0x20020004));m.mem_write(0x1007e004,struct.pack('<I',1))
                self.returned(0,4);return
        super().hook(m,a,n,c)
    def get(self,state,count,flag,thread,arrival):
        self.initialize();self.settled=thread!=2;self.arrival=arrival;self.sleeps=0;m=self.mu
        m.mem_write(0x1007ecf0,struct.pack('<I',0x20020000+count*4));m.mem_write(0x1007e004,struct.pack('<I',count));m.mem_write(0x1007a550,struct.pack('<I',state));m.mem_write(0x1007dde4,bytes([flag]));m.mem_write(0x1007dbcf,bytes([int(thread==2)]));m.mem_write(0x1007dff8,struct.pack('<I',0x4444 if thread else 0));m.mem_write(0x1007dbcc,bytes(2))
        m.mem_write(0x20012000-16,b'\xa5'*54);m.mem_write(0x20011000,struct.pack('<4I',0,0,0,0x20012000))
        rc=self.run(0x1001cf60,(0x20011000,));out=bytes(m.mem_read(0x20012000,6));assert m.mem_read(0x20011ff0,16)==b'\xa5'*16 and m.mem_read(0x20012006,32)==b'\xa5'*32 and out[2:]==b'\xa5'*4
        return dict(state=state,count=count,preview_done_flag=flag,thread=thread,arrival_fixture=arrival,return_code=rc&65535,condition=struct.unpack('<H',m.mem_read(0x1007dbcc,2))[0],pending_bytes=out.hex(),sleep_calls=self.sleeps)
def main():
    o=Pending();rows=[o.get(state,count,flag,thread,arrival) for state in (3,4,5,6,7,8) for count in (0,1,3) for flag in (0,1) for thread,arrival in ((0,False),(1,False),(2,False),(2,True))]
    result=dict(result='PASS-original-pending-GET-consumer-observation-NOT-implemented',cases=len(rows),rows=rows,DS_sha256=o.sha,actual_pending_GET_state_count_flag_and_wait_loop_instructions=True,EOJ_bytes_preserved_in_every_case=True,worker_wait_sleep_and_arrival_are_fixtures=True,native_pending_behavior_changed=False,full_pending_or_multi_image_transfer_verified=False,Windows_execution=False,USB_opened=False,driver_complete=False)
    (HERE/'pending-GET-observation.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k!='rows'},indent=2))
if __name__=='__main__':main()
