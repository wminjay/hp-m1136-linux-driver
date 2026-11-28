"""Original scan loop and event handlers with memory transport/receiver stubs.

The exported CScanDevice scan method, START header encoding/ack decoding,
frame dispatcher, image-header/data path and event transitions execute.
Transport open/read/write and receiver callbacks are explicit fixtures.
This is reference evidence for the next live receiver step, not production.
"""
from pathlib import Path
import json,struct,sys
sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent;sys.path.insert(0,str(HERE.parent/'scan-image-list'))
from original_images import Images
from unicorn import x86_const as X
HANDLERS={9:0x10002830,10:0x100028f0,11:0x10002960,14:0x100029d0,24:0x10002a40,13:0x10002b10,12:0x10002b80}
def frame(op,raw=b''):return struct.pack('>8I',0x41535001,op,0,0,0,len(raw),0,0)+raw
class Stream(Images):
    def hook(self,m,a,n,c):
        if self.mode=='stream':
            sp=m.reg_read(X.UC_X86_REG_ESP)
            args=lambda n:struct.unpack('<'+'I'*n,m.mem_read(sp+4,n*4))
            if a in self.imports and self.imports[a][1] in ('htonl','ntohl'):
                self.byte_swaps+=1;self.returned(int.from_bytes(args(1)[0].to_bytes(4,'little'),'big'),4);return
            if a==0x1001bd10 or a in (0x10028540,0x10003d40):self.returned();return
            if a in HANDLERS.values():
                context,interface,state=args(3);assert context==0x20045000 and interface==0x20042000
                self.transitions.append(dict(op=next(k for k,v in HANDLERS.items() if v==a),state=int.from_bytes(m.mem_read(state,4),'little'),error_before=int.from_bytes(m.mem_read(0x2004000c,4),'little')))
            if a in (0x30000b00,0x30000b30,0x30000b40):
                assert m.reg_read(X.UC_X86_REG_ECX)==0x20040000
                self.lifecycle.append({0x30000b00:'open',0x30000b30:'begin',0x30000b40:'end'}[a]);self.returned(1);return
            if a==0x30000b10:
                dest,size,timeout=args(3);assert size==32 and timeout==30000
                raw=bytes(m.mem_read(dest,size));assert raw[:8]==struct.pack('>2I',0x41535001,2)
                self.writes.append(raw.hex());self.returned(1,12);return
            if a==0x30000b20:
                dest,size,timeout=args(3);assert timeout==90000 and size<=65536
                assert size<=len(self.incoming),(size,len(self.incoming),self.transitions)
                m.mem_write(dest,self.incoming[:size]);self.incoming=self.incoming[size:];self.read_sizes.append(size);self.returned(1,12);return
            if 0x30000c00<=a<0x30000ca0 and not (a-0x30000c00)%16:
                kind=(a-0x30000c00)//16;values=args(3 if kind==9 else 2 if kind in (0,8) else 1);assert values[0]==0x20045000
                row=dict(callback=kind)
                if kind==0:row['settings']=list(struct.unpack('<25I',m.mem_read(values[1],100)))
                if kind==8:row['header']=list(struct.unpack('<6I',m.mem_read(values[1],24)))
                if kind==9:row['data']=bytes(m.mem_read(values[1],values[2])).hex()
                self.callbacks.append(row);self.returned(self.callback_return,len(values)*4);return
        super().hook(m,a,n,c)
    def scan(self,sheets,pages,new_page,callback_return):
        self.mode='images';self.initialize();m=self.mu
        self.callbacks=[];self.transitions=[];self.lifecycle=[];self.writes=[];self.read_sizes=[];self.callback_return=callback_return;self.byte_swaps=0
        settings=struct.pack('>25I',*[150 if i==3 else 0 for i in range(25)])
        image=struct.pack('>6I',6,0,0,1,3,4)+bytes(range(8))
        ops=[9];wire=bytearray(frame(2)+frame(9,settings))
        for _ in range(sheets):
            ops.append(10);wire.extend(frame(10))
            for _ in range(pages):
                ops.extend((11,5,14));wire.extend(frame(11)+frame(5,image)+frame(14))
            ops.append(13);wire.extend(frame(13))
            if new_page:ops.append(24);wire.extend(frame(24))
        ops.append(12);wire.extend(frame(12));self.incoming=bytes(wire)
        m.mem_write(0x20040000,struct.pack('<I',0x20030000)+bytes(64));m.mem_write(0x20030018,struct.pack('<I',0x30000b00));m.mem_write(0x20030020,struct.pack('<I',0x30000b20));m.mem_write(0x20030028,struct.pack('<I',0x30000b10));m.mem_write(0x20030030,struct.pack('<2I',0x30000b30,0x30000b40))
        m.mem_write(0x20042000,struct.pack('<I',0x20031000));m.mem_write(0x20031000,struct.pack('<10I',*[0x30000c00+i*16 for i in range(10)]));m.mem_write(0x1007dde2,b'\0')
        self.reset();self.mode='stream';sp=0x20008000;m.mem_write(sp,struct.pack('<5I',0x30000000,0x20042000,0x20060000,65536,0x20045000));m.reg_write(X.UC_X86_REG_ESP,sp);m.reg_write(X.UC_X86_REG_ECX,0x20040000)
        saved=(X.UC_X86_REG_EBX,X.UC_X86_REG_EBP,X.UC_X86_REG_ESI,X.UC_X86_REG_EDI)
        for i,r in enumerate(saved):m.reg_write(r,0x51515150+i)
        try:m.emu_start(0x10003050,0x30000000,count=2000000,timeout=4000000)
        except Exception as e:raise AssertionError((sheets,pages,new_page,callback_return,list(self.trace),self.transitions,self.callbacks)) from e
        assert m.reg_read(X.UC_X86_REG_EIP)==0x30000000 and m.reg_read(X.UC_X86_REG_ESP)==sp+20
        assert all(m.reg_read(r)==0x51515150+i for i,r in enumerate(saved)) and not self.incoming
        return dict(sheets=sheets,pages_per_sheet=pages,explicit_NewPage=new_page,callback_return=callback_return,wire_operations=ops,return_code=m.reg_read(X.UC_X86_REG_EAX)&255,error=int.from_bytes(m.mem_read(0x2004000c,4),'little'),callbacks=self.callbacks,transitions=self.transitions,lifecycle=self.lifecycle,read_sizes=self.read_sizes,START_packets=self.writes,WinSock_byte_swap_fixtures=self.byte_swaps)
def main():
    o=Stream();rows=[o.scan(sheets,pages,new_page,callback_return) for sheets in (1,2,4) for pages in (1,2,3) for new_page in (0,1) for callback_return in (0,1)]
    for r in rows:
        assert r['return_code']==1 and r['error']==0 and all(not t['error_before'] for t in r['transitions'])
        assert sum(c['callback']==3 for c in r['callbacks'])==r['sheets']*r['pages_per_sheet']
        assert sum(c['callback']==4 for c in r['callbacks'])==r['sheets']*(1+r['explicit_NewPage'])
        assert all(c['data']==bytes(range(8)).hex() for c in r['callbacks'] if c['callback']==9)
    result=dict(result='PASS-original-scan-loop-multiple-page-and-sheet-reference-NOT-production',cases=len(rows),DS_sha256=o.sha,actual_scan_START_ack_frame_dispatch_handlers_and_image_read=True,transport_and_receiver_callbacks_are_fixtures=True,WinSock_byte_swaps_are_fixtures=True,rows=rows,Windows_execution=False,USB_opened=False,scanner_START=False,driver_complete=False)
    (HERE/'original-scan-stream.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k!='rows'},indent=2))
if __name__=='__main__':main()
