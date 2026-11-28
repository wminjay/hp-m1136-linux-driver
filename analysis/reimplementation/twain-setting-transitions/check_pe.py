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
        def __init__(self,*args):self.secondary=[];self.capture_hook=0;self.capture_replacement=0;self.replaced=0;super().__init__(*args)
        def guard(self,m,a,size,c):
            if a==self.capture_hook:
                self.replaced+=1;m.reg_write(X.UC_X86_REG_RIP if self.x64 else X.UC_X86_REG_EIP,self.capture_replacement);return
            if any(lo<=a<hi for lo,hi in self.secondary):return
            super().guard(m,a,size,c)
    wrappers={'GetProcessHeap':0,'HeapAlloc':12,'HeapFree':12,'GetTickCount':0,'InitializeCriticalSectionAndSpinCount':8,'EnterCriticalSection':4,'LeaveCriticalSection':4,'DeleteCriticalSection':4,'GetModuleHandleExW':12,'FreeLibrary':4,'CreateEventW':16,'CreateThread':24,'SetEvent':4,'ResetEvent':4,'WaitForSingleObject':8,'CloseHandle':4,'PostMessageW':16}
    names=('probe_info','probe_setup','probe_bind','probe_fail','probe_run','probe_state','capture_win32_acquire_stream');commands=[];rows=[];pins={}
    source=ROOT/'driver_reimplementation/native'
    stems=('twain_core','twain_scan_settings','twain_dib','twain_file','twain_publication','twain_async_win32','twain_stream_win32','pe_fixture')
    files=sorted(source.glob('*.h'))+[source/(n+'.c') for n in stems if n!='pe_fixture']+[HERE/'pe_fixture.c']
    def run(label,args,folder,env=None):
        r=subprocess.run(args,cwd=folder,env=env,capture_output=True,timeout=120)
        for n in ('stdout','stderr'):(folder/(label+'.'+n)).write_bytes(getattr(r,n))
        commands.append(dict(label=label,argv=args,wait=r.returncode));assert not r.returncode and not r.stderr,(label,r.stderr.decode())
    for arch in ('x86','x64'):
        folder=work/arch;folder.mkdir(mode=0o700);x86=arch=='x86'
        for path in files:
            raw=path.read_bytes();(folder/path.name).write_bytes(raw);pins[str(path.relative_to(ROOT))]=pin(raw)['sha256']
        flags=['/opt/homebrew/Cellar/llvm/20.1.2/bin/clang','--target='+('i686-pc-windows-msvc' if x86 else 'x86_64-pc-windows-msvc'),'-DSW_TEST_API','-std=c11','-Wall','-Wextra','-Werror','-O2','-ffreestanding','-fno-builtin','-fno-stack-protector','-mno-stack-arg-probe','-fno-ident',*(['-mno-sse','-mno-sse2'] if x86 else ['-fasynchronous-unwind-tables']),'-c']
        for stem in stems:run('compile-'+stem,flags+[stem+'.c','-o',stem+'.obj'],folder)
        exports=''.join('    '+n+'\n' for n in names)
        exports+=''.join('    os_'+n+('=_os_'+n+'@'+str(count) if x86 else '')+'\n' for n,count in wrappers.items())
        (folder/'probe.def').write_text('LIBRARY native_stream_private\nEXPORTS\n'+exports)
        run('link',['/opt/homebrew/Cellar/lld/23.1.6/bin/lld-link','/dll','/noentry','/nodefaultlib','/machine:'+arch,'/base:'+('0x11000000' if x86 else '0x190000000'),'/subsystem:windows,'+('5.01' if x86 else '6.00'),*(['/safeseh'] if x86 else ['/highentropyva']),'/dynamicbase','/nxcompat','/Brepro','/opt:ref','/opt:icf','/def:probe.def','/out:native_stream_private.dll','/implib:native_stream_private.lib',*[n+'.obj' for n in stems]],folder,{'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C','DYLD_LIBRARY_PATH':LIBS})
        private=folder/'native_stream_private.dll';assert not getattr(pefile.PE(data=private.read_bytes()),'DIRECTORY_ENTRY_IMPORT',[])
        for artifact in ('private','bound'):
            calls=0;bound=HERE/'windows-final'/('capture-'+arch)/'m1136_twain_capture_partial.ds' if artifact=='bound' else None
            def instance():
                cpu=CPU(private,arch);m=cpu.mu;addresses={}
                if bound:
                    pe=pefile.PE(data=bound.read_bytes());base=pe.OPTIONAL_HEADER.ImageBase
                    m.mem_map(base,(pe.OPTIONAL_HEADER.SizeOfImage+4095)&~4095);m.mem_write(base,pe.get_memory_mapped_image())
                    section=next(s for s in pe.sections if s.Name.rstrip(b'\0')==b'.text');cpu.secondary=[(base+section.VirtualAddress,base+section.VirtualAddress+section.Misc_VirtualSize)]
                    table=(bound.parent/'private-symbols.map').read_text()
                    for name in ('tw_source_entry','tw_bound_async_backend','tw_bound_stream_backend','tw_bound_release','capture_win32_acquire_stream'):
                        match=re.search(r'^\s+\w+:\w+\s+_?'+name+r'\s+([0-9a-fA-F]+)\s',table,re.M);assert match,name;addresses[name]=int(match[1],16)
                    for group in pe.DIRECTORY_ENTRY_IMPORT:
                        for item in group.imports:
                            name=item.name.decode().lstrip('_').split('@')[0] if item.name else ''
                            if name in wrappers:m.mem_write(item.address,struct.pack('<I' if x86 else '<Q',cpu.exports['os_'+name]))
                    cpu.capture_hook=addresses['capture_win32_acquire_stream'];cpu.capture_replacement=cpu.exports['capture_win32_acquire_stream']
                extra=0 if x86 else 0x123400000000
                if extra:m.mem_map(0x20000000+extra,0x800000)
                return cpu,m,addresses,extra
            cpu,m,addresses,extra=instance();obj=0x20110010+extra;output=0x20200010+extra;state_out=0x20300010+extra;info_at=0x20400010+extra
            def call(name,args):
                nonlocal calls
                calls+=1
                for reg,val in ((X.UC_X86_REG_FPCW,0x27f),(X.UC_X86_REG_FPSW,0),(X.UC_X86_REG_FPTAG,0xffff),(X.UC_X86_REG_MXCSR,0x1f80)):m.reg_write(reg,val)
                rc=cpu.call(name,args);assert m.reg_read(X.UC_X86_REG_FPCW)==0x27f and m.reg_read(X.UC_X86_REG_MXCSR)&0xffc0==0x1f80;return rc
            assert not call('probe_info',[info_at]);size,source_size,update_size,critical_size,opaque_size=struct.unpack('<5I',m.mem_read(info_at,20));assert size<65536 and opaque_size>=critical_size==(24 if x86 else 40)
            def initialize(pixel,count):
                m.mem_write(obj-16,b'\xa5'*(size+48));assert not call('probe_setup',[obj,pixel,count])
                if bound:assert not call('probe_bind',[obj,*[addresses[n] for n in ('tw_source_entry','tw_bound_async_backend','tw_bound_stream_backend','tw_bound_release')]])
            def state():
                m.mem_write(state_out-16,b'\xa5'*140);assert not call('probe_state',[obj,state_out]);values=struct.unpack('<23I',m.mem_read(state_out,92))
                assert m.mem_read(state_out-16,16)==b'\xa5'*16 and m.mem_read(state_out+92,32)==b'\xa5'*32
                assert m.mem_read(obj-16,16)==b'\xa5'*16 and m.mem_read(obj+size,32)==b'\xa5'*32
                assert values[3]==0xa5a5a5a5;return values
            flows=0
            for pixel in range(4):
                for count in range(1,5):
                    initialize(pixel,count);assert not call('probe_run',[obj,0,output]);assert not call('probe_run',[obj,1,output]);v=state();assert v[2]==65535 and v[7]==1 and v[12]==0 and v[15]==count and v[22]==1,v
                    if pixel==3:assert v[16]==(count-1)*43
                    for i in range(count):
                        m.mem_write(output-16,b'\xa5'*(16384+48));assert call('probe_run',[obj,2,output])==6
                        expected=bytearray(b'\xa5'*16384);stride=12 if pixel==2 else 4;logical=stride if pixel==0 else 9 if pixel==2 else 3
                        for y in range(2):
                            for x in range(logical):expected[y*stride+x]=(i*43+(y*stride+x)*17)&255
                        assert m.mem_read(output-16,16384+48)==b'\xa5'*16+bytes(expected)+b'\xa5'*32
                        assert not call('probe_run',[obj,3,output]);v=state();remaining=count-i-1
                        assert (v[0],v[2],v[4],v[6],v[7],v[8],v[10],v[11])==(6,remaining,((1<<count)-1)^((1<<(i+1))-1),i+1,int(bool(remaining)),int(not remaining),int(bool(remaining)),0),v
                        assert v[9]+v[10]==remaining and (v[19],v[20],v[21])==((2,2,0) if remaining else (4,2,2)),v
                        if remaining and pixel==3:assert v[17]==256 and v[18]==((i+1)*43)^1
                    assert not call('probe_run',[obj,5,output]);flows+=1
            replacements=cpu.replaced
            for failed in (1,4):
                cpu,m,addresses,extra=instance();initialize(3,4);assert not call('probe_run',[obj,0,output]);assert call('probe_run',[obj,2,output])==6
                assert not call('probe_fail',[obj,failed]);assert call('probe_run',[obj,3 if failed==1 else 4,output])==1
                v=state();assert v[4]==15 and v[6]==1 and v[7]==1 and v[8]==0 and v[11]==1,v
                for op in (3,4,5):assert call('probe_run',[obj,op,output])==1;assert state()[6]==1
                replacements+=cpu.replaced
            rows.append(dict(arch=arch,artifact=artifact,private_PE=pin(private.read_bytes()),bound_PE=pin(bound.read_bytes()) if bound else None,flows=flows,quarantine_groups=2,calls=calls,probe_bytes=size,Source_bytes=source_size,update_bytes=update_size,critical_section_native_size=critical_size,critical_section_storage_size=opaque_size,high_pointers=bool(extra),bound_capture_calls_replaced_by_borrowed_producer=replacements,bound_imports_redirected_to_memory_fixtures=bool(bound),Windows_API_implementations_executed=False))
    assert all(pin((ROOT/n).read_bytes())['sha256']==v for n,v in pins.items())
    result=dict(result='PASS-current-private-and-bound-native-stream-owner-CPU-ABI',rows=rows,commands=commands,source_pins=pins,calls=sum(r['calls'] for r in rows),Windows_execution=False,USB_opened=False,driver_complete=False)
    (work/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('rows','commands','source_pins')},indent=2));print(work)
if __name__=='__main__':main()
