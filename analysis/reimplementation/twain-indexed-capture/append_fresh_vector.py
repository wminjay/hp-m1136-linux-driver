"""One original identity conversion with changed conversion-time system colors."""
from pathlib import Path
import hashlib,importlib.util,json,struct
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def fnv(raw):
 h=14695981039346656037
 for v in raw:h=((h^v)*1099511628211)&0xffffffffffffffff
 return h
def main():
 ref=json.loads((HERE/'original-reference-results.json').read_bytes());cases=json.loads((HERE/'capture-cases.json').read_bytes());vectors=bytearray((HERE/'original-capture-vectors.bin').read_bytes());assert len(cases)==ref['configs']==50 and hashlib.sha256(vectors).hexdigest()==ref['sha256'];base=HERE/'base50';base.mkdir(mode=0o700)
 for n in ('original-reference-results.json','capture-cases.json','original-capture-vectors.bin'):(base/n).write_bytes((HERE/n).read_bytes())
 spec=importlib.util.spec_from_file_location('fresh_system_original',HERE/'original_frame.py');model=importlib.util.module_from_spec(spec);spec.loader.exec_module(model)
 class Fresh(model.adaptive.Adaptive):
  def guard(self,m,a,size,ctx):
   if self.imports.get(a)=='GetSystemPaletteEntries':self.os_colors=bytes(((i*(17+c*26)+c*39+13+17)&255) if c<3 else 0 for i in range(256) for c in range(4))
   super().guard(m,a,size,ctx)
 constructor=Fresh();rgb=b'abcdefghijklmnopqr';bgr=bytes(rgb[i+c] for i in range(0,len(rgb),3) for c in (2,1,0));built=constructor.build(bgr,3,2,9,256,20,0);count=struct.unpack_from('<I',built)[0];palette=built[4:4+4*count];has_match,dither=struct.unpack_from('<II',built,1028);assert not has_match and dither;quant=model.indexed.Indexed();quant.start(3,palette);indices=b''.join(quant.row(bgr[y*9:(y+1)*9])[0] for y in range(2));quant.finish();resizer=model.Resizer();indices=resizer.frame(indices,3,2,6,4,palette);full=palette+bytes(1024-len(palette));before=struct.pack('<I',count)+full;cache=struct.pack('<HH',256,0)+b''.join(bytes([0,full[4*i+2],full[4*i+1],full[4*i]]) for i in range(256));pixels=bytes(full[4*v+c] for v in indices for c in (2,1,0));body=before+before+cache+indices+pixels;record=dict(profile=2,selector=1004,reserved=20,dpi=2400,brightness=0,contrast=0,width=6,height=4,count=count,input_RGB=rgb.hex(),offset=len(vectors),bytes=len(body),sha256=hashlib.sha256(body).hexdigest(),index_hash=fnv(indices),palette_hash=fnv(palette),cache_hash=fnv(cache),RGB_hash=fnv(pixels),system_color_shift=17);cases.append(record);vectors.extend(body)
 (HERE/'fresh-reference-results.json').write_text(json.dumps(dict(case=record,constructor_fixtures=constructor.stats,resizer_fixtures=resizer.events,actual_original_components=True,conversion_system_colors_shift17=True,Windows_execution=False,physical_scan=False,driver_complete=False),indent=2)+'\n')
 header=[]
 for c in cases:header.append('    {'+','.join(str(c[k]) for k in ('profile','selector','reserved','dpi','brightness','contrast','width','height','count'))+','+','.join('UINT64_C('+str(c[k])+')' for k in ('index_hash','palette_hash','cache_hash','RGB_hash'))+'},')
 (ROOT/'test_capture_indexed_vectors.h').write_text('/* Frozen original-component vectors; synthetic capture only. */\nstruct indexed_vector {uint32_t profile,selector,reserved,dpi;int32_t brightness,contrast;uint32_t width,height,count;uint64_t indices,palette,cache,rgb;};\nstatic const struct indexed_vector indexed_vectors[]={\n'+'\n'.join(header)+'\n};\n');(HERE/'capture-cases.json').write_text(json.dumps(cases,indent=2)+'\n');(HERE/'original-capture-vectors.bin').write_bytes(vectors);ref.update(configs=51,profiles=3,image_patterns=2,fresh_system_color_case=True,bytes=len(vectors),sha256=hashlib.sha256(vectors).hexdigest());(HERE/'original-reference-results.json').write_text(json.dumps(ref,indent=2)+'\n');print(json.dumps(dict(result='PASS-fresh-conversion-system-color-original-vector',configs=len(cases),sha256=ref['sha256'],driver_complete=False)))
if __name__=='__main__':main()
