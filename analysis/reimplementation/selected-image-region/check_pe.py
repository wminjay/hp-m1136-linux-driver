"""Current x86/x64 private and bound Layout/ROI/request CPU and ABI checks."""
from pathlib import Path
import datetime,hashlib,importlib.util,json,re,secrets,struct,subprocess,sys
import pefile
from unicorn import x86_const as X
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2];sys.path.insert(0,str(ROOT))
from test_twain_roi import corpus,request_corpus
from test_twain_selected import corpus as selected_corpus
LIBS='/opt/homebrew/Cellar/lld/23.1.6/lib:/opt/homebrew/Cellar/llvm/23.1.6/lib:/opt/homebrew/Cellar/z3/5.4.1/lib:/opt/homebrew/Cellar/xz/5.8.4/lib:/opt/homebrew/Cellar/lz4/1.11.1/lib'
def pin(raw):return dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
def main():
    work=HERE/('PE-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3));work.mkdir(mode=0o700)
    helper=HERE.parent/'palette-quantize/cpu_indexed.py';spec=importlib.util.spec_from_file_location('roi_cpu',helper);engine=importlib.util.module_from_spec(spec);spec.loader.exec_module(engine)
    stems=('twain_core','twain_scan_settings','twain_dib','twain_file');headers=('twain_core.h','twain_scan_settings.h','twain_dib.h','twain_file.h','twain_palette.h','scan_edit_order.h','scan_output_scale.h')
    fixture='#include "twain_scan_settings.h"\n#include <stddef.h>\nuint32_t roi_info(uint32_t *out){const uint32_t values[]={sizeof(struct tw_source),offsetof(struct tw_source,scan_roi),offsetof(struct tw_source,state),offsetof(struct tw_source,acquiring),offsetof(struct tw_source,async_pending),offsetof(struct tw_source,held),offsetof(struct tw_source,uncertain),sizeof(struct tw_scan_request),offsetof(struct tw_source,selected_roi),offsetof(struct tw_source,selected_extent),offsetof(struct tw_source,selected_present),offsetof(struct tw_source,settings_active),offsetof(struct tw_source,settings_job)};for(unsigned i=0;i<13;i++)out[i]=values[i];return 0;}\nuint32_t roi_prepare(struct tw_source *s,uint16_t unit,uint16_t dpi,uint16_t state){const struct tw_profile p={1,150,150};tw_source_initialize(s,0,p);if(!tw_source_enable_scan_settings(s))return 10;s->state=state;s->units=unit;s->profile.x_dpi=s->profile.y_dpi=dpi;return 0;}\n'
    commands=[];rows=[];names=('tw_scan_layout','tw_scan_endpoints','tw_source_set_scan_size_region','tw_source_scan_request','tw_source_scan_region','tw_source_select_preview','tw_source_clear_selected','tw_source_set_scan_region')
    def run(label,args,cwd,env=None):
        r=subprocess.run(list(map(str,args)),cwd=cwd,env=env,capture_output=True,timeout=120)
        for n in ('stdout','stderr'):(cwd/(label+'.'+n)).write_bytes(getattr(r,n))
        commands.append(dict(label=label,argv=list(map(str,args)),wait=r.returncode));assert not r.returncode and not r.stderr,(label,r.stderr.decode())
    source_pins={}
    for arch in ('x86','x64'):
        folder=work/arch;folder.mkdir(mode=0o700);x86=arch=='x86'
        for n in (*[s+'.c' for s in stems],*headers):
            raw=(ROOT/'driver_reimplementation/native'/n).read_bytes();(folder/n).write_bytes(raw);source_pins['driver_reimplementation/native/'+n]=pin(raw)['sha256']
        (folder/'fixture.c').write_text(fixture)
        flags=['/opt/homebrew/Cellar/llvm/20.1.2/bin/clang','--target='+('i686-pc-windows-msvc' if x86 else 'x86_64-pc-windows-msvc'),'-std=c11','-Wall','-Wextra','-Werror','-O2','-ffreestanding','-ffp-contract=off','-fno-builtin','-fno-stack-protector','-fno-ident',*(['-mno-sse','-mno-sse2'] if x86 else ['-fasynchronous-unwind-tables']),'-c']
        for stem in (*stems,'fixture'):run('compile-'+stem,flags+[stem+'.c','-o',stem+'.obj'],folder)
        (folder/'roi.def').write_text('LIBRARY m1136_roi_private\nEXPORTS\n'+''.join('    '+n+'\n' for n in (*names,'roi_info','roi_prepare')))
        run('link',['/opt/homebrew/Cellar/lld/23.1.6/bin/lld-link','/dll','/noentry','/nodefaultlib','/machine:'+arch,'/subsystem:windows,'+('5.01' if x86 else '6.00'),*(['/safeseh'] if x86 else ['/highentropyva']),'/dynamicbase','/nxcompat','/Brepro','/opt:ref','/opt:icf','/def:roi.def','/out:roi_private.dll','/implib:roi_private.lib',*[s+'.obj' for s in (*stems,'fixture')]],folder,{'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C','DYLD_LIBRARY_PATH':LIBS})
        path=folder/'roi_private.dll';pe=pefile.PE(data=path.read_bytes());assert not getattr(pe,'DIRECTORY_ENTRY_IMPORT',[])
        private=engine.CPU(path,arch);extra=0 if x86 else 0x123400000000;base=0x20100010+extra
        if extra:private.mu.mem_map(0x20000000+extra,0x800000)
        def invoke(cpu,name,args):
            for reg,val in ((X.UC_X86_REG_FPCW,0x27f),(X.UC_X86_REG_FPSW,0),(X.UC_X86_REG_FPTAG,0xffff),(X.UC_X86_REG_MXCSR,0x1f80)):cpu.mu.reg_write(reg,val)
            result=cpu.call(name,args);assert cpu.mu.reg_read(X.UC_X86_REG_FPCW)==0x27f and cpu.mu.reg_read(X.UC_X86_REG_MXCSR)&0xffc0==0x1f80;return result
        assert not invoke(private,'roi_info',[base]);info=struct.unpack('<13I',private.mu.mem_read(base,52));source_size,roi_offset,state_offset,acquire_offset,async_offset,held_offset,uncertain_offset,request_size,selected_offset,extent_offset,present_offset,settings_offset,job_offset=info
        assert source_size<12000 and request_size==48
        source=base+4096;input_address=base+20000;output=base+22000;cache={}
        def prepared(unit=0,dpi=150,state=5):
            key=(unit,dpi,state)
            if key not in cache:
                assert not invoke(private,'roi_prepare',[source,unit,dpi,state]);cache[key]=bytes(private.mu.mem_read(source,source_size))
            return cache[key]
        for artifact in ('private','bound'):
            if artifact=='private':cpu=private;pe_path=path
            else:
                bound=HERE/'windows'/('capture-'+arch);pe_path=bound/'m1136_twain_capture_partial.ds';cpu=engine.CPU(pe_path,arch)
                if extra:cpu.mu.mem_map(0x20000000+extra,0x800000)
                table=(bound/'private-symbols.map').read_text()
                for n in names:
                    match=re.search(r'^\s+\w+:\w+\s+_?'+n+r'\s+([0-9a-fA-F]+)\s',table,re.M);assert match,n;cpu.exports[n]=int(match[1],16)
            m=cpu.mu;calls=0;wire=bytearray()
            def call(name,args):
                nonlocal calls
                calls+=1;return invoke(cpu,name,args)
            def store(address,raw,total=None):
                total=len(raw) if total is None else total;m.mem_write(address-16,b'\xa5'*(total+48));m.mem_write(address,bytes(raw))
            def check(address,raw,total=None):
                total=len(raw) if total is None else total;assert bytes(m.mem_read(address-16,total+48))==b'\xa5'*16+raw+b'\xa5'*(total-len(raw)+32)
            layout_input,layout_gold=corpus('layout')
            for i in range(len(layout_input)//32):
                values=struct.unpack_from('<8i',layout_input,i*32);raw=bytearray(prepared(*values[4:7]));raw[roi_offset:roi_offset+16]=struct.pack('<4i',*values[:4]);store(source,raw);store(output,b'',28)
                assert not call('tw_scan_layout',[source,1,output]);expected=layout_gold[i*28:(i+1)*28];check(output,expected);check(source,raw);wire.extend(expected)
            wire_input,wire_gold=corpus('wire')
            for i in range(len(wire_input)//24):
                raw=wire_input[i*24:(i+1)*24];v=struct.unpack('<6i',raw);store(input_address,raw[:16]);store(output,b'',16)
                assert not call('tw_scan_endpoints',[input_address,v[4],v[5],output]);expected=wire_gold[i*16:(i+1)*16];check(output,expected);check(input_address,raw[:16]);wire.extend(expected)
            request_input,request_gold=request_corpus()
            for i in range(len(request_input)//24):
                rect=request_input[i*24:i*24+16];raw=bytearray(prepared());raw[roi_offset:roi_offset+16]=rect;store(source,raw);store(output,b'',48);cc=call('tw_source_scan_request',[source,output]);wanted=request_gold[i*20:(i+1)*20];expected_cc=struct.unpack_from('<I',wanted)[0];assert cc==expected_cc,(arch,artifact,i,cc,expected_cc)
                if cc:check(output,b'',48)
                else:
                    t,l,b,r=struct.unpack('<4I',wanted[4:]);width=((r-l)*150+99)//100;rows_n=((b-t)*150+99)//100;unit=8*1024*1024;capacity=((width*rows_n+1024*1024+unit-1)//unit)*unit
                    expected=struct.pack('<9IhHIi',150,1,t,l,b,r,min(capacity,16*1024*1024),capacity,capacity,0,0,150,0)
                    check(output,expected)
                check(source,raw);wire.extend(wanted)
            setter_cases=0
            for r in json.loads((HERE.parent/'twain-layout-roi/wire-cases.json').read_bytes())[::3]:
                rect=r['rect'];raw=prepared();store(source,raw);data=struct.pack('<4i',*rect);store(input_address,data)
                valid=all(-1000000<=n<=1000000 for n in rect) and 0<rect[2]-rect[0]<=15000 and 0<rect[3]-rect[1]<=15000
                cc=call('tw_source_set_scan_size_region',[source,input_address]);assert cc==(0 if valid else 10)
                expected=bytearray(raw)
                if valid:expected[roi_offset:roi_offset+16]=data
                check(source,expected);check(input_address,data);setter_cases+=1
            for offset in (acquire_offset,async_offset,held_offset,uncertain_offset):
                raw=bytearray(prepared());raw[offset:offset+2]=b'\x01\x00';store(source,raw);store(input_address,struct.pack('<4i',-9,-1,8509,11700));assert call('tw_source_set_scan_size_region',[source,input_address])==11;check(source,raw)
            for state in (3,6,7):
                raw=prepared(state=state);store(source,raw);assert call('tw_source_set_scan_size_region',[source,input_address])==11;check(source,raw)
            store(output,b'',28);assert call('tw_scan_layout',[source,1,output])==11;check(output,b'',28)
            store(output,b'',16);assert call('tw_scan_endpoints',[0,850,0,output])==10;check(output,b'',16)
            assert call('tw_scan_endpoints',[input_address,850,2,output])==10;check(output,b'',16)
            selected_input,selected_gold=selected_corpus()
            for i in range(len(selected_input)//24):
                values=struct.unpack_from('<6i',selected_input,i*24);region=struct.pack('<4i',*values[:4]);raw=bytearray(prepared(values[4],values[5],5));raw[roi_offset:roi_offset+16]=struct.pack('<4i',1000,2000,3000,5000)
                for offset in (held_offset,settings_offset,job_offset):raw[offset:offset+2]=b'\x01\x00'
                store(source,raw);store(input_address,region)
                def pointer(expected):
                    call('tw_source_scan_region',[source]);assert m.reg_read(X.UC_X86_REG_EAX if x86 else X.UC_X86_REG_RAX)==expected;check(source,raw)
                pointer(source+roi_offset)
                assert not call('tw_source_select_preview',[source,input_address]);raw[selected_offset:selected_offset+16]=region;raw[extent_offset:extent_offset+16]=region;raw[present_offset:present_offset+2]=b'\x01\x00';check(source,raw);check(input_address,region)
                pointer(source+selected_offset);store(output,b'',28);assert not call('tw_scan_layout',[source,1,output]);expected=selected_gold[28*i:28*(i+1)];check(output,expected);check(source,raw);wire.extend(expected)
                raw[held_offset:held_offset+2]=bytes(2);store(source,raw);signed=struct.pack('<4i',-9,-1,8510,11700);store(input_address,signed);assert not call('tw_source_set_scan_size_region',[source,input_address]);raw[selected_offset:selected_offset+16]=signed;check(source,raw);check(input_address,signed)
                store(input_address,region);assert not call('tw_source_set_scan_region',[source,input_address]);raw[selected_offset:selected_offset+16]=region;check(source,raw)
                assert not call('tw_source_clear_selected',[source]);raw[selected_offset:selected_offset+16]=bytes(16);raw[extent_offset:extent_offset+16]=bytes(16);raw[present_offset:present_offset+2]=bytes(2);check(source,raw);pointer(source+roi_offset)
            for offset in (acquire_offset,async_offset,uncertain_offset):
                raw=bytearray(prepared());raw[held_offset:held_offset+2]=b'\x01\x00';raw[settings_offset:settings_offset+2]=b'\x01\x00';raw[job_offset:job_offset+2]=b'\x01\x00';raw[offset:offset+2]=b'\x01\x00';store(source,raw);store(input_address,struct.pack('<4I',0,0,8501,11691));assert call('tw_source_select_preview',[source,input_address])==11;check(source,raw);assert call('tw_source_clear_selected',[source])==11;check(source,raw)
            (work/(arch+'-'+artifact+'-vectors.bin')).write_bytes(wire)
            rows.append(dict(arch=arch,artifact=artifact,PE=pin(pe_path.read_bytes()),calls=calls,selected_layout_cases=672,selected_setter_clear_and_pointer_cases=672,layout_cases=9360,wire_cases=2340,request_cases=780,setter_cases=setter_cases,vectors=pin(wire),source_bytes=source_size,source_layout_from_current_arch_fixture=True,full_width_pointers_stack_nonvolatile_integer_XMM_FP_and_buffer_guards=True,OS_imports_executed=False))
    assert all(pin((ROOT/n).read_bytes())['sha256']==h for n,h in source_pins.items())
    result=dict(result='PASS-current-selected-region-and-legacy-ROI-private-bound-PE-CPU-ABI',rows=rows,calls=sum(r['calls'] for r in rows),source_pins=source_pins,fixture=pin(fixture.encode()),commands=commands,original_full_SDK_ABI=False,Windows_execution=False,USB_opened=False,driver_complete=False)
    (work/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('rows','source_pins','commands')},indent=2));print(work)
if __name__=='__main__':main()
