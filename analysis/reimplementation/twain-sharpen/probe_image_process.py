"""Research actual ImageProcessInit before replacing canonical row fixtures.
Unknown imports stop execution and are recorded; no full SDK acceptance claim.
"""
from pathlib import Path
import argparse,hashlib,json,struct
import pefile
from unicorn import x86_const as X
from verify_image import Original,ROOT,HERE
class Probe(Original):
    def __init__(self):
        super().__init__();p=pefile.PE(str(ROOT/'extracted/support/Ltimgutl15u.dll'));p.relocate_image(0x11000000);self.util_end=0x11000000+p.OPTIONAL_HEADER.SizeOfImage;self.util_exports={s.name.decode():0x11000000+s.address for s in p.DIRECTORY_ENTRY_EXPORT.symbols if s.name};self.init=self.util_exports['L_ImageProcessInit'];self.effect_redirects={0x1002d28c:'L_ImageProcessInit',0x1002d292:'L_ImageProcessBitsPerComponent',0x1002d298:'L_ImageProcessNumComponents',0x1002d29e:'L_ImageProcessGetScanSize',0x1002d2a4:'L_ImageProcessInitStatus',0x1002d2b0:'L_ImageProcessPut',0x1002d2b6:'L_ImageProcessTerm',0x1002d2aa:'GetLine'};self.imports={};self.trace=[];self.tls={};self.critical={};self.runtime_allocations={};self.runtime_freed=set();self.global_handles={};self.next_handle=0x70000000;self.mu.mem_map(0x31000000,65536)
        raw=(ROOT/'extracted/support/Ltkrn15u.dll').read_bytes();assert hashlib.sha256(raw).hexdigest()=='4eed2333beb66899129f23843c7fd95adc6360b5b9aeabab9730e588c5467c5b';k=pefile.PE(data=raw);k.relocate_image(0x12000000);self.krn_end=0x12000000+k.OPTIONAL_HEADER.SizeOfImage;self.krn_exports={s.name.decode():0x12000000+s.address for s in k.DIRECTORY_ENTRY_EXPORT.symbols if s.name};self.mu.mem_map(0x12000000,(k.OPTIONAL_HEADER.SizeOfImage+4095)&~4095);self.mu.mem_write(0x12000000,k.get_memory_mapped_image())
        for active in (p,k):
            for g in active.DIRECTORY_ENTRY_IMPORT:
                dll=g.dll.decode();paths=[n for n in (ROOT/'extracted/support').iterdir() if n.name.lower()==dll.lower()];names={}
                if paths:q=pefile.PE(str(paths[0]));names={s.ordinal:s.name.decode() if s.name else '#'+str(s.ordinal) for s in q.DIRECTORY_ENTRY_EXPORT.symbols}
                for s in g.imports:
                    address=0x31000000+16*len(self.imports);self.imports[address]=dict(dll=dll,name=s.name.decode() if s.name else names.get(s.ordinal,'#'+str(s.ordinal)));assert 0x11000000<=s.address<self.krn_end;self.mu.mem_write(s.address,struct.pack('<I',address))
    def allocate(self,n,zero=False,runtime=False):
        assert 0<n<=0x80000,n;address=self.heap;self.heap+=(n+32+4095)&~4095;assert self.heap<0x200c0000,(hex(self.heap),n)
        (self.runtime_allocations if runtime else self.allocations)[address]=n;self.mu.mem_write(address,(bytes(n) if zero else b'\xa5'*n)+b'\xa5'*32);return address
    def guard(self,m,a,size,_):
        if a==0x110072ac:self.gray_class=m.reg_read(X.UC_X86_REG_EAX)
        if a==0x100271d6:self.actual_components=m.reg_read(X.UC_X86_REG_EAX)
        if a in self.effect_redirects:m.reg_write(X.UC_X86_REG_EIP,self.util_exports[self.effect_redirects[a]]);return
        if a==0x1002d0d0:
            sp=m.reg_read(X.UC_X86_REG_ESP);target,left,right=struct.unpack('<3I',m.mem_read(sp,12));address=self.allocate(left*right);m.reg_write(X.UC_X86_REG_EAX,address);m.reg_write(X.UC_X86_REG_ESP,sp+20);m.reg_write(X.UC_X86_REG_EIP,target);return
        if a in self.imports:
            sp=m.reg_read(X.UC_X86_REG_ESP);args=struct.unpack('<8I',m.mem_read(sp+4,32));item=dict(**self.imports[a],return_address=hex(struct.unpack('<I',m.mem_read(sp,4))[0]),args=list(args));self.trace.append(item);name=item['name']
            if name=='L_DitherLine':item['input_row']=bytes(m.mem_read(args[2],self.w*args[3])).hex()
            def ret(value,pop):
                target=struct.unpack('<I',m.mem_read(sp,4))[0];m.reg_write(X.UC_X86_REG_EAX,value&0xffffffff);m.reg_write(X.UC_X86_REG_ESP,sp+4+pop);m.reg_write(X.UC_X86_REG_EIP,target)
            if name in ('L_LocalAlloc','L_LocalAllocInit'):
                ret(self.allocate(args[0]*args[1],name=='L_LocalAllocInit'),16)
            elif name=='L_LocalFree':
                address=args[0];assert address in self.allocations and address not in self.freed;self.freed.add(address);ret(1,12)
            elif name in ('malloc','calloc'):
                ret(self.allocate(args[0]*(args[1] if name=='calloc' else 1),name=='calloc',True),0)
            elif name=='free':
                address=args[0]
                if address:assert address in self.runtime_allocations and address not in self.runtime_freed;self.runtime_freed.add(address)
                ret(0,0)
            elif name in ('L_MemoryCopy','L_MemorySet'):
                dst,src,n=args[:3];assert n<0x100000;m.mem_write(dst,bytes(m.mem_read(src,n)) if name=='L_MemoryCopy' else bytes([src&255])*n);ret(dst,12)
            elif name in ('memcpy','memmove','memset'):
                dst,src,n=args[:3];assert n<0x100000;m.mem_write(dst,bytes([src&255])*n if name=='memset' else bytes(m.mem_read(src,n)));ret(dst,0)
            elif name in ('L_LockBitmap','L_UnlockBitmap'):
                if args[0]==0x20010000:ret(1,4 if name=='L_LockBitmap' else 8)
                else:m.reg_write(X.UC_X86_REG_EIP,self.krn_exports[name])
            elif name=='L_IsGrayScaleBitmap':m.reg_write(X.UC_X86_REG_EIP,self.krn_exports[name])
            elif name=='L_GetBitmapClipSegmentsMax':
                assert args[0]==0x20010000;m.mem_write(args[1],struct.pack('<I',2));ret(1,8)
            elif name=='L_GetStatusCallBack':m.mem_write(args[0],bytes(4));ret(0,4)
            elif name=='TlsGetValue':
                assert args[0]==0xffffffff or args[0] in self.tls;ret(self.tls.get(args[0],0),4)
            elif name=='TlsAlloc':
                slot=next(i for i in range(1088) if i not in self.tls);self.tls[slot]=0;ret(slot,0)
            elif name=='TlsSetValue':
                slot,value=args[:2]
                if slot==0xffffffff:ret(0,8)
                else:assert slot in self.tls;self.tls[slot]=value;ret(1,8)
            elif name=='TlsFree':assert args[0] in self.tls;del self.tls[args[0]];ret(1,4)
            elif name=='InitializeCriticalSection':
                assert args[0] not in self.critical;self.critical[args[0]]=0;m.mem_write(args[0],struct.pack('<6I',0,0xffffffff,0,0,0,0));ret(0,4)
            elif name in ('EnterCriticalSection','LeaveCriticalSection','DeleteCriticalSection'):
                address=args[0];assert address in self.critical
                if name=='DeleteCriticalSection':assert self.critical[address]==0;del self.critical[address]
                else:
                    count=self.critical[address]+(1 if name=='EnterCriticalSection' else -1);assert count>=0;self.critical[address]=count;m.mem_write(address+4,struct.pack('<3I',(count-1)&0xffffffff,count,0x1136 if count else 0))
                ret(0,4)
            elif name=='GetCurrentThreadId':ret(0x1136,0)
            elif name=='GetModuleHandleA':
                # Only the supplied SDK images are loaded in this emulator.
                module=bytes(m.mem_read(args[0],64)).split(b'\0')[0];assert module.lower()==b'ntdll.dll';ret(0,4)
            elif name=='LoadLibraryA':
                module=bytes(m.mem_read(args[0],64)).split(b'\0')[0];assert module.lower()==b'unicows.dll';ret(0,4)
            elif name=='InterlockedExchange':
                address,value=args[:2];assert 0x12000000<=address<self.krn_end;old=struct.unpack('<I',m.mem_read(address,4))[0];m.mem_write(address,struct.pack('<I',value));ret(old,8)
            elif name=='SetLastError':self.last_error=args[0];ret(0,4)
            elif name=='GetLastError':ret(getattr(self,'last_error',0),0)
            elif name=='GlobalAlloc':
                flags,n=args[:2];assert flags in (0,2,64,66);address=self.allocate(n,bool(flags&64));handle=self.next_handle if flags&2 else address;self.next_handle+=16;self.global_handles[handle]=dict(address=address,bytes=n,locks=0);ret(handle,8)
            elif name=='GlobalLock':
                block=self.global_handles[args[0]];block['locks']+=1;ret(block['address'],4)
            elif name=='GlobalUnlock':
                block=self.global_handles[args[0]];assert block['locks']>0;block['locks']-=1;self.last_error=0;ret(int(block['locks']>0),4)
            elif name=='GlobalFree':
                block=self.global_handles.pop(args[0]);assert not block['locks'];self.freed.add(block['address']);ret(0,4)
            elif name=='GlobalSize':ret(self.global_handles[args[0]]['bytes'],4)
            elif name=='GlobalHandle':ret(next(h for h,b in self.global_handles.items() if b['address']==args[0]),4)
            elif name=='L_GetBitmapClipSegments':
                bitmap,y,out,count=args[:4];assert bitmap==0x20010000 and y<self.h;m.mem_write(out,struct.pack('<2I',0,self.w));m.mem_write(count,struct.pack('<I',2));ret(1,16)
            elif item['dll'].lower()=='ltkrn15u.dll' and name in self.krn_exports:m.reg_write(X.UC_X86_REG_EIP,self.krn_exports[name])
            else:raise AssertionError(('unhandled research import',item))
            return
        if 0x11000000<=a<self.util_end:return
        if 0x12000000<=a<self.krn_end:return
        return super().guard(m,a,size,_)
    def probe(self):
        self.heap=0x20040000;self.allocations={};self.freed=set();self.output=[];self.w=self.h=3;self.components=3;self.raw=bytes(range(27));self.reads=[];m=self.mu;fields=[0]*42;fields[0]=168;fields[2]=0x200d0000;fields[3:8]=[3,3,24,12,0];fields[9]=3;fields[13:16]=[1,150,150];m.mem_write(0x20010000,struct.pack('<42I',*fields));m.mem_write(0x200d0000,b''.join(self.raw[y*9:(y+1)*9]+bytes(3) for y in range(3)));out=0x20006000;m.mem_write(out,bytes(4));sp=0x20008000;m.mem_write(sp,struct.pack('<4I',0x30000000,0x20010000,out,2));m.reg_write(X.UC_X86_REG_ESP,sp);m.emu_start(self.init,0x30000000,timeout=5000000,count=1000000);assert m.reg_read(X.UC_X86_REG_EIP)==0x30000000 and m.reg_read(X.UC_X86_REG_ESP)==sp+16;return dict(code=m.reg_read(X.UC_X86_REG_EAX),context=hex(struct.unpack('<I',m.mem_read(out,4))[0]))
    def frame(self,raw,w,h,bits,palette,level,order=1):
        assert not self.trace and not self.runtime_allocations, 'one frame per emulator instance'
        assert bits in (1,8,24) and 1<=w<=65535 and 1<=h<=65535 and -1000<=level<=1000
        assert (bits==24 and not palette) or (bits==1 and len(palette)==8) or (bits==8 and len(palette)%4==0 and 4<=len(palette)<=1024)
        self.heap=0x20040000;self.allocations={};self.freed=set();self.output=[];self.w=w;self.h=h;self.components=3 if bits==24 else 1;self.reads=[];m=self.mu
        packed=(w*bits+7)//8;stride=(packed+3)&~3;assert len(raw)==packed*h and stride*h<0x1f000;self.raw=raw
        fields=[0]*42;fields[0]=168;fields[2]=0x200d0000;fields[3:7]=[w,h,bits,stride];fields[9]=3;fields[10]=len(palette)//4;fields[11]=0x200c0000 if palette else 0;fields[13:16]=[order,150,150]
        m.mem_write(0x20010000,struct.pack('<42I',*fields))
        if palette:m.mem_write(0x200c0000,palette+b'\xa5'*32)
        storage=b''.join(raw[y*packed:(y+1)*packed]+b'\xe7'*(stride-packed) for y in range(h));m.mem_write(0x200d0000,storage+b'\xa5'*32)
        sp=0x20008000;m.mem_write(sp,struct.pack('<3I',0x30000000,0x20010000,level&0xffffffff));m.reg_write(X.UC_X86_REG_ESP,sp)
        registers=(X.UC_X86_REG_EBX,X.UC_X86_REG_EBP,X.UC_X86_REG_ESI,X.UC_X86_REG_EDI)
        for register in registers:m.reg_write(register,0x51515151)
        m.emu_start(0x10026150,0x30000000,timeout=20000000,count=20000000)
        assert m.reg_read(X.UC_X86_REG_EIP)==0x30000000 and m.reg_read(X.UC_X86_REG_ESP)==sp+12 and m.reg_read(X.UC_X86_REG_EAX)==1 and all(m.reg_read(r)==0x51515151 for r in registers)
        after=list(struct.unpack('<42I',m.mem_read(0x20010000,168)));assert after[2]==fields[2] and after[3:7]==fields[3:7] and after[10:12]==fields[10:12],after
        stored=bytes(m.mem_read(0x200d0000,len(storage)));output=b''.join(stored[y*stride:y*stride+packed] for y in range(h))
        assert all(stored[y*stride+packed:(y+1)*stride]==b'\xe7'*(stride-packed) for y in range(h)) and bytes(m.mem_read(0x200d0000+len(storage),32))==b'\xa5'*32
        assert not palette or bytes(m.mem_read(0x200c0000,len(palette)+32))==palette+b'\xa5'*32
        assert self.freed==set(self.allocations) and not self.global_handles and all(not n for n in self.critical.values())
        for a,n in self.runtime_allocations.items():assert bytes(m.mem_read(a+n,32))==b'\xa5'*32
        return dict(code=1,bits=bits,w=w,h=h,level=level,order=order,input=raw.hex(),pixels=output.hex(),palette=palette.hex(),gray_class=getattr(self,'gray_class',None),actual_components=getattr(self,'actual_components',None),allocations=len(self.allocations),frees=len(self.freed),live_CRT_thread_caches=[dict(address=hex(a),bytes=n) for a,n in self.runtime_allocations.items() if a not in self.runtime_freed],independent_pixels_compared=False)
    def sharpen(self,kind='rgb'):
        from verify_image import independent
        bits=24 if kind=='rgb' else 1 if kind=='bw' else 8
        raw=bytes(range(27)) if kind=='rgb' else bytes((0xa0,0x40,0xe0)) if kind=='bw' else bytes((0,7,255,60,127,190,73,10,201))
        palette=bytes()
        if kind!='rgb':
            colors=2 if kind=='bw' else 256
            palette=b''.join(bytes((i*255,i*255,i*255,0)) if kind=='bw' else bytes(((i*73+17)&255,)*3+(0,)) if kind=='gray-palette' else bytes(((i*73)&255,(i*19)&255,(i*153)&255,0)) if kind=='palette' else bytes((i,i,i,0)) for i in range(colors))
        result=self.frame(raw,3,3,bits,palette,-1000);result['kind']=kind
        if kind in ('rgb','gray'):
            expected=independent(raw,3,3,3 if bits==24 else 1,-1000);assert bytes.fromhex(result['pixels'])==expected;result['independent_pixels_compared']=True
        return result

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--sharpen',action='store_true');parser.add_argument('--kind',choices=('rgb','gray','gray-palette','palette','bw'),default='rgb');args=parser.parse_args();probe=Probe();result=dict(result='INCOMPLETE-original-ImageProcessInit-research',full_SDK_verified=False,Windows_execution=False,USB_opened=False,driver_complete=False)
    try:result['observation']=probe.sharpen(args.kind) if args.sharpen else probe.probe();result['result']='OBSERVED-original-ImageProcessInit-with-memory-fixtures'
    except Exception as e:
        result['exception']=str(e);result['exception_type']=type(e).__name__;result['IP']=hex(probe.mu.reg_read(X.UC_X86_REG_EIP));result['SP']=hex(probe.mu.reg_read(X.UC_X86_REG_ESP));result['stack']=list(struct.unpack('<8I',probe.mu.mem_read(probe.mu.reg_read(X.UC_X86_REG_ESP),32)))
    finally:
        result['imports']=probe.trace;(HERE/(('image-process-sharpen-probe.json' if args.kind=='rgb' else 'image-process-sharpen-'+args.kind+'-probe.json') if args.sharpen else 'image-process-init-probe.json')).write_text(json.dumps(result,indent=2)+'\n');brief={k:v for k,v in result.items() if k!='imports'}
        if 'observation' in brief:
            brief['observation']={k:v for k,v in brief['observation'].items() if k!='palette'}
        print(json.dumps(dict(**brief,import_count=len(probe.trace),last_import=probe.trace[-1] if probe.trace else None),indent=2))
    return 0 if 'observation' in result and result['observation']['code']==1 else 2
if __name__=='__main__':raise SystemExit(main())
