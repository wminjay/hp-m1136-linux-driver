"""Use current PEs with the previous callback ABI harness and raw fixtures."""
from pathlib import Path
import ast,json,struct,subprocess
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def main():
 old=HERE.parent/'twain-orientation';(HERE/'verify_pe_progress.py').write_bytes((old/'verify_pe_progress.py').read_bytes())
 source=HERE/'source_layout.c';source.write_text('#include "twain_core.h"\n#include <stddef.h>\nconst unsigned current_offsets[]={offsetof(struct tw_source,profile),offsetof(struct tw_source,brightness),offsetof(struct tw_source,contrast),offsetof(struct tw_source,orientation)};\n');layouts=[]
 for arch,target in [('x86','i686-pc-windows-msvc'),('x64','x86_64-pc-windows-msvc')]:
  obj=HERE/('layout-'+arch+'.obj');args=['/opt/homebrew/Cellar/llvm/20.1.2/bin/clang','-target',target,'-std=c11','-I'+str(ROOT/'driver_reimplementation/native'),'-c',str(source),'-o',str(obj)];r=subprocess.run(args,capture_output=True,timeout=20)
  for ext in ('stdout','stderr'):(HERE/('layout-'+arch+'.'+ext)).write_bytes(getattr(r,ext))
  assert not r.returncode and not r.stderr;raw=obj.read_bytes();count=struct.unpack_from('<H',raw,2)[0];sections=[raw[20+40*i:60+40*i] for i in range(count)];section=next(s for s in sections if s[:8].rstrip(b'\0')==b'.rdata');size,offset=struct.unpack_from('<II',section,16);assert size==16;values=struct.unpack_from('<4I',raw,offset);layouts.append(dict(arch=arch,**dict(zip(('profile_offset','brightness_offset','contrast_offset','orientation_offset'),values))))
 (HERE/'source-layouts.json').write_text(json.dumps(layouts,indent=2)+'\n');text=(old/'verify_pe_settings.py').read_text()
 def replace(a,b):
  nonlocal text
  assert text.count(a)==1,a;text=text.replace(a,b)
 replace('import gc,hashlib,importlib.util,json,struct','import gc,hashlib,importlib.util,json,struct,sys')
 replace('from original_pixels import Original as OrientationOracle',"sys.path.insert(0,str(HERE.parent/'twain-orientation'))\nfrom original_pixels import Original as OrientationOracle")
 replace('self.keep_ratio=0;self.live_source=None;',"self.keep_ratio=0;self.live_source=None;self.edit_brightness=1000;self.edit_contrast=0;self.reference_name='ui-live-0-2-'+('bw','gray','rgb','indexed')[pixel];self.edit_rounds=0;self.layout=next(r for r in json.loads((HERE/'source-layouts.json').read_bytes()) if r['arch']==('x86' if bits==32 else 'x64'));")
 replace("self.acquired+=1;packed=fixture_pixels[self.pixel,flag];w,h=", "self.acquired+=1;actual_pixel=(1 if self.pixel<=1 else 2) if self.action==1 else self.pixel;assert struct.unpack('<H',m.mem_read(snapshot+self.layout['profile_offset'],2))[0]==actual_pixel\n   if self.action==1:assert not struct.unpack('<h',m.mem_read(snapshot+self.layout['brightness_offset'],2))[0] and not struct.unpack('<i',m.mem_read(snapshot+self.layout['contrast_offset'],4))[0]\n   packed=((b'\\x7e\\x7f\\x80\\0\\xff\\x7e' if self.pixel==0 else b'abcdef') if actual_pixel==1 else b'abcdefghijklmnopqr') if self.action==1 else fixture_pixels[self.pixel,flag];w,h=")
 replace('line=(w+7)//8 if self.pixel==0 else w*(3 if self.pixel==2 else 1);stride=4 if self.pixel==0 else line;', 'line=(w+7)//8 if actual_pixel==0 else w*(3 if actual_pixel==2 else 1);stride=4 if actual_pixel==0 else line;')
 replace('stride,dpi,dpi,self.pixel))','stride,dpi,dpi,actual_pixel))')
 replace('   if self.pixel==3:\n    palette=', '   if actual_pixel==3:\n    palette=')
 replace("self.ret(0,16);return\n   if name=='SetDlgItemTextW'", "self.ret((self.edit_brightness if ident==1025 else self.edit_contrast)&0xffffffff,16);return\n   if name=='SetDlgItemTextW'")
 replace('msg in (0x108b,0x108c,0x108d,0x108e)', 'msg in (0x108b,0x108c,0x108d,0x108e,0x108f)')
 replace("   if name=='SetDlgItemInt':", "   if name=='GlobalLock':assert self.args(1)==(self.data+0x16000,);self.ret(self.data+0x16000,4);return\n   if name=='GlobalUnlock':assert self.args(1)==(self.data+0x16000,);self.ret(0,4);return\n   if name=='SetDlgItemInt':")
 replace("m.mem_write(ui,struct.pack('<HH',1,1)", "m.mem_write(self.data+0x16000,struct.pack('<HI',4,2));m.mem_write(self.data+0x16100,struct.pack('<HH',0x103,5)+struct.pack(self.fmt,self.data+0x16000));assert not self.call([app,1,1,6,self.data+0x16100]);m.mem_write(ui,struct.pack('<HH',1,1)")
 replace("(HERE/'orientation-images'/f'ui-{self.pixel}-{self.display_orientation}.stdout')", "(HERE/'images'/(self.reference_name+'.stdout'))")
 replace('  self.display_orientation=self.target_orientation',"  self.display_orientation=self.target_orientation;self.reference_name=f'ui-{self.pixel}-{self.display_orientation}'")
 replace(' def run(self):',""" def edit(self,b,c,reference):
  self.edit_brightness=b;self.edit_contrast=c;self.reference_name=reference
  for ident in (1025,1026):assert self.call([self.main_window,0x111,ident|0x300<<16,self.main_window],self.main_entry)==1
  assert len(self.commands)==1;self.dispatch();self.paint();assert not self.module_ref and self.acquired==1 and len(self.owned)==2;self.edit_rounds+=1
 def run(self):""")
 replace('  self.selection();self.aspect();self.orient()',"  self.edit(0,0,f'ui-{self.pixel}-0');self.selection();self.aspect();self.orient();self.edit(37,683,'ui-live-'+str(self.display_orientation)+'-0-'+('bw','gray','rgb','indexed')[self.pixel]);self.edit(0,0,f'ui-{self.pixel}-{self.display_orientation}')")
 replace('flow=self.flow,calls=self.calls', 'flow=self.flow,live_edit_rounds=self.edit_rounds,raw_preview_profile_and_neutral_edits_checked=True,calls=self.calls')
 replace("result='PASS-current-native-settings-orientations-aspect-worker-render-transfer-and-callback-ABI-instructions'", "result='PASS-current-raw-preview-live-edit-and-native-callback-ABI-instructions'")
 ast.parse(text);(HERE/'verify_pe_settings.py').write_text(text);print(json.dumps(dict(result='prepared-current-source-layouts-and-PE-checks',layouts=layouts)))
if __name__=='__main__':main()
