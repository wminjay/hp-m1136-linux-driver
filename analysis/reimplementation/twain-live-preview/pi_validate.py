"""Current settings/capture/real-thread synthetic checks on ordinary ARMv6."""
from pathlib import Path
import ast,base64,datetime,hashlib,json,runpy,secrets,sys
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2];sys.path.insert(0,str(ROOT))
from tools.print_pi_first_page_prepare import exchange
def main():
 work=HERE/'pi-native';work.mkdir(mode=0o700);names=['driver_reimplementation/native/'+n for n in runpy.run_path(str(ROOT/'tools/build_capture_win32.py'))['SOURCES']]+['test_capture_win32.c','test_capture_high_dpi_vectors.h','test_capture_contrast_vectors.h','test_capture_indexed_vectors.h','test_twain_settings_ui.c','test_twain_async.c','test_twain_selection.c','test_twain_scan_settings.c','test_scan_orientation.c','test_scan_preview_edit.c'];files={};pins={}
 for name in names:
  raw=(ROOT/name).read_bytes();p=work/'sources'/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(raw);files[name]=base64.b64encode(raw).decode();pins[name]=hashlib.sha256(raw).hexdigest()
 from test_twain_selection import corpus as selection_corpus
 from test_scan_orientation import corpus as orientation_corpus
 from test_scan_preview_edit import corpus as preview_edit_corpus
 for label,make in [('selection',selection_corpus),('orientation',orientation_corpus),('preview-edit',preview_edit_corpus)]:
  data,expected=make()
  for name,raw in [(label+'-input.bin',data),(label+'-expected.bin',expected)]:
   p=work/'sources'/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(raw);files[name]=base64.b64encode(raw).decode();pins[name]=hashlib.sha256(raw).hexdigest()
 (work/'source-pins.json').write_text(json.dumps(pins,indent=2)+'\n');bound=runpy.run_path(str(ROOT/'test_capture_win32.py'));unit=runpy.run_path(str(ROOT/'test_twain_settings_ui.py'))['CASES'];async_cases=runpy.run_path(str(ROOT/'test_twain_async.py'))['CASES'];run_name='twain-live-preview-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3)
 program=('FILES='+repr(files)+'\nSTEMS='+repr(bound['STEMS'])+'\nORIENTATION_TRANSFERS='+repr(bound['ORIENTATION_CASES'])+'\nLIVE_IMAGES='+repr(bound['UI_LIVE_IMAGES'])+'\nBOUND='+repr(bound['CASES'])+'\nUNIT='+repr(unit)+'\nASYNC='+repr(async_cases)+'\nRUN_NAME='+repr(run_name)+'\n').encode()+br'''
from pathlib import Path
import base64,hashlib,json,os,stat,struct,subprocess,time
assert (os.uname().nodename,os.uname().machine,os.getuid(),os.geteuid(),struct.calcsize('P'))==('printpi','armv6l',1000,1000,4)
parent=Path('/home/jamie/m1136-driver-builds');info=parent.lstat();assert stat.S_ISDIR(info.st_mode) and (info.st_uid,info.st_gid)==(1000,1000) and not info.st_mode&0o022
work=parent/RUN_NAME;work.mkdir(mode=0o700);pins={};commands=[];artifacts={};images={}
for name,encoded in FILES.items():
 p=work/name;assert p.resolve().is_relative_to(work.resolve());p.parent.mkdir(mode=0o700,parents=True,exist_ok=True);raw=base64.b64decode(encoded,validate=True)
 with p.open('xb') as f:f.write(raw)
 p.chmod(0o400);pins[name]=hashlib.sha256(raw).hexdigest()
def run(label,argv,input_data=None):
 start=time.monotonic();r=subprocess.run(argv,cwd=work,env={'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C'},capture_output=True,**(dict(stdin=subprocess.DEVNULL) if input_data is None else dict(input=input_data)),close_fds=True,timeout=180 if label.startswith('compile-bound-') else 90)
 row=dict(label=label,args=argv,wait=r.returncode,seconds=time.monotonic()-start)
 for n in ('stdout','stderr'):
  raw=getattr(r,n);(work/(label+'.'+n)).write_bytes(raw);row[n]=dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
 commands.append(row);(work/'commands.json').write_text(json.dumps(commands,indent=2)+chr(10));assert not r.returncode and not r.stderr,(label,r.returncode,r.stderr.decode());return r.stdout
def collect(path):
 raw=path.read_bytes();assert raw[:7]==bytes([127])+b'ELF'+bytes([1,1,1]) and struct.unpack_from('<H',raw,18)[0]==40;artifacts[path.name]=dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest(),data=base64.b64encode(raw).decode())
native=work/'driver_reimplementation/native';base=['/usr/bin/gcc','-std=c11','-Wall','-Wextra','-Werror','-ffp-contract=off','-march=armv6','-marm','-mfpu=vfp','-mfloat-abi=hard','-DSW_TEST_API','-I'+str(native)];common=['twain_core','twain_scan_settings','twain_dib','twain_file']
for opt in ('-O0','-O2'):
 label='settings-'+opt[1:];binary=work/label;run('compile-'+label,base+[opt,*[str(native/(n+'.c')) for n in common],'test_twain_settings_ui.c','-o',str(binary)]);binary.chmod(0o500)
 for case in UNIT:assert run(label+'-'+case,[str(binary),case])==(case+' settings lifecycle passed; synthetic only'+chr(10)).encode()
 collect(binary)
 label='async-'+opt[1:];binary=work/label;run('compile-'+label,base+[opt,'-pthread',*[str(native/(n+'.c')) for n in common+['twain_async_win32']],'test_twain_async.c','-o',str(binary)]);binary.chmod(0o500)
 for case in ASYNC:assert run(label+'-'+case,[str(binary),case])==(case+' async capture passed; real pthread, synthetic provider'+chr(10)).encode()
 collect(binary)
for opt in ('-O0','-O2'):
 label='selection-'+opt[1:];binary=work/label;run('compile-'+label,base+[opt,str(native/'twain_selection.c'),'test_twain_selection.c','-o',str(binary)]);binary.chmod(0o500)
 assert run(label,[str(binary)])==b'8 selection geometry, parsing and ownership groups passed; synthetic only'+bytes([10])
 assert run(label+'-vectors',[str(binary),'--vectors'],(work/'selection-input.bin').read_bytes())==(work/'selection-expected.bin').read_bytes();collect(binary)
for opt in ('-O0','-O2'):
 label='orientation-'+opt[1:];binary=work/label;run('compile-'+label,base+[opt,str(native/'scan_orientation.c'),str(native/'twain_selection.c'),'test_scan_orientation.c','-o',str(binary)]);binary.chmod(0o500)
 assert run(label,[str(binary)])==b'9 orientation pixels, composition, bounds and constrained geometry groups passed; synthetic only'+bytes([10])
 assert run(label+'-vectors',[str(binary),'--vectors'],(work/'orientation-input.bin').read_bytes())==(work/'orientation-expected.bin').read_bytes();collect(binary)
for opt in ('-O0','-O2'):
 label='preview-edit-'+opt[1:];binary=work/label;run('compile-'+label,base+[opt,*[str(native/(n+'.c')) for n in ('scan_preview_edit','twain_dib','scan_contrast')],'test_scan_preview_edit.c','-o',str(binary)]);binary.chmod(0o500)
 assert run(label,[str(binary)])==b'5 immutable preview, palette, conversion, recomputation and validation groups passed; synthetic only'+bytes([10])
 assert run(label+'-vectors',[str(binary),'--vectors'],(work/'preview-edit-input.bin').read_bytes())==(work/'preview-edit-expected.bin').read_bytes();collect(binary)
label='requests-O2';binary=work/label;run('compile-'+label,base+['-O2',*[str(native/(n+'.c')) for n in common],'test_twain_scan_settings.c','-o',str(binary)]);binary.chmod(0o500)
assert run(label,[str(binary)])==b'12 TWAIN scan settings groups passed; no device I/O'+bytes([10]);collect(binary)
objects=[]
for i,source in enumerate([str(native/(n+'.c')) for n in STEMS]+['test_capture_win32.c']):
 obj=str(work/('bound-'+str(i)+'.o'));run('compile-bound-'+str(i),base+['-O2','-c',source,'-o',obj]);objects.append(obj)
binary=work/'bound-O2';run('link-bound',base+objects+['-o',str(binary)]);binary.chmod(0o500)
for case in BOUND:assert run('bound-'+case,[str(binary),case])==(case+' bound capture passed; synthetic API only'+chr(10)).encode()
for pixel in ('rgb','gray','bw','indexed'):
 raw=run('preview-'+pixel,[str(binary),'ui-preview-'+pixel,'--dump-ui']);assert raw[:4]==bytes([40,0,0,0]);images[pixel]=base64.b64encode(raw).decode()
orientation_images={};orientation_transfers={}
for pixel,name in enumerate(('bw','gray','rgb','indexed')):
 for flag in range(8):
  key='ui-'+str(pixel)+'-'+str(flag);raw=run(key,[str(binary),'ui-orientation-'+str(flag)+'-preview-'+name,'--dump-ui']);orientation_images[key]=base64.b64encode(raw).decode()
for case in ORIENTATION_TRANSFERS:
 raw=run('transfer-'+case,[str(binary),case,'--dump-orientation']);orientation_transfers[case]=base64.b64encode(raw).decode()
live_images={}
for case in LIVE_IMAGES:live_images[case]=base64.b64encode(run('live-'+case,[str(binary),case,'--dump-ui'])).decode()
collect(binary);assert all(hashlib.sha256((work/n).read_bytes()).hexdigest()==h for n,h in pins.items())
print(json.dumps(dict(result='PASS-ARMv6-unedited-and-live-preview-synthetic',directory=str(work),source_pins=pins,commands=commands,artifacts=artifacts,images=images,orientation_images=orientation_images,orientation_transfers=orientation_transfers,live_images=live_images,preview_edit_cases=1800,preview_edit_builds=2,preview_edit_groups=5,live_UI_images=len(LIVE_IMAGES),settings_cases=len(UNIT),settings_builds=2,async_cases=len(ASYNC),async_builds=2,bound_cases=len(BOUND),ui_cases=269,orientation_cases=8000,orientation_builds=2,orientation_unit_groups=9,orientation_UI_images=32,orientation_transfer_images=192,selection_cases=2544,selection_builds=2,selection_unit_groups=8,request_groups=12,preview_images=4,uid=1000,root_invocations=0,USB_opened=False,services_modified=False,documents_accessed=False,Windows_execution=False,VM_mutations=False,Windows_GDI_executed=False,driver_complete=False)),flush=True)
'''
 ast.parse(program,feature_version=(3,11));rc=exchange(work,program,scope='ordinary uid1000 ARMv6 immutable preview1800/O0/O2 and5 groups, settings29/O0/O2, async39 pthread/O0/O2, prior selection/orientation/request regressions,918 bound synthetic cases,164 preview DIBs and192 orientation transfers. No sudo, USB, services, documents, Windows/GDI or VM changes.')
 if rc:return rc
 result=json.loads((work/'ssh.stdout').read_bytes());assert result['source_pins']==pins and len(result['commands'])==1462 and len(result['artifacts'])==12
 target=work/'binaries';target.mkdir(mode=0o700)
 for name,item in result['artifacts'].items():
  raw=base64.b64decode(item.pop('data'),validate=True);assert len(raw)==item['bytes'] and hashlib.sha256(raw).hexdigest()==item['sha256'];p=target/name;p.write_bytes(raw);p.chmod(0o400)
 for field,outdir,pins_key in [('images','preview','image_pins'),('orientation_images','orientation-UI','orientation_image_pins'),('orientation_transfers','orientation-transfers','orientation_transfer_pins'),('live_images','live-UI','live_image_pins')]:
  target=work/outdir;target.mkdir(mode=0o700);result[pins_key]={}
  for name,encoded in result.pop(field).items():
   raw=base64.b64decode(encoded,validate=True);ref=HERE/'images'/(('ui-preview-'+name if field=='images' else name)+'.stdout');assert raw==ref.read_bytes(),name;(target/(name+'.bin')).write_bytes(raw);result[pins_key][name]=dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
 (work/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('source_pins','commands','artifacts','image_pins','orientation_image_pins','orientation_transfer_pins','live_image_pins')}));return 0
if __name__=='__main__':raise SystemExit(main())
