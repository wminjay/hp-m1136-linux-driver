"""Execute current x86/x64 DS private preview functions with guarded ABI."""
from pathlib import Path
import argparse,datetime,hashlib,json,secrets,struct
import importlib.util
def module(name,path):
 spec=importlib.util.spec_from_file_location(name,path);out=importlib.util.module_from_spec(spec);spec.loader.exec_module(out);return out
def pin(raw):return dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
HERE=Path(__file__).resolve().parent
def main():
    parser=argparse.ArgumentParser();parser.add_argument('--host',type=Path,required=True);a=parser.parse_args();host=a.host.absolute();work=HERE/('color-PE-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3));work.mkdir(mode=0o700)
    engine=module('color_current_PE_engine',HERE.parent/'twain-live-preview/verify_pe_progress.py');engine.HERE=work
    old=HERE.parent/'twain-live-preview';suites=[('legacy',json.loads((old/'cases.json').read_bytes()),(old/'original-vectors.bin').read_bytes()),('color',json.loads((HERE.parent/'twain-edit-order/color-cases.json').read_bytes()),(HERE.parent/'twain-edit-order/original-color-vectors.bin').read_bytes())];rows=[]
    for bits in (32,64):
        arch='x86' if bits==32 else 'x64';target=work/'windows'/('capture-'+arch);target.mkdir(parents=True)
        for name in ('m1136_twain_capture_partial.ds','private-symbols.map'):(target/name).write_bytes((host/('capture-'+arch)/name).read_bytes())
        pe=engine.PE(bits,0);m=pe.mu;symbols={}
        for line in (target/'private-symbols.map').read_text().splitlines():
            fields=line.split()
            if len(fields)>2 and fields[1].lstrip('_') in ('spe_plan','spe_prepare'):symbols[fields[1].lstrip('_')]=int(fields[2],16)
        assert len(symbols)==2;page=pe.data+0x1000;options=page+128;plan=page+192;palette=page+256;result=page+1400;edits=page+1600;source=pe.data+0x20000;dest=pe.data+0x40000
        for suite,cases,gold in suites:
            wire=bytearray();start=pe.calls
            for c in cases:
                raw=bytes.fromhex(c['input']);m.mem_write(source,raw+b'\xa5'*32);fmt='<II6IH2x' if bits==32 else '<QQ6IH6x';spixel=c['source'] if suite=='color' else c['source_pixel'];target_pixel=c['target'] if suite=='color' else c['target_pixel'];m.mem_write(page,struct.pack(fmt,source,0,len(raw),c['w'],c['h'],c['stride'],150,150,spixel))
                ptr=0;records=bytes(260)
                if suite=='color':records=struct.pack('<I',4)+b''.join(struct.pack('<Ii',k,v) for k,v in zip((0,7,8,9),(c['invert'],*c['channels'])))+bytes(28*8);ptr=edits;m.mem_write(edits,records)
                m.mem_write(options,struct.pack('<HHh2xiI' if bits==32 else '<HHh2xi4xQ',target_pixel,c['xfer'],c['brightness'],c['contrast'],ptr));assert not pe.call([page,options,plan],symbols['spe_plan'],cdecl=True);stride,n,pixel=struct.unpack('<IIH2x',m.mem_read(plan,12));m.mem_write(dest,b'\xa5'*(n+32));assert not pe.call([page,options,dest,n,palette,result],symbols['spe_prepare'],cdecl=True)
                actual=struct.unpack(fmt,m.mem_read(result,36 if bits==32 else 48));assert actual==(dest,0,n,c['w'],c['h'],stride,150,150,pixel);count=struct.unpack('<I',m.mem_read(palette,4))[0];out=struct.pack('<4I',pixel,stride,n,count)+bytes(m.mem_read(palette+4,1024))+bytes(m.mem_read(dest,n));assert out==gold[c['offset']:c['offset']+c['bytes']] and hashlib.sha256(out).hexdigest()==c['sha256'];wire.extend(out);assert bytes(m.mem_read(source,len(raw)))==raw and bytes(m.mem_read(dest+n,32))==b'\xa5'*32
                if ptr:assert bytes(m.mem_read(edits,260))==records
            assert wire==gold;rows.append(dict(arch=arch,suite=suite,cases=len(cases),calls=pe.calls-start,vectors=pin(wire),PE_sha256=pe.sha,private_options_bytes=16 if bits==32 else 24,full_width_pointers=True,stack_and_nonvolatile_registers_checked=True,Windows_execution=False,USB_opened=False))
    result=dict(result='PASS-current-DS-preview-color-and-legacy-instructions',rows=rows,calls=sum(r['calls'] for r in rows),driver_complete=False,stage_complete=False);(work/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2));print(str(work))
if __name__=='__main__':main()
