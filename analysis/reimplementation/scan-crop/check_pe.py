"""Actual current private/bound crop, alias, metadata and preview fallback PE ABI."""
from pathlib import Path
import datetime,hashlib,importlib.util,json,re,secrets,struct,subprocess,sys
import pefile
from unicorn import x86_const as X
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2];sys.path.insert(0,str(ROOT))
from tools.build_preview_win32 import SOURCES as PREVIEW_FILES
from test_scan_crop import source
LIBS='/opt/homebrew/Cellar/lld/23.1.6/lib:/opt/homebrew/Cellar/llvm/23.1.6/lib:/opt/homebrew/Cellar/z3/5.4.1/lib:/opt/homebrew/Cellar/xz/5.8.4/lib:/opt/homebrew/Cellar/lz4/1.11.1/lib'
def pin(raw):return dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
def main():
    work=HERE/('PE-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3));work.mkdir(mode=0o700)
    s=importlib.util.spec_from_file_location('crop_PE_CPU',HERE.parent/'palette-quantize/cpu_indexed.py');engine=importlib.util.module_from_spec(s);s.loader.exec_module(engine)
    names=('sc_crop_receiver','sc_crop_pixels_plan','sc_crop_mils_plan','sc_crop_pixels','sc_crop_mils','tp_plan','tp_prepare')
    stems=tuple(Path(n).stem for n in PREVIEW_FILES if n.endswith('.c'))+('scan_crop',)
    files=tuple(n for n in PREVIEW_FILES if not n.endswith('.def'))+('scan_crop.c','scan_crop.h');commands=[];rows=[];pins={}
    fixture='#include "scan_crop.h"\n#include <stddef.h>\nuint32_t crop_info(uint32_t *out){out[0]=sizeof(struct tw_page);out[1]=offsetof(struct tw_page,pixel_type);out[2]=sizeof(struct sc_crop_plan);return 0;}\n'
    def run(label,args,folder,env=None):
        r=subprocess.run(list(map(str,args)),cwd=folder,env=env,capture_output=True,timeout=120)
        for n in ('stdout','stderr'):(folder/(label+'.'+n)).write_bytes(getattr(r,n))
        commands.append(dict(label=label,argv=list(map(str,args)),wait=r.returncode));assert not r.returncode and not r.stderr,(label,r.stderr.decode())
    for arch in ('x86','x64'):
        folder=work/arch;folder.mkdir(mode=0o700);x86=arch=='x86'
        for n in files:
            raw=(ROOT/'driver_reimplementation/native'/n).read_bytes();(folder/n).write_bytes(raw);pins['driver_reimplementation/native/'+n]=pin(raw)['sha256']
        (folder/'fixture.c').write_text(fixture)
        flags=['/opt/homebrew/Cellar/llvm/20.1.2/bin/clang','--target='+('i686-pc-windows-msvc' if x86 else 'x86_64-pc-windows-msvc'),'-std=c11','-Wall','-Wextra','-Werror','-O2','-ffreestanding','-ffp-contract=off','-fno-builtin','-fno-stack-protector','-fno-ident',*(['-mno-sse','-mno-sse2'] if x86 else ['-fasynchronous-unwind-tables']),'-c']
        for stem in (*stems,'fixture'):run('compile-'+stem,flags+[stem+'.c','-o',stem+'.obj'],folder)
        (folder/'crop.def').write_text('LIBRARY m1136_crop_private\nEXPORTS\n'+''.join('    '+n+'\n' for n in (*names,'crop_info')))
        run('link',['/opt/homebrew/Cellar/lld/23.1.6/bin/lld-link','/dll','/noentry','/nodefaultlib','/machine:'+arch,'/subsystem:windows,'+('5.01' if x86 else '6.00'),*(['/safeseh'] if x86 else ['/highentropyva']),'/dynamicbase','/nxcompat','/Brepro','/opt:ref','/opt:icf','/def:crop.def','/out:crop_private.dll','/implib:crop_private.lib',*[n+'.obj' for n in (*stems,'fixture')]],folder,{'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C','DYLD_LIBRARY_PATH':LIBS})
        pe=pefile.PE(data=(folder/'crop_private.dll').read_bytes());assert not getattr(pe,'DIRECTORY_ENTRY_IMPORT',[])
        for artifact in ('private','bound'):
            if artifact=='private':path=folder/'crop_private.dll'
            else:path=HERE/'windows'/('capture-'+arch)/'m1136_twain_capture_partial.ds'
            cpu=engine.CPU(path,arch);m=cpu.mu;extra=0 if x86 else 0x123400000000;base=0x20100010+extra
            # Full-page byte copies exceed the frozen helper's 20M instruction limit.
            # Keep its ABI/guard assertions; change only this job's emulation budget.
            start=m.emu_start
            m.emu_start=lambda begin,end,timeout=0,count=0,_start=start:_start(begin,end,timeout=60000000,count=200000000)
            if extra:m.mem_map(0x20000000+extra,0x800000)
            m.mem_map(0x22000000+extra,0x1000000);m.mem_map(0x24000000+extra,0x1000000)
            if artifact=='bound':
                table=(path.parent/'private-symbols.map').read_text()
                for n in names:
                    match=re.search(r'^\s+\w+:\w+\s+_?'+n+r'\s+([0-9a-fA-F]+)\s',table,re.M);assert match,n;cpu.exports[n]=int(match[1],16)
            calls=0;wire=bytearray();page=base;rect=base+256;plan=base+512;out_page=base+768;palette=base+2048;workspace=base+65536;input_data=0x22000010+extra;output_data=0x24000010+extra;page_format='<II6IH2x' if x86 else '<QQ6IH6x';page_size=struct.calcsize(page_format);lease=0x781136 if x86 else 0x8765432100781136
            def call(name,args):
                nonlocal calls
                calls+=1
                for reg,val in ((X.UC_X86_REG_FPCW,0x27f),(X.UC_X86_REG_FPSW,0),(X.UC_X86_REG_FPTAG,0xffff),(X.UC_X86_REG_MXCSR,0x1f80)):m.reg_write(reg,val)
                cc=cpu.call(name,args);assert m.reg_read(X.UC_X86_REG_FPCW)==0x27f and m.reg_read(X.UC_X86_REG_MXCSR)&0xffc0==0x1f80;return cc
            def store(address,data,total=None):
                total=len(data) if total is None else total;m.mem_write(address-16,b'\xa5'*(total+48));m.mem_write(address,bytes(data))
            def check(address,data,total=None):
                total=len(data) if total is None else total;assert bytes(m.mem_read(address-16,total+48))==b'\xa5'*16+bytes(data)+b'\xa5'*(total-len(data)+32)
            if artifact=='private':
                assert not call('crop_info',[plan]);assert struct.unpack('<3I',m.mem_read(plan,12))==(page_size,32 if x86 else 40,52)
            accepted=0
            for kind in ('pixel','mils'):
                cases=json.loads((HERE/(kind+'-cases.json')).read_bytes());gold=(HERE/('original-'+kind+'-vectors.bin')).read_bytes()
                for index,r in enumerate(cases):
                    data,stride=source(r['width'],r['height'],r['pixel'],r['seed']);praw=struct.pack(page_format,input_data,lease,len(data),r['width'],r['height'],stride,r['dpi'],r['dpi']+1,r['pixel']);rraw=struct.pack('<4i',*r['rect']);expected=gold[r['offset']:r['offset']+r['bytes']];cc_expected=struct.unpack_from('<I',expected)[0]
                    store(page,praw);store(rect,rraw);store(input_data,data);store(plan,b'',52)
                    method='sc_crop_mils' if kind=='mils' else 'sc_crop_pixels';cc=call(method+'_plan',[page,rect,plan]);assert cc==cc_expected,(arch,artifact,kind,index,cc,cc_expected)
                    if cc:check(plan,b'',52)
                    else:
                        accepted+=1;check(plan,expected[4:56]);values=struct.unpack('<8i5I',expected[4:56]);w,h,row,n=values[8:12];store(output_data,b'',n);store(out_page,b'',page_size)
                        assert not call(method,[page,rect,output_data,n,out_page]);actual=struct.unpack(page_format,m.mem_read(out_page,page_size));assert actual[:9]==(output_data,lease,n,w,h,row,r['dpi'],r['dpi']+1,r['pixel'])
                        logical=(w+7)//8 if not r['pixel'] else w*(3 if r['pixel']==2 else 1);packed=b''.join(bytes(m.mem_read(output_data+y*row,logical)) for y in range(h));assert packed==expected[56:]
                        for y in range(h):assert bytes(m.mem_read(output_data+y*row+logical,row-logical))==bytes(row-logical)
                        output=bytes(m.mem_read(output_data,n));check(output_data,output);check(input_data,data);check(page,praw);check(rect,rraw)
                        assert not call(method,[page,rect,input_data,len(data),page]);assert bytes(m.mem_read(input_data,n))==output;actual=struct.unpack(page_format,m.mem_read(page,page_size));assert actual[:9]==(input_data,lease,n,w,h,row,r['dpi'],r['dpi']+1,r['pixel'])
                        assert bytes(m.mem_read(input_data-16,16))==b'\xa5'*16 and bytes(m.mem_read(input_data+len(data),32))==b'\xa5'*32
                    check(rect,rraw);wire.extend(expected)
            cases=json.loads((HERE/'receiver-cases.json').read_bytes());gold=(HERE/'original-receiver-vectors.bin').read_bytes()
            for r in cases:
                raw=struct.pack('<4i',*r['default']);expected=gold[r['offset']:r['offset']+16];store(rect,raw);store(plan,b'',16);assert not call('sc_crop_receiver',[r['width'],r['rows'],r['dpi'],rect,plan]);check(plan,expected);check(rect,raw);assert not call('sc_crop_receiver',[r['width'],r['rows'],r['dpi'],rect,rect]);check(rect,expected);wire.extend(expected)
            fallback=0
            for w,h,cw,ch in ((5,1754,338,258),(1754,5,258,338)):
                for pixel in range(4):
                    data,stride=source(w,h,pixel,42);praw=struct.pack(page_format,input_data,lease,len(data),w,h,stride,150,300,pixel);store(page,praw);store(input_data,data);store(plan,b'',20);assert not call('tp_plan',[w,h,cw,ch,pixel,plan]);pw,ph,row,n,needed=struct.unpack('<5I',m.mem_read(plan,20));assert (pw,ph)==(w,h)
                    pal=struct.pack('<I',256)+b''.join(bytes((i,i,i,0)) for i in range(256));store(palette,pal);store(output_data,b'',n);store(workspace,b'',needed)
                    assert not call('tp_prepare',[page,palette if pixel==3 else 0,cw,ch,output_data,n,workspace,needed]);logical=(w+7)//8 if pixel==0 else w*(3 if pixel==2 else 1);expected=bytearray()
                    for y in range(h):
                        raw=bytearray(data[y*stride:y*stride+logical])
                        if pixel==0 and w&7:raw[-1]&=(255<<(8-(w&7)))&255
                        expected.extend(raw+bytes(row-logical))
                    check(output_data,expected);check(input_data,data);check(page,praw);check(palette,pal);fallback+=1
            store(plan,b'',52);assert call('sc_crop_pixels_plan',[0,rect,plan])==10;check(plan,b'',52)
            assert call('sc_crop_receiver',[0,1,150,rect,plan])==10;check(plan,b'',52)
            (work/(arch+'-'+artifact+'-vectors.bin')).write_bytes(wire)
            rows.append(dict(arch=arch,artifact=artifact,PE=pin(path.read_bytes()),calls=calls,pixel_cases=2240,mils_cases=360,receiver_cases=1750,accepted_copy_cases=accepted,in_place_cases=accepted,fallback_prepare_cases=fallback,source_page_bytes=page_size,vectors=pin(wire),full_width_pointer_lease_metadata_stack_integer_XMM_FP_control_and_buffer_guards=True,OS_imports_executed=False))
    assert all(pin((ROOT/n).read_bytes())['sha256']==h for n,h in pins.items())
    result=dict(result='PASS-current-crop-pixels-and-preview-fallback-private-bound-PE-CPU-ABI',rows=rows,calls=sum(r['calls'] for r in rows),source_pins=pins,fixture=pin(fixture.encode()),commands=commands,Windows_execution=False,original_full_SDK_ABI=False,USB_opened=False,driver_complete=False)
    (work/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('rows','source_pins','commands')},indent=2));print(str(work))
if __name__=='__main__':main()
