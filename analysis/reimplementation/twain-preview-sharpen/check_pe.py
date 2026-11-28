"""Current compensation/master preview/viewport in math and bound DS PEs."""
from pathlib import Path
import argparse,datetime,importlib.util,json,re,secrets,struct
from reference_common import HERE,ROOT,pin
from unicorn import x86_const as X
def main():
    parser=argparse.ArgumentParser();parser.add_argument('--host',type=Path,required=True);a=parser.parse_args();host=a.host.absolute();record=json.loads((host/'result.json').read_bytes());assert record['result'].startswith('PASS-')
    work=HERE/('PE-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3));work.mkdir(mode=0o700);helper=HERE.parent/'palette-quantize/cpu_indexed.py';spec=importlib.util.spec_from_file_location('current_preview_CPU',helper);engine=importlib.util.module_from_spec(spec);spec.loader.exec_module(engine)
    levels=json.loads((HERE/'level-cases.json').read_bytes());levelgold=(HERE/'original-level-vectors.bin').read_bytes();previews=json.loads((HERE/'preview-cases.json').read_bytes());previewgold=(HERE/'original-preview-vectors.bin').read_bytes();zooms=json.loads((HERE/'zoom-cases.json').read_bytes());zoomgold=(HERE/'original-zoom-vectors.bin').read_bytes();rows=[]
    for arch in ('x86','x64'):
        for artifact in ('math','bound'):
            folder=host/arch if artifact=='math' else HERE/'windows'/('capture-'+arch);path=folder/('m1136_preview_edit_partial.dll' if artifact=='math' else 'm1136_twain_capture_partial.ds');metadata=record['artifacts'][arch] if artifact=='math' else json.loads((folder/'build-result.json').read_bytes());assert pin(path.read_bytes())=={k:metadata[k] for k in ('bytes','sha256')}
            cpu=engine.CPU(path,arch);m=cpu.mu;A=lambda n:n+(0x123400000000 if arch=='x64' else 0);mask=(1<<(64 if arch=='x64' else 32))-1
            if artifact=='bound':
                for name in ('ps_level','spe_master_plan','spe_master_prepare','tp_zoom_fit'):
                    match=re.search(r'^\s+\w+:\w+\s+_?'+name+r'\s+([0-9a-fA-F]+)\s',(folder/'private-symbols.map').read_text(),re.M);assert match,name;cpu.exports[name]=int(match[1],16)
            if arch=='x64':m.mem_map(A(0x20000000),0x800000)
            page=A(0x20100000);palette=page+128;edits=page+1280;plan_at=page+1600;result_at=page+1800;options=page+1900;scalar=page+2100;source=A(0x20200000);dest=A(0x20300000);workspace=A(0x20400000);fmt='<QQ6IH6x' if arch=='x64' else '<II6IH2x';calls=0;wire=bytearray();counts={}
            def call(name,args):
                nonlocal calls
                calls+=1;m.reg_write(X.UC_X86_REG_FPCW,0x27f);m.reg_write(X.UC_X86_REG_MXCSR,0x1f80);code=cpu.call(name,[v&mask for v in args]);assert m.reg_read(X.UC_X86_REG_FPCW)==0x27f;return code
            selected=levels if artifact=='math' else levels[::5]+[r for r in levels[:60] if r['pixel']==3]
            for r in selected:
                m.mem_write(scalar,b'\xa5'*36);assert not call('ps_level',[r['level'],r['height'],r['master'],r['pixel'],scalar]);expected=levelgold[r['offset']:r['offset']+4];assert bytes(m.mem_read(scalar,36))==expected+b'\xa5'*32;wire.extend(expected)
            counts['levels']=len(selected)
            m.mem_write(scalar,b'\xa5'*36);assert call('ps_level',[1001,1,65535,2,scalar])==10 and bytes(m.mem_read(scalar,36))==b'\xa5'*36
            for r in previews:
                raw=bytes.fromhex(r['input']);before=struct.pack(fmt,source,A(0x1234),len(raw),r['w'],r['h'],r['stride'],150,300,r['source']);records=struct.pack('<I',len(r['records']))+b''.join(struct.pack('<Ii',k,v) for k,v in r['records'])+bytes(8*(32-len(r['records'])));m.mem_write(page,before);m.mem_write(source,raw+b'\xa5'*32);m.mem_write(edits,records);m.mem_write(options,struct.pack('<HHh2xi4xQ' if arch=='x64' else '<HHh2xiI',r['target'],r['xfer'],r['brightness'],r['contrast'],edits));m.mem_write(plan_at,b'\xa5'*96);m.mem_write(palette,b'\xa5'*1060);m.mem_write(result_at,b'\xa5'*96)
                assert not call('spe_master_plan',[page,options,r['master'],plan_at]);plan=struct.unpack('<10IH2x',m.mem_read(plan_at+12,44));cap,need=plan[4:6];assert bytes(m.mem_read(plan_at+56,32))==b'\xa5'*32;m.mem_write(dest,b'\xa5'*(cap+32));m.mem_write(workspace,b'\xa5'*(need+32));assert not call('spe_master_prepare',[page,options,r['master'],dest,cap,workspace if need else 0,need,palette,result_at])
                ptr,lease,n,w,h,stride,xdpi,ydpi,pixel=struct.unpack(fmt,m.mem_read(result_at,struct.calcsize(fmt)));colors=bytes(m.mem_read(palette,1028));count=struct.unpack_from('<I',colors)[0];out=struct.pack('<8I',w,h,pixel,stride,xdpi,ydpi,count,n)+colors[4:4+4*count]+bytes(m.mem_read(ptr,n));expected=previewgold[r['offset']:r['offset']+r['bytes']];assert out==expected,(arch,artifact,r['w'],r['h'],r['target'],r['master'],r['sequence'],pin(out),pin(expected));assert ptr==dest and not lease
                assert bytes(m.mem_read(source,len(raw)+32))==raw+b'\xa5'*32 and bytes(m.mem_read(page,len(before)))==before and bytes(m.mem_read(edits,len(records)))==records
                for ptr,n in ((dest,cap),(workspace,need),(result_at,struct.calcsize(fmt)),(palette,1028)):assert bytes(m.mem_read(ptr+n,32))==b'\xa5'*32
                wire.extend(out)
            counts['master_preview']=len(previews)
            for r in zooms:
                m.mem_write(scalar,b'\xa5'*40);cc=call('tp_zoom_fit',[*r['shape'],scalar]);expected=zoomgold[r['offset']:r['offset']+r['bytes']];out=struct.pack('<I',cc)+bytes(m.mem_read(scalar,8));assert out==expected and bytes(m.mem_read(scalar+8,32))==b'\xa5'*32;wire.extend(out)
            counts['viewport']=len(zooms);(work/(arch+'-'+artifact+'-vectors.bin')).write_bytes(wire);rows.append(dict(arch=arch,artifact=artifact,PE=pin(path.read_bytes()),cases=counts,calls=calls,vectors=pin(wire),full_width_pointers=True,stack_nonvolatile_integer_XMM_and_FP_control_checked=True,OS_imports_executed=False));print(json.dumps(rows[-1]),flush=True)
    result=dict(result='PASS-current-preview-compensation-and-bound-DS-private-PE-ABI',host=str(host),helper=pin(helper.read_bytes()),rows=rows,calls=sum(r['calls'] for r in rows),CPU_emulation=True,original_SDK_ABI=False,Windows_execution=False,USB_opened=False,driver_complete=False);(work/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(str(work))
if __name__=='__main__':main()
