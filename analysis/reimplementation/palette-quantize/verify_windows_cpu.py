"""Execute own import-free DLL exports in x86/x64 CPU emulation, no OS."""
from pathlib import Path
import hashlib,importlib.util,json,struct
import pefile
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
from cpu_indexed import CPU
EXPORTS={'ix_palette_fixed','ix_palette_web','ix_palette_nearest','ix_dither_size','ix_dither_init','ix_dither_init_match','ix_dither_row'}
def main():
 palettes={c['name']:struct.pack('<I',c['count'])+bytes.fromhex(c['colors'])+bytes(1024-4*c['count']) for c in json.loads((HERE/'palettes.json').read_bytes())};matching=json.loads((HERE/'nearest-cases.json').read_bytes());frames=json.loads((HERE/'frame-cases.json').read_bytes());ref=(HERE/'original-indexed-vectors.bin').read_bytes();matched=(HERE/'original-nearest.bin').read_bytes();results=[]
 for arch in ('x86','x64'):
  A=lambda n:n+(0x123400000000 if arch=='x64' else 0)
  path=HERE/'windows'/('indexed-'+arch)/'m1136_indexed_partial.dll';pe=pefile.PE(str(path));assert not getattr(pe,'DIRECTORY_ENTRY_IMPORT',[]) and {s.name.decode() for s in pe.DIRECTORY_ENTRY_EXPORT.symbols}==EXPORTS;cpu=CPU(path,arch);m=cpu.mu
  if arch=='x64':m.mem_map(A(0x20000000),0x800000)
  calls=0;vectors=bytearray();near=bytearray();in_place=0
  for bits in range(1,9):
   assert not cpu.call('ix_palette_fixed',[bits,A(0x20100000)]);calls+=1;assert bytes(m.mem_read(A(0x20100000),1028))==palettes['fixed'+str(bits)]
  assert not cpu.call('ix_palette_web',[A(0x20100000)]);calls+=1;assert bytes(m.mem_read(A(0x20100000),1028))==palettes['web']
  for c in matching:
   body=palettes[c['palette']];m.mem_write(A(0x20100000),body);m.mem_write(A(0x20101000),b'\xa5'*34);assert not cpu.call('ix_palette_nearest',[A(0x20100000),*c['rgb'],A(0x20101010)]);calls+=1;out=bytes(m.mem_read(A(0x20101000),34));assert out[:16]==out[18:]==b'\xa5'*16 and struct.unpack('<H',out[16:18])[0]==c['index'] and bytes(m.mem_read(A(0x20100000),1028))==body;near.extend(out[16:18])
  for c in frames:
   w,h=c['width'],c['height'];m.mem_write(A(0x20100000),palettes[c['palette']]);assert not cpu.call('ix_dither_size',[w,A(0x20101000)]);calls+=1;n=struct.unpack('<I',m.mem_read(A(0x20101000),4))[0];assert n==67616+12*(w+2);match=None
   if c.get('match'):
    table=[2 if c['match']=='forced' else 256 if c['match']=='empty-slot' else 0]*32768
    if c['match']=='sparse':table[0]=2
    match=struct.pack('<32768I',*table);m.mem_write(A(0x20500000),match)
   assert not cpu.call('ix_dither_init_match',[w,A(0x20100000),A(0x20500000) if match is not None else 0,A(0x20200000),n]);calls+=1;source=bytes.fromhex(c['input'])
   for y in range(h):
    line=source[y*w*3:(y+1)*w*3];m.mem_write(A(0x20300000),line+b'\xa5'*16);m.mem_write(A(0x20400000),b'\xa5'*(w+32))
    if not y:m.mem_write(A(0x20600000),bytes(m.mem_read(A(0x20200000),n)))
    assert not cpu.call('ix_dither_row',[A(0x20300000),w,A(0x20400010),w,A(0x20200000),n]);calls+=1;indices=bytes(m.mem_read(A(0x20400010),w));errors=bytes(m.mem_read(A(0x20200000)+n-12*(w+2),12*(w+2)));r=c['rows'][y];assert indices+errors==ref[r['offset']:r['offset']+r['bytes']] and bytes(m.mem_read(A(0x20300000),3*w+16))==line+b'\xa5'*16 and bytes(m.mem_read(A(0x20400000),16))==bytes(m.mem_read(A(0x20400010)+w,16))==b'\xa5'*16;vectors.extend(indices+errors)
    if not y:
     assert not cpu.call('ix_dither_row',[A(0x20300000),w,A(0x20300000),w,A(0x20600000),n]);calls+=1;in_place+=1;assert bytes(m.mem_read(A(0x20300000),w))==indices and bytes(m.mem_read(A(0x20300000)+w,2*w+16))==line[w:]+b'\xa5'*16 and bytes(m.mem_read(A(0x20600000),n))==bytes(m.mem_read(A(0x20200000),n))
   if match is not None:assert bytes(m.mem_read(A(0x20500000),131072))==match
  # Exercise the ordinary initializer export as well as its optional-table form.
  m.mem_write(A(0x20100000),palettes['web']);assert not cpu.call('ix_dither_size',[1,A(0x20101000)]);calls+=1;n=struct.unpack('<I',m.mem_read(A(0x20101000),4))[0];assert not cpu.call('ix_dither_init',[1,A(0x20100000),A(0x20200000),n]);calls+=1
  before=bytes(m.mem_read(A(0x20200000),n));assert cpu.call('ix_dither_row',[A(0x20300000),1,A(0x20400000),0,A(0x20200000),n])==10 and bytes(m.mem_read(A(0x20200000),n))==before;calls+=1
  assert bytes(vectors)==ref and bytes(near)==matched
  (HERE/('windows-'+arch+'-vectors.bin')).write_bytes(vectors);(HERE/('windows-'+arch+'-nearest.bin')).write_bytes(near);results.append(dict(arch=arch,bytes=path.stat().st_size,sha256=hashlib.sha256(path.read_bytes()).hexdigest(),calls=calls,exports=sorted(EXPORTS),frames=len(frames),rows=sum(c['height'] for c in frames),in_place_rows=in_place,nearest_cases=len(matching),vector_sha256=hashlib.sha256(vectors).hexdigest(),nearest_sha256=hashlib.sha256(near).hexdigest(),nonvolatile_integer_and_XMM_registers_preserved=True,x64_integer_seeds_full_width=True,x64_high_address_buffers=arch=='x64',stack_cleanup_checked=True,CPU_emulation=True,Windows_execution=False))
 result=dict(result='PASS-own-indexed-x86-x64-CPU-and-private-ABI',builds=results,original_SDK_ABI=False,Windows_execution=False,driver_complete=False);(HERE/'windows-CPU-results.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
if __name__=='__main__':main()
