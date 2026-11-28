"""Execute current x86/x64 preview editing instructions against original data."""
from pathlib import Path
import hashlib,json,struct
from verify_pe_progress import PE
HERE=Path(__file__).resolve().parent
def main():
 cases=json.loads((HERE/'cases.json').read_bytes());gold=(HERE/'original-vectors.bin').read_bytes();rows=[]
 for bits in (32,64):
  pe=PE(bits,0);m=pe.mu;symbols={}
  for line in (pe.path.parent/'private-symbols.map').read_text().splitlines():
   fields=line.split()
   if len(fields)>2 and fields[1].lstrip('_') in ('spe_plan','spe_prepare'):symbols[fields[1].lstrip('_')]=int(fields[2],16)
  assert len(symbols)==2;page=pe.data+0x1000;options=page+128;plan=page+192;palette=page+256;result=page+1400;source=pe.data+0x20000;dest=pe.data+0x40000;wire=bytearray()
  for c in cases:
   raw=bytes.fromhex(c['input']);m.mem_write(source,raw+b'\xa5'*32);fmt='<II6IH2x' if bits==32 else '<QQ6IH6x';m.mem_write(page,struct.pack(fmt,source,0,len(raw),c['w'],c['h'],c['stride'],150,150,c['source_pixel']));m.mem_write(options,struct.pack('<HHh2xi',c['target_pixel'],c['xfer'],c['brightness'],c['contrast']));assert not pe.call([page,options,plan],symbols['spe_plan'],cdecl=True);stride,n,pixel=struct.unpack('<IIH2x',m.mem_read(plan,12));m.mem_write(dest,b'\xa5'*(n+32));assert not pe.call([page,options,dest,n,palette,result],symbols['spe_prepare'],cdecl=True)
   actual=struct.unpack(fmt,m.mem_read(result,36 if bits==32 else 48));assert actual==(dest,0,n,c['w'],c['h'],stride,150,150,pixel);count=struct.unpack('<I',m.mem_read(palette,4))[0];out=struct.pack('<4I',pixel,stride,n,count)+bytes(m.mem_read(palette+4,1024))+bytes(m.mem_read(dest,n));assert out==gold[c['offset']:c['offset']+c['bytes']] and hashlib.sha256(out).hexdigest()==c['sha256'];wire.extend(out);assert bytes(m.mem_read(source,len(raw)))==raw and bytes(m.mem_read(dest+n,32))==b'\xa5'*32
  assert wire==gold;rows.append(dict(bits=bits,cases=len(cases),calls=pe.calls,bytes=len(wire),sha256=hashlib.sha256(wire).hexdigest(),PE_sha256=pe.sha,full_width_pointers=True,stack_and_nonvolatile_registers_checked=True,Windows_execution=False,USB_opened=False))
 result=dict(result='PASS-current-PE-immutable-preview-edit-instructions',rows=rows,cases_per_arch=len(cases),calls=sum(r['calls'] for r in rows),driver_complete=False);(HERE/'PE-edits-results.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
if __name__=='__main__':main()
