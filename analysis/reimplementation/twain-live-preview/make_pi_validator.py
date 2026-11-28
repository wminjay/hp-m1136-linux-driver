"""Extend the prior reviewed ordinary-user validator for live preview edits."""
from pathlib import Path
import ast
HERE=Path(__file__).resolve().parent
def main():
 text=(HERE.parent/'twain-orientation/pi_validate.py').read_text()
 def replace(old,new):
  nonlocal text
  assert text.count(old)==1,old;text=text.replace(old,new)
 replace("'test_scan_orientation.c'];files={};pins={}","'test_scan_orientation.c','test_scan_preview_edit.c'];files={};pins={}")
 replace(" from test_scan_orientation import corpus as orientation_corpus"," from test_scan_orientation import corpus as orientation_corpus\n from test_scan_preview_edit import corpus as preview_edit_corpus")
 replace("('orientation',orientation_corpus)]:","('orientation',orientation_corpus),('preview-edit',preview_edit_corpus)]:")
 replace("run_name='twain-orientation-'","run_name='twain-live-preview-'")
 replace("+'\\nBOUND='+repr(bound['CASES'])","+'\\nLIVE_IMAGES='+repr(bound['UI_LIVE_IMAGES'])+'\\nBOUND='+repr(bound['CASES'])")
 point="label='requests-O2';binary=work/label"
 extra="""for opt in ('-O0','-O2'):
 label='preview-edit-'+opt[1:];binary=work/label;run('compile-'+label,base+[opt,*[str(native/(n+'.c')) for n in ('scan_preview_edit','twain_dib','scan_contrast')],'test_scan_preview_edit.c','-o',str(binary)]);binary.chmod(0o500)
 assert run(label,[str(binary)])==b'5 immutable preview, palette, conversion, recomputation and validation groups passed; synthetic only'+bytes([10])
 assert run(label+'-vectors',[str(binary),'--vectors'],(work/'preview-edit-input.bin').read_bytes())==(work/'preview-edit-expected.bin').read_bytes();collect(binary)
"""
 replace(point,extra+point)
 replace("collect(binary);assert all(hashlib.sha256((work/n).read_bytes()).hexdigest()==h for n,h in pins.items())","live_images={}\nfor case in LIVE_IMAGES:live_images[case]=base64.b64encode(run('live-'+case,[str(binary),case,'--dump-ui'])).decode()\ncollect(binary);assert all(hashlib.sha256((work/n).read_bytes()).hexdigest()==h for n,h in pins.items())")
 replace("result='PASS-ARMv6-orientation-geometry-capture-and-UI-synthetic'","result='PASS-ARMv6-unedited-and-live-preview-synthetic'")
 replace("orientation_transfers=orientation_transfers,settings_cases=","orientation_transfers=orientation_transfers,live_images=live_images,preview_edit_cases=1800,preview_edit_builds=2,preview_edit_groups=5,live_UI_images=len(LIVE_IMAGES),settings_cases=")
 replace("ui_cases=121","ui_cases=269")
 start=text.index(" ast.parse(program,feature_version=(3,11));rc=exchange(")
 text=text[:start]+''' ast.parse(program,feature_version=(3,11));rc=exchange(work,program,scope='ordinary uid1000 ARMv6 immutable preview1800/O0/O2 and5 groups, settings29/O0/O2, async39 pthread/O0/O2, prior selection/orientation/request regressions,918 bound synthetic cases,164 preview DIBs and192 orientation transfers. No sudo, USB, services, documents, Windows/GDI or VM changes.')
 if rc:return rc
 result=json.loads((work/'ssh.stdout').read_bytes());assert result['source_pins']==pins and len(result['commands'])==1462 and len(result['artifacts'])==12
 target=work/'binaries';target.mkdir(mode=0o700)
 for name,item in result['artifacts'].items():
  raw=base64.b64decode(item.pop('data'),validate=True);assert len(raw)==item['bytes'] and hashlib.sha256(raw).hexdigest()==item['sha256'];p=target/name;p.write_bytes(raw);p.chmod(0o400)
 for field,outdir,pins_key in [('images','preview','image_pins'),('orientation_images','orientation-UI','orientation_image_pins'),('orientation_transfers','orientation-transfers','orientation_transfer_pins'),('live_images','live-UI','live_image_pins')]:
  target=work/outdir;target.mkdir(mode=0o700);result[pins_key]={}
  for name,encoded in result.pop(field).items():
   raw=base64.b64decode(encoded,validate=True);ref=HERE/'images'/(('ui-preview-'+name if field=='images' else name)+'.stdout');assert raw==ref.read_bytes(),name;(target/(name+'.bin')).write_bytes(raw);result[pins_key][name]=dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
 (work/'result.json').write_text(json.dumps(result,indent=2)+'\\n');print(json.dumps({k:v for k,v in result.items() if k not in ('source_pins','commands','artifacts','image_pins','orientation_image_pins','orientation_transfer_pins','live_image_pins')}));return 0
if __name__=='__main__':raise SystemExit(main())
'''
 ast.parse(text);(HERE/'pi_validate.py').write_text(text);print('validator prepared; no remote actions')
if __name__=='__main__':main()
