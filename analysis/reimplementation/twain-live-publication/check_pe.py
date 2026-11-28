"""Current private/bound LIVE transfer core under x86/x64 CPU/ABI checks.

Synthetic callbacks execute in the private PE. Bound runs dispatch transfer,
pending and close calls into the actual bound source's tw_source_entry.
No Windows imports or OS execution, scanner I/O or physical ADF claim.
"""
from pathlib import Path
import datetime,hashlib,importlib.util,json,re,secrets,struct,subprocess,sys
import pefile
from unicorn import x86_const as X
sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
LIBS='/opt/homebrew/Cellar/lld/23.1.6/lib:/opt/homebrew/Cellar/llvm/23.1.6/lib:/opt/homebrew/Cellar/z3/5.4.1/lib:/opt/homebrew/Cellar/xz/5.8.4/lib:/opt/homebrew/Cellar/lz4/1.11.1/lib'
def pin(raw):return dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
def main():
    work=HERE/('PE-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3));work.mkdir(mode=0o700)
    spec=importlib.util.spec_from_file_location('pending_cpu_base',HERE.parent/'palette-quantize/cpu_indexed.py');engine=importlib.util.module_from_spec(spec);spec.loader.exec_module(engine)
    class CPU(engine.CPU):
        def __init__(self,*args):self.secondary=[];super().__init__(*args)
        def guard(self,m,a,size,c):
            if any(lo<=a<hi for lo,hi in self.secondary):return
            super().guard(m,a,size,c)
    names=('probe_info','probe_setup','probe_bind','probe_fail','probe_run','probe_state');commands=[];rows=[];pins={}
    source=ROOT/'driver_reimplementation/native'
    files=sorted(source.glob('*.h'))+[source/(n+'.c') for n in ('twain_core','twain_scan_settings','twain_dib','twain_file','twain_publication')]+[HERE/'pe_fixture.c']
    def run(label,args,folder,env=None):
        r=subprocess.run(args,cwd=folder,env=env,capture_output=True,timeout=120)
        for n in ('stdout','stderr'):(folder/(label+'.'+n)).write_bytes(getattr(r,n))
        commands.append(dict(label=label,argv=args,wait=r.returncode));assert not r.returncode and not r.stderr,(label,r.stderr.decode())
    for arch in ('x86','x64'):
        folder=work/arch;folder.mkdir(mode=0o700);x86=arch=='x86'
        for path in files:
            raw=path.read_bytes();(folder/path.name).write_bytes(raw);pins[str(path.relative_to(ROOT))]=pin(raw)['sha256']
        flags=['/opt/homebrew/Cellar/llvm/20.1.2/bin/clang','--target='+('i686-pc-windows-msvc' if x86 else 'x86_64-pc-windows-msvc'),'-std=c11','-Wall','-Wextra','-Werror','-O2','-ffreestanding','-fno-builtin','-fno-stack-protector','-mno-stack-arg-probe','-fno-ident',*(['-mno-sse','-mno-sse2'] if x86 else ['-fasynchronous-unwind-tables']),'-c']
        for stem in ('twain_core','twain_scan_settings','twain_dib','twain_file','twain_publication','pe_fixture'):run('compile-'+stem,flags+[stem+'.c','-o',stem+'.obj'],folder)
        (folder/'probe.def').write_text('LIBRARY m1136_live_private\nEXPORTS\n'+''.join('    '+n+'\n' for n in names))
        run('link',['/opt/homebrew/Cellar/lld/23.1.6/bin/lld-link','/dll','/noentry','/nodefaultlib','/machine:'+arch,'/base:'+('0x11000000' if x86 else '0x190000000'),'/subsystem:windows,'+('5.01' if x86 else '6.00'),*(['/safeseh'] if x86 else ['/highentropyva']),'/dynamicbase','/nxcompat','/Brepro','/opt:ref','/opt:icf','/def:probe.def','/out:live_private.dll','/implib:live_private.lib',*[s+'.obj' for s in ('twain_core','twain_scan_settings','twain_dib','twain_file','twain_publication','pe_fixture')]],folder,{'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C','DYLD_LIBRARY_PATH':LIBS})
        private=folder/'live_private.dll';assert not getattr(pefile.PE(data=private.read_bytes()),'DIRECTORY_ENTRY_IMPORT',[])
        for artifact in ('private','bound'):
            cpu=CPU(private,arch);m=cpu.mu;bound_entry=0;bound=None
            if artifact=='bound':
                bound=HERE/'windows'/('capture-'+arch)/'m1136_twain_capture_partial.ds';p=pefile.PE(data=bound.read_bytes());base=p.OPTIONAL_HEADER.ImageBase
                m.mem_map(base,(p.OPTIONAL_HEADER.SizeOfImage+4095)&~4095);m.mem_write(base,p.get_memory_mapped_image())
                section=next(s for s in p.sections if s.Name.rstrip(b'\0')==b'.text');cpu.secondary=[(base+section.VirtualAddress,base+section.VirtualAddress+section.Misc_VirtualSize)]
                table=(bound.parent/'private-symbols.map').read_text();match=re.search(r'^\s+\w+:\w+\s+_?tw_source_entry\s+([0-9a-fA-F]+)\s',table,re.M);assert match;bound_entry=int(match[1],16)
            extra=0 if x86 else 0x123400000000
            if extra:m.mem_map(0x20000000+extra,0x800000)
            obj=0x20110010+extra;output=0x20200010+extra;state_out=0x20300010+extra;info=0x20400010+extra;calls=0
            def call(name,args):
                nonlocal calls
                calls+=1
                for reg,val in ((X.UC_X86_REG_FPCW,0x27f),(X.UC_X86_REG_FPSW,0),(X.UC_X86_REG_FPTAG,0xffff),(X.UC_X86_REG_MXCSR,0x1f80)):m.reg_write(reg,val)
                rc=cpu.call(name,args);assert m.reg_read(X.UC_X86_REG_FPCW)==0x27f and m.reg_read(X.UC_X86_REG_MXCSR)&0xffc0==0x1f80;return rc
            assert not call('probe_info',[info]);size,source_size,slot_size=struct.unpack('<3I',m.mem_read(info,12));assert size<65536
            def initialize(pixel,count):
                m.mem_write(obj-16,b'\xa5'*(size+48));assert not call('probe_setup',[obj,pixel,count])
                if bound_entry:assert not call('probe_bind',[obj,bound_entry])
            def state():
                m.mem_write(state_out-16,b'\xa5'*(100+48));assert not call('probe_state',[obj,state_out]);raw=bytes(m.mem_read(state_out,100))
                assert m.mem_read(state_out-16,16)==b'\xa5'*16 and m.mem_read(state_out+100,32)==b'\xa5'*32
                assert m.mem_read(obj-16,16)==b'\xa5'*16 and m.mem_read(obj+size,32)==b'\xa5'*32
                v=struct.unpack('<25I',raw);assert v[3]==0xa5a5a5a5;return v
            flows=0
            def transfer(pixel,index):
                m.mem_write(output-16,b'\xa5'*(16384+48));assert call('probe_run',[obj,2,output])==6
                expected=bytearray(b'\xa5'*16384);stride=12 if pixel==2 else 4;logical=stride if pixel==0 else 9 if pixel==2 else 3
                for y in range(2):
                    for x in range(logical):expected[y*stride+x]=(index*43+(y*stride+x)*17)&255
                assert m.mem_read(output-16,16384+48)==b'\xa5'*16+bytes(expected)+b'\xa5'*32
            for pixel in range(4):
                for count in range(1,5):
                    initialize(pixel,count);assert not call('probe_run',[obj,0,output])
                    for i in range(count):
                        assert not call('probe_run',[obj,6,output]);assert not call('probe_run',[obj,1,output]);assert state()[2]==65535
                        transfer(pixel,i)
                        v=state();assert (v[16],v[20],v[21],v[22])==(1,0,1,0)
                        if i+1==count:assert not call('probe_run',[obj,7,output])
                        assert not call('probe_run',[obj,3,output]);v=state()
                        assert (v[0],v[2],v[4],v[5],v[7],v[8])==(6,0 if i+1==count else 65535,(1<<(i+1))-1,i+1,0,0),v
                        assert (v[16],v[20],v[21],v[22])==((0,1,0,1) if i+1==count else (1,0,1,0)),v
                    assert not call('probe_run',[obj,5,output]);assert state()[0]==3;flows+=1
            for ended in (0,1):
                for pixel in range(4):
                    for count in range(2,5):
                        initialize(pixel,count);assert not call('probe_run',[obj,0,output])
                        for _ in range(count):assert not call('probe_run',[obj,6,output])
                        if ended:assert not call('probe_run',[obj,7,output])
                        assert not call('probe_run',[obj,1,output]);assert state()[2]==65535
                        for i in range(count):
                            transfer(pixel,i)
                            if not ended and i+1==count:assert not call('probe_run',[obj,7,output])
                            assert not call('probe_run',[obj,3,output]);v=state();remaining=count-i-1
                            assert v[2]==(remaining if ended or not remaining else 65535) and v[4]==(1<<(i+1))-1 and not v[8],v
                            assert v[6]+v[7]+v[19]==remaining and v[20]==int(not remaining) and v[21]==int(bool(remaining)),v
                            if remaining:assert v[12]==(i+1)*43 and (pixel!=3 or (v[13],v[14])==(256,(i+1)*43))
                        assert not call('probe_run',[obj,5,output]);flows+=1
            initialize(3,4);assert not call('probe_run',[obj,0,output]);assert not call('probe_run',[obj,6,output]);transfer(3,0)
            assert not call('probe_fail',[obj,1]);assert call('probe_run',[obj,3,output])==1
            v=state();assert (v[4],v[5],v[7],v[8],v[16],v[20],v[21],v[22])==(0,1,1,1,1,0,1,0),v
            for op in (3,4,5):assert call('probe_run',[obj,op,output])==1;assert state()[5]==1
            initialize(3,4);assert not call('probe_run',[obj,0,output])
            for _ in range(4):assert not call('probe_run',[obj,6,output])
            transfer(3,0);assert not call('probe_fail',[obj,3]);assert call('probe_run',[obj,4,output])==1
            v=state();assert (v[4],v[5],v[6],v[7],v[8],v[16],v[19],v[20],v[21],v[22])==(0,1,1,1,1,0,2,0,1,1),v
            for op in (3,4,5):assert call('probe_run',[obj,op,output])==1;assert state()[5]==1
            rows.append(dict(arch=arch,artifact=artifact,private_PE=pin(private.read_bytes()),bound_PE=pin(bound.read_bytes()) if bound else None,flows=flows,current_and_queued_release_failure_quarantined=True,calls=calls,probe_bytes=size,Source_bytes=source_size,update_bytes=slot_size,high_pointers=bool(extra),OS_imports_executed=False))
    assert all(pin((ROOT/n).read_bytes())['sha256']==v for n,v in pins.items())
    result=dict(result='PASS-current-private-and-bound-live-transfer-CPU-ABI',rows=rows,commands=commands,source_pins=pins,calls=sum(r['calls'] for r in rows),Windows_execution=False,USB_opened=False,driver_complete=False)
    (work/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('rows','commands','source_pins')},indent=2));print(work)
if __name__=='__main__':main()
