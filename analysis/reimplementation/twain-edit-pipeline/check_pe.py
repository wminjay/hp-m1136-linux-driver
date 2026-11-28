"""Guarded private math ABI in both import-free and actual bound DS PEs."""
from pathlib import Path
import argparse,datetime,importlib.util,json,re,secrets,struct
from generate_original import HERE,ROOT,pin
def main():
    parser=argparse.ArgumentParser();parser.add_argument('--host',type=Path,required=True);a=parser.parse_args();host=a.host.absolute();record=json.loads((host/'result.json').read_bytes());assert record['result'].startswith('PASS-')
    work=HERE/('PE-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3));work.mkdir(mode=0o700);helper=HERE.parent/'palette-quantize/cpu_indexed.py';spec=importlib.util.spec_from_file_location('pipeline_math_CPU',helper);engine=importlib.util.module_from_spec(spec);spec.loader.exec_module(engine)
    cases=json.loads((HERE/'pipeline-cases.json').read_bytes());gold=(HERE/'original-pipeline-vectors.bin').read_bytes();previews=json.loads((HERE/'preview-cases.json').read_bytes());preview_gold=(HERE/'original-preview-vectors.bin').read_bytes();bound=json.loads((HERE/'current-builds.json').read_bytes());rows=[]
    for arch in ('x86','x64'):
        for artifact in ('math','bound'):
            folder=host/arch if artifact=='math' else ROOT/bound[arch];path=folder/('m1136_edit_pipeline_partial.dll' if artifact=='math' else 'm1136_twain_capture_partial.ds')
            metadata=record['artifacts'][arch] if artifact=='math' else json.loads((folder/'build-result.json').read_bytes());assert pin(path.read_bytes())=={k:metadata[k] for k in ('bytes','sha256')}
            cpu=engine.CPU(path,arch);m=cpu.mu;A=lambda n:n+(0x123400000000 if arch=='x64' else 0);mask=(1<<(64 if arch=='x64' else 32))-1
            if artifact=='bound':
                for name in ('ep_plan','ep_apply','spe_full_plan','spe_full_prepare'):
                    match=re.search(r'^\s+\w+:\w+\s+_?'+name+r'\s+([0-9a-fA-F]+)\s', (folder/'private-symbols.map').read_text(),re.M);assert match,name;cpu.exports[name]=int(match[1],16)
            if arch=='x64':m.mem_map(A(0x20000000),0x800000)
            page=A(0x20100000);palette=page+128;edits=page+1280;plan_at=page+1600;result_at=page+1800;options=page+1900;source=A(0x20200000);dest=A(0x20300000);workspace=A(0x20400000);fmt='<QQ6IH6x' if arch=='x64' else '<II6IH2x';calls=0;wire=bytearray();counts={}
            def call(name,args):
                nonlocal calls
                calls+=1;return cpu.call(name,[v&mask for v in args])
            def prepare(raw,w,h,pixel,stride,pal,records):
                data=struct.pack(fmt,source,A(0x1234),len(raw),w,h,stride,150,300,pixel);m.mem_write(page,data);m.mem_write(source,raw+b'\xa5'*32);m.mem_write(palette,struct.pack('<I',len(pal)//4)+pal+bytes(1024-len(pal)));m.mem_write(edits,struct.pack('<I',len(records))+b''.join(struct.pack('<Ii',k,v) for k,v in records)+bytes(8*(32-len(records))));m.mem_write(plan_at,b'\xa5'*96);m.mem_write(result_at,b'\xa5'*96);return data
            def check_result(expected,cap,need):
                values=struct.unpack(fmt,m.mem_read(result_at,struct.calcsize(fmt)));ptr,lease,n,w,h,stride,xdpi,ydpi,pixel=values;colors=bytes(m.mem_read(palette,1028));count=struct.unpack_from('<I',colors)[0]
                out=struct.pack('<8I',w,h,pixel,stride,xdpi,ydpi,count,n)+colors[4:4+4*count]+bytes(m.mem_read(ptr,n));assert out==expected,(arch,artifact,pixel,w,h,pin(out),pin(expected));assert not lease
                assert bytes(m.mem_read(ptr+cap,32))==b'\xa5'*32 and bytes(m.mem_read(workspace+need,32))==b'\xa5'*32 and bytes(m.mem_read(result_at+struct.calcsize(fmt),32))==b'\xa5'*32;wire.extend(out)
            selected=cases[2::3]
            for r in selected:
                raw=bytes.fromhex(r['input']);pal=bytes.fromhex(r['palette']);before=prepare(raw,r['w'],r['h'],r['pixel'],r['stride'],pal,r['records']);assert not call('ep_plan',[page,palette if pal else 0,edits,plan_at]);plan=struct.unpack('<10IH2x',m.mem_read(plan_at,44));cap,need=plan[4:6];expected=gold[r['offset']:r['offset']+r['bytes']]
                assert bytes(m.mem_read(plan_at+44,32))==b'\xa5'*32
                for output in (dest,source):
                    m.mem_write(source,raw+b'\xa5'*(cap-len(raw)+32));m.mem_write(dest,b'\xa5'*(cap+32));m.mem_write(workspace,b'\xa5'*(need+32));m.mem_write(result_at,b'\xa5'*96);m.mem_write(palette,struct.pack('<I',len(pal)//4)+pal+bytes(1024-len(pal)))
                    assert not call('ep_apply',[page,palette if pal else 0,edits,output,cap,workspace if need else 0,need,result_at]);check_result(expected,cap,need);assert bytes(m.mem_read(page,len(before)))==before
                    if output==dest:assert bytes(m.mem_read(source,len(raw)))==raw
            counts['ordered']=len(selected)
            for r in previews:
                raw=bytes.fromhex(r['input']);before=prepare(raw,r['w'],r['h'],r['source'],r['stride'],b'',r['records']);m.mem_write(options,struct.pack('<HHh2xi4xQ' if arch=='x64' else '<HHh2xiI',r['target'],r['xfer'],r['brightness'],r['contrast'],edits));assert not call('spe_full_plan',[page,options,plan_at]);plan=struct.unpack('<10IH2x',m.mem_read(plan_at+12,44));cap,need=plan[4:6];m.mem_write(dest,b'\xa5'*(cap+32));m.mem_write(workspace,b'\xa5'*(need+32));assert not call('spe_full_prepare',[page,options,dest,cap,workspace if need else 0,need,palette,result_at]);check_result(preview_gold[r['offset']:r['offset']+r['bytes']],cap,need);assert bytes(m.mem_read(page,len(before)))==before and bytes(m.mem_read(source,len(raw)+32))==raw+b'\xa5'*32
            counts['preview']=len(previews)
            m.mem_write(dest,b'\xa5'*64);m.mem_write(result_at,b'\xa5'*96);assert call('spe_full_prepare',[page,options,dest,0,workspace,0,palette,result_at])==10;assert bytes(m.mem_read(dest,64))==b'\xa5'*64 and bytes(m.mem_read(result_at,96))==b'\xa5'*96
            (work/(arch+'-'+artifact+'-vectors.bin')).write_bytes(wire);rows.append(dict(arch=arch,artifact=artifact,PE=pin(path.read_bytes()),cases=counts,calls=calls,vectors=pin(wire),full_width_pointers=True,stack_and_nonvolatile_integer_and_XMM_registers_checked=True,ordered_in_place_and_disjoint=True,OS_imports_executed=False));print(json.dumps(rows[-1]),flush=True)
    result=dict(result='PASS-ordered-math-and-bound-DS-PE-private-ABI',host=str(host),helper=pin(helper.read_bytes()),rows=rows,calls=sum(r['calls'] for r in rows),CPU_emulation=True,original_SDK_ABI=False,Windows_execution=False,USB_opened=False,driver_complete=False);(work/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(str(work))
if __name__=='__main__':main()
