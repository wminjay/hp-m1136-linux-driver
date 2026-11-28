"""Current raw stream callbacks and bound single-page core, x86/x64 CPU ABI.

No Windows imports execute. Callback bodies are explicit emulator fixtures.
"""
from pathlib import Path
import datetime,hashlib,importlib.util,json,re,secrets,struct,subprocess,sys
import pefile
from unicorn import x86_const as X
sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2];sys.path.insert(0,str(ROOT))
from test_scanner_stream import original_vectors
LIBS='/opt/homebrew/Cellar/lld/23.1.6/lib:/opt/homebrew/Cellar/llvm/23.1.6/lib:/opt/homebrew/Cellar/z3/5.4.1/lib:/opt/homebrew/Cellar/xz/5.8.4/lib:/opt/homebrew/Cellar/lz4/1.11.1/lib'
def pin(raw):return dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
def frame(op,body=b''):return struct.pack('>8I',0x41535001,op,0,0,0,len(body),0,0)+body
def wire(sheets,pages,extra,stop=0):
    template=[0]*25;template[22:24]=[1500,850];settings=template[:];settings[3]=150;settings[15]=6;settings[18:20]=[100,100]
    raw=bytearray(frame(6,struct.pack('>25I',*template))+frame(0)+frame(7)+frame(2)+frame(9,struct.pack('>25I',*settings)))
    index=0
    for _ in range(sheets):
        raw.extend(frame(10))
        for _ in range(pages):
            raw.extend(frame(11))
            if stop==3 and index==1:return bytes(raw+frame(3)+frame(1))
            raw.extend(frame(5,struct.pack('>6I',6,0,0,1,3,4)+bytes(range(8)))+frame(14));index+=1
            if stop in (1,2):return bytes(raw+frame(3)+frame(1))
        raw.extend(frame(13))
        if extra:raw.extend(frame(24))
    return bytes(raw+frame(12)+frame(1))
def main():
    work=HERE/('PE-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3));work.mkdir(mode=0o700)
    spec=importlib.util.spec_from_file_location('stream_cpu_base',HERE.parent/'palette-quantize/cpu_indexed.py');engine=importlib.util.module_from_spec(spec);spec.loader.exec_module(engine)
    fields=[('state_size','sizeof(struct ac_state)'),('config_size','sizeof(struct ac_config)'),('storage_size','sizeof(struct ac_storage)'),('receiver_size','sizeof(struct ac_receiver)'),('page_size','sizeof(struct ac_page)')]
    for kind,names in (('state',('result','error','command','ownership','job_possible','event','completed_pages','delivered_pages','more_pages','callback_busy','wire_bytes')),('storage',('frame','source','pixels','frame_capacity','source_capacity','pixel_capacity')),('receiver',('context','page','event','max_pages','max_frames','max_wire_bytes')),('page',('source','pixels','source_bytes','pixel_bytes','width','rows','stride','layout','dpi','index','sheet','sheet_page'))):
        fields.extend((kind+'_'+n,'offsetof(struct ac_'+kind+','+n+')') for n in names)
    fixture='#include "scanner_acquire.h"\n#include <stddef.h>\nuint32_t ac_info(uint32_t *out){const uint32_t values[]={'+','.join(v for _,v in fields)+'};for(unsigned i=0;i<sizeof(values)/sizeof(*values);i++)out[i]=values[i];return 0;}\n'
    class CPU(engine.CPU):
        def __init__(self,*args):self.secondary=[];super().__init__(*args)
        def guard(self,m,a,n,c):
            if a in (0x30000900,0x30000910):
                unit=8 if self.x64 else 4;sp=m.reg_read(X.UC_X86_REG_RSP if self.x64 else X.UC_X86_REG_ESP)
                if self.x64:args=[m.reg_read(r) for r in (X.UC_X86_REG_RCX,X.UC_X86_REG_RDX,X.UC_X86_REG_R8)]
                else:args=struct.unpack('<3I',m.mem_read(sp+4,12))
                assert args[0]==self.context and self.u32('callback_busy')==1
                if a==0x30000910:
                    assert args[2]&0xffffffff==self.u32('event');self.events.append(args[1]&0xffffffff);result=0
                else:
                    assert self.u32('ownership')==2 and self.u32('job_possible')==1 and self.u32('event')==5
                    p=args[1];get=lambda n:struct.unpack('<I',m.mem_read(p+self.info['page_'+n],4))[0]
                    ptr=lambda n:struct.unpack('<Q' if self.x64 else '<I',m.mem_read(p+self.info['page_'+n],unit))[0]
                    assert ptr('source')==self.source and ptr('pixels')==self.pixels
                    values=[get(n) for n in ('index','sheet','sheet_page','width','rows','stride','layout','dpi','source_bytes','pixel_bytes')]
                    raw=struct.pack('<10I',*values)+bytes(m.mem_read(ptr('source'),values[-2]))+bytes(m.mem_read(ptr('pixels'),values[-1]));self.pages.append(raw);result=self.reply
                ret=struct.unpack('<Q' if self.x64 else '<I',m.mem_read(sp,unit))[0];m.reg_write(X.UC_X86_REG_EAX,result);m.reg_write(X.UC_X86_REG_RSP if self.x64 else X.UC_X86_REG_ESP,sp+unit);m.reg_write(X.UC_X86_REG_RIP if self.x64 else X.UC_X86_REG_EIP,ret);return
            if any(lo<=a<hi for lo,hi in self.secondary):return
            super().guard(m,a,n,c)
        def u32(self,n):return struct.unpack('<I',self.mu.mem_read(self.base+self.info['state_'+n],4))[0]
    commands=[];rows=[];pins={};names=('ac_info','ac_begin','ac_begin_stream','ac_action','ac_next_write','ac_write_result','ac_feed')
    corpus=dict(original_vectors());assert len(corpus)==18
    def run(label,args,folder,env=None):
        r=subprocess.run(args,cwd=folder,env=env,capture_output=True,timeout=120)
        for name in ('stdout','stderr'):(folder/(label+'.'+name)).write_bytes(getattr(r,name))
        commands.append(dict(label=label,argv=args,wait=r.returncode));assert not r.returncode and not r.stderr,(label,r.stderr.decode())
    for arch in ('x86','x64'):
        folder=work/arch;folder.mkdir(mode=0o700);x86=arch=='x86'
        for name in ('scanner_acquire.h','scanner_acquire.c'):
            raw=(ROOT/'driver_reimplementation/native'/name).read_bytes();(folder/name).write_bytes(raw);pins['driver_reimplementation/native/'+name]=pin(raw)['sha256']
        (folder/'fixture.c').write_text(fixture)
        flags=['/opt/homebrew/Cellar/llvm/20.1.2/bin/clang','--target='+('i686-pc-windows-msvc' if x86 else 'x86_64-pc-windows-msvc'),'-std=c11','-Wall','-Wextra','-Werror','-O2','-ffreestanding','-fno-builtin','-fno-stack-protector','-fno-ident',*(['-mno-sse','-mno-sse2'] if x86 else ['-fasynchronous-unwind-tables']),'-c']
        for stem in ('scanner_acquire','fixture'):run('compile-'+stem,flags+[stem+'.c','-o',stem+'.obj'],folder)
        (folder/'stream.def').write_text('LIBRARY stream_private\nEXPORTS\n'+''.join('    '+n+'\n' for n in names))
        run('link',['/opt/homebrew/Cellar/lld/23.1.6/bin/lld-link','/dll','/noentry','/nodefaultlib','/machine:'+arch,'/base:'+('0x11000000' if x86 else '0x190000000'),'/subsystem:windows,'+('5.01' if x86 else '6.00'),*(['/safeseh'] if x86 else ['/highentropyva']),'/dynamicbase','/nxcompat','/Brepro','/opt:ref','/def:stream.def','/out:stream_private.dll','/implib:stream_private.lib','scanner_acquire.obj','fixture.obj'],folder,{'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C','DYLD_LIBRARY_PATH':LIBS})
        private=folder/'stream_private.dll';assert not getattr(pefile.PE(data=private.read_bytes()),'DIRECTORY_ENTRY_IMPORT',[])
        for artifact in ('private','bound'):
            cpu=CPU(private,arch);m=cpu.mu;bound=None
            if artifact=='bound':
                bound=HERE/'windows'/('capture-'+arch)/'m1136_twain_capture_partial.ds';p=pefile.PE(data=bound.read_bytes());base=p.OPTIONAL_HEADER.ImageBase;m.mem_map(base,(p.OPTIONAL_HEADER.SizeOfImage+4095)&~4095);m.mem_write(base,p.get_memory_mapped_image())
                section=next(s for s in p.sections if s.Name.rstrip(b'\0')==b'.text');cpu.secondary=[(base+section.VirtualAddress,base+section.VirtualAddress+section.Misc_VirtualSize)]
                table=(bound.parent/'private-symbols.map').read_text()
                for name in names:
                    if name in ('ac_info','ac_begin_stream'):continue
                    match=re.search(r'^\s+\w+:\w+\s+_?'+name+r'\s+([0-9a-fA-F]+)\s',table,re.M);assert match,name;cpu.exports[name]=int(match[1],16)
            extra=0 if x86 else 0x123400000000
            if extra:m.mem_map(0x20000000+extra,0x800000)
            cpu.base=0x20100010+extra;config=cpu.base+4096;storage=config+4096;receiver=storage+4096;out=receiver+4096;length=out+256;used=out+512;input_at=out+4096;fb=input_at+65536;cpu.source=fb+8192;cpu.pixels=cpu.source+8192;unit=4 if x86 else 8;fmt='<I' if x86 else '<Q'
            cpu.context=0x781136 if x86 else 0x8765432100781136;calls=0
            def call(name,args,now=False):
                nonlocal calls
                if now:args=args+([0,0] if x86 else [0])
                calls+=1
                for reg,val in ((X.UC_X86_REG_FPCW,0x27f),(X.UC_X86_REG_FPSW,0),(X.UC_X86_REG_FPTAG,0xffff),(X.UC_X86_REG_MXCSR,0x1f80)):m.reg_write(reg,val)
                rc=cpu.call(name,args);assert m.reg_read(X.UC_X86_REG_FPCW)==0x27f and m.reg_read(X.UC_X86_REG_MXCSR)&0xffc0==0x1f80;return rc
            assert not call('ac_info',[out]);cpu.info=dict(zip((n for n,_ in fields),struct.unpack('<'+'I'*len(fields),m.mem_read(out,len(fields)*4))));info=cpu.info
            def store(p,raw):m.mem_write(p-16,b'\xa5'*(len(raw)+48));m.mem_write(p,bytes(raw))
            def guards(p,n):assert m.mem_read(p-16,16)==b'\xa5'*16 and m.mem_read(p+n,32)==b'\xa5'*32
            def setup(stream,reply):
                cpu.events=[];cpu.pages=[];cpu.reply=reply;store(cpu.base,b'\xa5'*info['state_size']);store(config,struct.pack('<11I',150,1,0,0,100,100,0,0,30000,30000,180000))
                raw=bytearray(info['storage_size'])
                for name,p in (('frame',fb),('source',cpu.source),('pixels',cpu.pixels)):struct.pack_into(fmt,raw,info['storage_'+name],p);store(p,b'\xa5'*4096)
                for name in ('frame_capacity','source_capacity','pixel_capacity'):struct.pack_into('<I',raw,info['storage_'+name],4096)
                store(storage,raw);raw=bytearray(info['receiver_size'])
                for name,p in (('context',cpu.context),('page',0x30000900),('event',0x30000910)):struct.pack_into(fmt,raw,info['receiver_'+name],p)
                for name,v in (('max_pages',16),('max_frames',10000)):struct.pack_into('<I',raw,info['receiver_'+name],v)
                struct.pack_into('<Q',raw,info['receiver_max_wire_bytes'],1<<40);store(receiver,raw)
                assert call('ac_begin_stream' if stream else 'ac_begin',[cpu.base,config,storage]+([receiver] if stream else []),now=True)==1
            flows=[]
            cases=[(*args,0) for args in corpus] if artifact=='private' else [(1,1,0,0),(1,1,1,0)]
            cases += [(1,1,0,1),(1,1,0,2)] if artifact=='private' else [(1,2,1,3)]
            for sheets,pages,extra_page,stop in cases:
                setup(artifact=='private',stop if stop in (1,2) else 0);raw=wire(sheets,pages,extra_page,stop);store(input_at,raw);offset=0;sent=[]
                for _ in range(500):
                    action=call('ac_action',[cpu.base])
                    if action not in (1,2):break
                    if action==1:
                        store(out,bytes(unit));store(length,bytes(4));assert call('ac_next_write',[cpu.base,out,length])==1
                        p=struct.unpack(fmt,m.mem_read(out,unit))[0];n=struct.unpack('<I',m.mem_read(length,4))[0];assert extra<=p<extra+0x20800000
                        if n==32:sent.append(struct.unpack('>I',m.mem_read(p+4,4))[0])
                        call('ac_write_result',[cpu.base,1,n],now=True);guards(out,unit);guards(length,4)
                    else:
                        assert offset<len(raw);store(used,bytes(4));call('ac_feed',[cpu.base,input_at+offset,len(raw)-offset,used],now=True);n=struct.unpack('<I',m.mem_read(used,4))[0];assert 0<n<=len(raw)-offset;offset+=n;guards(used,4)
                assert offset==len(raw) and action==(4 if stop==1 else 5 if stop else 3)
                assert cpu.u32('error')==(12 if stop==2 else 5 if stop==3 else 0) and not cpu.u32('ownership') and not cpu.u32('job_possible') and not cpu.u32('more_pages')
                assert sent==([6,0,7,2,3,1] if stop else [6,0,7,2,1])
                if artifact=='private' and not stop:
                    actual=struct.pack('<I',len(cpu.events))+struct.pack('<'+'I'*len(cpu.events),*cpu.events)+struct.pack('<I',len(cpu.pages))+b''.join(cpu.pages);assert actual==corpus[sheets,pages,extra_page]
                for p,n in ((cpu.base,info['state_size']),(config,44),(storage,info['storage_size']),(receiver,info['receiver_size']),(input_at,len(raw)),(fb,4096),(cpu.source,4096),(cpu.pixels,4096)):guards(p,n)
                flows.append(dict(sheets=sheets,pages=pages,explicit_NewPage=extra_page,stop=stop,commands=sent,completed_pages=cpu.u32('completed_pages'),delivered_pages=cpu.u32('delivered_pages')))
            if artifact=='private':
                # An injected counter boundary, not4GiB of physical traffic.
                setup(True,0)
                for name,value in (('result',2),('command',0xffffffff),('event',1),('ownership',2),('job_possible',1)):
                    m.mem_write(cpu.base+info['state_'+name],struct.pack('<I',value))
                m.mem_write(cpu.base+info['state_wire_bytes'],struct.pack('<Q',0xfffffff0));store(input_at,frame(10));store(used,bytes(4))
                assert call('ac_feed',[cpu.base,input_at,32,used],now=True)==2
                assert struct.unpack('<Q',m.mem_read(cpu.base+info['state_wire_bytes'],8))[0]==0x100000010
                guards(cpu.base,info['state_size']);guards(input_at,32);guards(used,4)
            rows.append(dict(arch=arch,artifact=artifact,calls=calls,flows=flows,private_PE=pin(private.read_bytes()),bound_PE=pin(bound.read_bytes()) if bound else None,private_layout=info,full_width_context_and_storage_pointers=True,injected_counter_crosses_4GiB=artifact=='private',stack_nonvolatile_integer_XMM_FP_and_buffer_guards=True,OS_imports_executed=False))
    assert all(pin((ROOT/n).read_bytes())['sha256']==v for n,v in pins.items())
    result=dict(result='PASS-stream-receiver-private-and-bound-x86-x64-CPU-ABI',rows=rows,calls=sum(r['calls'] for r in rows),source_pins=pins,commands=commands,fixture=pin(fixture.encode()),Windows_execution=False,USB_opened=False,driver_complete=False)
    (work/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('rows','source_pins','commands')},indent=2));print(work)
if __name__=='__main__':main()
